import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.db import ChatMessage, Conversation, Manager, Transaction, User
from backend.app.models.schemas import (
    AgentReplyRequest,
    ChatMessageResponse,
    ConversationCreateRequest,
    ConversationResponse,
    EscalateConversationRequest,
    TransactionResponse,
)
from backend.app.services.conversation_service import (
    append_message,
    get_or_create_conversation,
    serialize_conversation,
)

customer_router = APIRouter(prefix="/conversations", tags=["Customer Chat History & Escalation"])
admin_router = APIRouter(prefix="/admin/conversations", tags=["Staff & Manager HITL Conversations"])


class TakeoverRequest(BaseModel):
    handler_name: Optional[str] = Field(default="CSKH - Nhân viên Tư vấn", max_length=100)


def _format_handler_display_name(role: str, raw_name: Optional[str]) -> str:
    prefix = "QL" if role == "manager" else "CSKH"
    fallback = "Quản lý" if role == "manager" else "Nhân viên Tư vấn"
    clean = (raw_name or fallback).strip()
    if clean.startswith("QL - ") or clean.startswith("CSKH - "):
        return clean
    return f"{prefix} - {clean}"


class OrderStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(pending|paid|shipping|completed|returned|refunded|cancelled)$")
    note: Optional[str] = Field(default="", max_length=500)


class StaffEscalateManagerRequest(BaseModel):
    reason: Optional[str] = Field(default="Nhân viên chuyển vượt cấp lên Quản lý xử lý.", max_length=1000)
    staff_name: Optional[str] = Field(default="Nhân viên Tư vấn CSKH", max_length=100)
    staff_email: Optional[str] = Field(default=None, max_length=255)
    manager_email: Optional[str] = Field(default=None, max_length=255)


# =====================================================================
# CUSTOMER ROUTES: Lịch sử chat & Chuyển tiếp khi AI trả lời chưa rõ
# =====================================================================

@customer_router.get("", response_model=List[ConversationResponse], summary="Danh sách lịch sử chat của khách hàng")
def list_customer_conversations(
    customer_email: str = Query(..., min_length=2),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    clean_email = customer_email.strip().lower()
    convs = (
        db.query(Conversation)
        .filter(Conversation.customer_email == clean_email)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .all()
    )
    return [ConversationResponse(**serialize_conversation(c)) for c in convs]


@customer_router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED, summary="Tạo cuộc trò chuyện mới")
def create_customer_conversation(request: ConversationCreateRequest, db: Session = Depends(get_db)):
    conv = get_or_create_conversation(
        db=db,
        customer_email=request.customer_email,
        customer_name=request.customer_name,
        first_message=request.title or "Cuộc trò chuyện mới",
    )
    return ConversationResponse(**serialize_conversation(conv))


@customer_router.get("/{conversation_id}/messages", response_model=List[ChatMessageResponse], summary="Lấy lịch sử tin nhắn của phiên chat")
def get_customer_messages(
    conversation_id: uuid.UUID,
    customer_email: str = Query(..., min_length=2),
    db: Session = Depends(get_db),
):
    clean_email = customer_email.strip().lower()
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.customer_email == clean_email)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")
    return [ChatMessageResponse.model_validate(m) for m in conv.messages]


@customer_router.post("/{conversation_id}/escalate", summary="Chuyển vấn đề lên Nhân viên Tư vấn hoặc Quản lý")
def escalate_conversation(
    conversation_id: uuid.UUID,
    request: EscalateConversationRequest,
    db: Session = Depends(get_db),
):
    clean_email = request.customer_email.strip().lower()
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.customer_email == clean_email)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    if request.message_id:
        flagged = (
            db.query(ChatMessage)
            .filter(ChatMessage.id == request.message_id, ChatMessage.conversation_id == conv.id)
            .first()
        )
        if flagged:
            flagged.is_unclear_flagged = True

    conv.escalation_target = "staff"
    conv.escalation_reason = (request.reason or "Khách hàng đánh dấu câu trả lời AI chưa rõ ràng, cần nhân viên hỗ trợ trực tiếp.").strip()
    conv.escalated_by_name = None
    conv.target_manager_email = None
    conv.target_manager_name = None
    conv.assigned_handler_name = None
    conv.status = "escalated_staff"
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    target_label = "Nhân viên Tư vấn CSKH"
    notice = (
        f"Yêu cầu hỗ trợ của Quý khách đã được chuyển lên {target_label}. "
        f"Ghi chú: {conv.escalation_reason}"
    )
    sys_msg = append_message(db, conv, sender="system", content=notice, sender_name="Hệ thống CSKH")
    db.refresh(conv)

    return {
        "success": True,
        "message": f"Đã chuyển vấn đề lên {target_label} thành công!",
        "conversation": ConversationResponse(**serialize_conversation(conv)),
        "system_message": ChatMessageResponse.model_validate(sys_msg),
    }


# =====================================================================
# STAFF & MANAGER ROUTES: Giám sát & Tiếp quản hỗ trợ trực tiếp (HITL)
# =====================================================================

@admin_router.get("", response_model=List[ConversationResponse], summary="Danh sách hội thoại cần giám sát / hỗ trợ (HITL)")
def list_admin_conversations(
    filter: str = Query("all", description="all | needs_attention | escalated_manager | resolved"),
    role: Optional[str] = Query(None, description="Vai trò người xem: admin | agent"),
    manager_email: Optional[str] = Query(None, description="Email Quản lý đang đăng nhập để chỉ hiện ca được chuyển cho mình"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(Conversation)

    if role == "admin":
        # Giao diện Quản lý chỉ hiển thị các hội thoại đã được nhân viên chuyển lên cho mình
        query = query.filter(
            or_(
                Conversation.escalation_target == "manager",
                Conversation.status == "escalated_manager",
            )
        )
        if manager_email and manager_email.strip():
            clean_mgr = manager_email.strip().lower()
            query = query.filter(
                or_(
                    Conversation.target_manager_email == clean_mgr,
                    Conversation.target_manager_email.is_(None),
                )
            )
        if filter in ("needs_attention", "escalated_manager"):
            query = query.filter(Conversation.status.in_(["escalated_manager", "in_progress"]))
        elif filter == "resolved":
            query = query.filter(Conversation.status == "resolved")
    else:
        if filter == "needs_attention":
            query = query.filter(Conversation.status.in_(["escalated_staff", "escalated_manager", "in_progress"]))
        elif filter == "escalated_manager":
            query = query.filter(
                or_(
                    Conversation.escalation_target == "manager",
                    Conversation.status == "escalated_manager",
                )
            )
        elif filter == "resolved":
            query = query.filter(Conversation.status == "resolved")

    convs = query.order_by(Conversation.updated_at.desc()).limit(limit).all()
    return [ConversationResponse(**serialize_conversation(c)) for c in convs]


@admin_router.get("/{conversation_id}/messages", response_model=List[ChatMessageResponse], summary="Xem lịch sử chi tiết phiên chat")
def get_admin_conversation_messages(conversation_id: uuid.UUID, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")
    return [ChatMessageResponse.model_validate(m) for m in conv.messages]


@admin_router.post("/{conversation_id}/takeover", summary="Nhân viên hoặc Quản lý tiếp quản phiên chat")
def takeover_conversation(
    conversation_id: uuid.UUID,
    request: TakeoverRequest,
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    conv.status = "in_progress"
    conv.assigned_handler_name = request.handler_name or "Chuyên viên CSKH"
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    sys_msg = append_message(
        db,
        conv,
        sender="system",
        sender_name="Hệ thống CSKH",
        content=f"{conv.assigned_handler_name} đã tiếp nhận phiên hỗ trợ và sẽ phản hồi Quý khách ngay ạ.",
    )
    db.refresh(conv)
    return {
        "success": True,
        "conversation": ConversationResponse(**serialize_conversation(conv)),
        "system_message": ChatMessageResponse.model_validate(sys_msg),
    }


@admin_router.post("/{conversation_id}/reply", summary="Nhân viên hoặc Quản lý nhắn tin trực tiếp cho khách hàng")
def reply_conversation(
    conversation_id: uuid.UUID,
    request: AgentReplyRequest,
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    if conv.status in ("bot_handling", "escalated_staff", "escalated_manager"):
        conv.status = "in_progress"
    formatted_name = _format_handler_display_name(request.sender_role, request.sender_name)
    conv.assigned_handler_name = formatted_name

    msg = append_message(
        db,
        conv,
        sender=request.sender_role,
        sender_name=formatted_name,
        content=request.content.strip(),
    )
    db.refresh(conv)
    return {
        "success": True,
        "message": ChatMessageResponse.model_validate(msg),
        "conversation": ConversationResponse(**serialize_conversation(conv)),
    }


@admin_router.post("/{conversation_id}/resolve", summary="Đánh dấu phiên hỗ trợ đã hoàn tất")
def resolve_conversation(conversation_id: uuid.UUID, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    conv.status = "resolved"
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    sys_msg = append_message(
        db,
        conv,
        sender="system",
        sender_name="Hệ thống CSKH",
        content="Phiên hỗ trợ đã được chuyên viên đánh dấu hoàn tất. Nếu cần hỗ trợ thêm, Quý khách có thể tiếp tục đặt câu hỏi ạ!",
    )
    db.refresh(conv)
    return {
        "success": True,
        "conversation": ConversationResponse(**serialize_conversation(conv)),
        "system_message": ChatMessageResponse.model_validate(sys_msg),
    }


@admin_router.get(
    "/{conversation_id}/orders",
    response_model=List[TransactionResponse],
    summary="Tra cứu các đơn hàng thuộc khách hàng của phiên hội thoại để nhân viên xử lý"
)
def get_conversation_customer_orders(conversation_id: uuid.UUID, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    clean_email = conv.customer_email.strip().lower()
    user = db.query(User).filter(User.email == clean_email).first()
    ownership_filter = (
        or_(Transaction.customer_email == clean_email, Transaction.user_id == user.id)
        if user
        else (Transaction.customer_email == clean_email)
    )

    orders = (
        db.query(Transaction)
        .filter(ownership_filter)
        .order_by(Transaction.created_at.desc())
        .all()
    )
    return [TransactionResponse.model_validate(o) for o in orders]


@admin_router.patch(
    "/{conversation_id}/orders/{order_code}/status",
    summary="Nhân viên hoặc Quản lý cập nhật trạng thái đơn hàng (VD: returned -> refunded)"
)
def update_customer_order_status(
    conversation_id: uuid.UUID,
    order_code: str,
    request: OrderStatusUpdateRequest,
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    clean_code = order_code.strip().upper().lstrip("#")
    tx = db.query(Transaction).filter(Transaction.order_code == clean_code).first()
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy đơn #{clean_code}.")

    old_status = tx.status
    tx.status = request.status
    db.commit()
    db.refresh(tx)

    note_text = f" ({request.note.strip()})" if request.note and request.note.strip() else ""
    append_message(
        db,
        conv,
        sender="system",
        sender_name="Hệ thống CSKH",
        content=f"Chuyên viên đã cập nhật trạng thái đơn #{tx.order_code} từ '{old_status}' sang '{tx.status}'{note_text}.",
    )
    return {"success": True, "order": TransactionResponse.model_validate(tx)}


@admin_router.post(
    "/{conversation_id}/escalate-manager",
    summary="Nhân viên chuyển tiếp ca khó lên Quản lý (Admin) xử lý"
)
def staff_escalate_to_manager(
    conversation_id: uuid.UUID,
    request: StaffEscalateManagerRequest,
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    target_mgr: Optional[Manager] = None
    if request.manager_email and request.manager_email.strip():
        clean_mgr_email = request.manager_email.strip().lower()
        target_mgr = (
            db.query(Manager)
            .filter(Manager.email == clean_mgr_email, Manager.is_active.is_(True))
            .first()
        )
        if not target_mgr:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Không tìm thấy Quản lý đang hoạt động với email '{clean_mgr_email}'.",
            )
    else:
        target_mgr = (
            db.query(Manager)
            .filter(Manager.is_active.is_(True))
            .order_by(Manager.created_at.asc())
            .first()
        )

    staff_display = _format_handler_display_name("agent", request.staff_name)
    mgr_display = (
        _format_handler_display_name("manager", target_mgr.full_name or target_mgr.email)
        if target_mgr
        else "QL - Quản lý"
    )

    conv.status = "escalated_manager"
    conv.escalation_target = "manager"
    conv.escalation_reason = (request.reason or "Nhân viên chuyển vượt cấp lên Quản lý xử lý.").strip()
    conv.escalated_by_name = staff_display
    conv.target_manager_email = target_mgr.email if target_mgr else None
    conv.target_manager_name = mgr_display
    conv.assigned_handler_name = None
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    target_label = f"{mgr_display} ({target_mgr.email})" if target_mgr else "Quản lý (Admin)"
    sys_msg = append_message(
        db,
        conv,
        sender="system",
        sender_name="Hệ thống CSKH",
        content=f"{staff_display} đã chuyển tiếp yêu cầu này lên {target_label}: {conv.escalation_reason}",
    )
    db.refresh(conv)
    return {
        "success": True,
        "message": f"Đã chuyển tiếp phiên chat lên {mgr_display}!",
        "conversation": ConversationResponse(**serialize_conversation(conv)),
        "system_message": ChatMessageResponse.model_validate(sys_msg),
    }
