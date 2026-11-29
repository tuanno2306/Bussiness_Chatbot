import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.app.core.auth_deps import PrincipalType, require_roles
from backend.app.core.database import get_db
from backend.app.models.db import ChatMessage, Conversation, Manager, Transaction, User
from backend.app.models.schemas import (
    AgentReplyRequest,
    ChatMessageResponse,
    ConversationCreateRequest,
    ConversationResponse,
    EscalateConversationRequest,
    MessageFeedbackRequest,
    TransactionResponse,
)
from backend.app.services.conversation_service import (
    append_message,
    get_or_create_conversation,
    serialize_conversation,
)
from backend.app.services.ws_manager import ws_manager

customer_router = APIRouter(
    prefix="/conversations",
    tags=["Customer Chat History & Escalation"],
    dependencies=[Depends(require_roles("customer"))],
)
admin_router = APIRouter(
    prefix="/admin/conversations",
    tags=["Staff & Manager HITL Conversations"],
    dependencies=[Depends(require_roles("admin", "agent"))],
)


class TakeoverRequest(BaseModel):
    handler_name: Optional[str] = Field(default="CSKH - Nhân viên Tư vấn", max_length=100)


class OrderStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(pending|paid|shipping|completed|returned|refunded|cancelled)$")
    note: Optional[str] = Field(default="", max_length=500)


class StaffEscalateManagerRequest(BaseModel):
    reason: Optional[str] = Field(default="Nhân viên chuyển vượt cấp lên Quản lý xử lý.", max_length=1000)
    staff_name: Optional[str] = Field(default="Nhân viên Tư vấn CSKH", max_length=100)
    staff_email: Optional[str] = Field(default=None, max_length=255)
    manager_email: Optional[str] = Field(default=None, max_length=255)


class ManagerOptionResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: Optional[str] = None
    is_active: bool = True

    class Config:
        from_attributes = True


def _format_handler_display_name(role: str, raw_name: Optional[str]) -> str:
    prefix = "QL" if role == "manager" else "CSKH"
    fallback = "Quản lý" if role == "manager" else "Nhân viên Tư vấn"
    clean = (raw_name or fallback).strip()
    if clean.startswith("QL - ") or clean.startswith("CSKH - "):
        return clean
    return f"{prefix} - {clean}"


def _get_customer_ownership_filter(conv: Conversation, db: Session):
    """Tạo điều kiện lọc Transaction thuộc đúng khách hàng của phiên hội thoại."""
    clean_email = conv.customer_email.strip().lower()
    user = db.query(User).filter(User.email == clean_email).first()
    if user:
        return or_(Transaction.customer_email == clean_email, Transaction.user_id == user.id)
    return Transaction.customer_email == clean_email


def _broadcast_conv_event(
    conv: Conversation,
    *,
    event_type: str,
    message: Optional[ChatMessage] = None,
    triage_event_type: Optional[str] = None,
    extra: Optional[dict] = None,
) -> None:
    """Phát sự kiện WebSocket realtime cho phiên hội thoại và bảng điều phối CSKH/Quản lý."""
    conv_id_str = str(conv.id)
    if not ws_manager.has_active_subscribers(conv_id_str):
        return

    conv_data = ConversationResponse(**serialize_conversation(conv)).model_dump(mode="json")
    msg_data = ChatMessageResponse.model_validate(message).model_dump(mode="json") if message else None

    conv_payload = {
        "type": event_type,
        "conversation_id": conv_id_str,
        "conversation": conv_data,
        "message": msg_data,
    }
    if extra:
        conv_payload.update(extra)

    triage_payload = dict(conv_payload)
    if triage_event_type:
        triage_payload["type"] = triage_event_type

    ws_manager.notify_from_thread(
        conversation_id=conv_id_str,
        conversation_payload=conv_payload,
        triage_payload=triage_payload,
        escalation_target=conv.escalation_target,
        conv_status=conv.status,
        target_manager_email=conv.target_manager_email,
    )


def _get_authorized_admin_conversation(
    conversation_id: uuid.UUID,
    principal: PrincipalType,
    db: Session,
) -> Conversation:
    """Lấy phiên hội thoại cho Nhân viên/Quản lý và chặn Quản lý truy cập ca không chuyển cho mình."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    if principal.role == "admin":
        is_manager_scope = conv.escalation_target == "manager" or conv.status == "escalated_manager"
        clean_mgr = principal.email.strip().lower()
        assigned_to_me = conv.target_manager_email is None or conv.target_manager_email == clean_mgr
        if not is_manager_scope or not assigned_to_me:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn chỉ được phép truy cập các hội thoại được nhân viên chuyển lên cho mình.",
            )

    return conv


# =====================================================================
# CUSTOMER ROUTES: Lịch sử chat & Chuyển tiếp khi AI trả lời chưa rõ
# =====================================================================

@customer_router.get("", response_model=List[ConversationResponse], summary="Danh sách lịch sử chat của khách hàng")
def list_customer_conversations(
    customer_email: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("customer")),
):
    clean_email = principal.email.strip().lower()
    convs = (
        db.query(Conversation)
        .filter(Conversation.customer_email == clean_email)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .all()
    )
    return [ConversationResponse(**serialize_conversation(c)) for c in convs]


@customer_router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED, summary="Tạo cuộc trò chuyện mới")
def create_customer_conversation(
    request: ConversationCreateRequest,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("customer")),
):
    conv = get_or_create_conversation(
        db=db,
        customer_email=principal.email.strip().lower(),
        customer_name=principal.full_name or request.customer_name,
        first_message=request.title or "Cuộc trò chuyện mới",
    )
    return ConversationResponse(**serialize_conversation(conv))


@customer_router.get("/{conversation_id}/messages", response_model=List[ChatMessageResponse], summary="Lấy lịch sử tin nhắn của phiên chat")
def get_customer_messages(
    conversation_id: uuid.UUID,
    customer_email: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("customer")),
):
    clean_email = principal.email.strip().lower()
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.customer_email == clean_email)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")
    return [ChatMessageResponse.model_validate(m) for m in conv.messages]


@customer_router.post("/{conversation_id}/escalate", summary="Chuyển vấn đề lên Nhân viên Tư vấn")
def escalate_conversation(
    conversation_id: uuid.UUID,
    request: EscalateConversationRequest,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("customer")),
):
    clean_email = principal.email.strip().lower()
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
    _broadcast_conv_event(
        conv,
        event_type="new_message",
        triage_event_type="conversation_escalated_staff",
        message=sys_msg,
    )

    return {
        "success": True,
        "message": f"Đã chuyển vấn đề lên {target_label} thành công!",
        "conversation": ConversationResponse(**serialize_conversation(conv)),
        "system_message": ChatMessageResponse.model_validate(sys_msg),
    }


@customer_router.post(
    "/{conversation_id}/messages/{message_id}/feedback",
    summary="Lưu đánh giá hài lòng (helpful / unhelpful) cho tin nhắn của AI",
)
def submit_message_feedback(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    request: MessageFeedbackRequest,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("customer")),
):
    clean_email = principal.email.strip().lower()
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.customer_email == clean_email)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên hội thoại.")

    msg = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.id == message_id,
            ChatMessage.conversation_id == conv.id,
            ChatMessage.sender == "bot",
        )
        .first()
    )
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tin nhắn AI cần đánh giá.")

    msg.feedback = request.feedback
    if request.feedback == "unhelpful":
        msg.is_unclear_flagged = True
    db.commit()
    db.refresh(msg)
    return {
        "success": True,
        "message": ChatMessageResponse.model_validate(msg),
    }


# =====================================================================
# STAFF & MANAGER ROUTES: Giám sát & Tiếp quản hỗ trợ trực tiếp (HITL)
# =====================================================================

@admin_router.get("/managers", response_model=List[ManagerOptionResponse], summary="Danh sách Quản lý đang hoạt động để chuyển tiếp ca")
def list_active_managers_for_triage(db: Session = Depends(get_db)):
    managers = (
        db.query(Manager)
        .filter(Manager.is_active.is_(True))
        .order_by(Manager.created_at.asc())
        .all()
    )
    return [ManagerOptionResponse.model_validate(m) for m in managers]


@admin_router.get("", response_model=List[ConversationResponse], summary="Danh sách hội thoại cần giám sát / hỗ trợ (HITL)")
def list_admin_conversations(
    filter: str = Query("all", description="all | needs_attention | escalated_manager | resolved"),
    role: Optional[str] = Query(None, description="Bỏ qua: luôn lấy theo JWT của người đăng nhập"),
    manager_email: Optional[str] = Query(None, description="Bỏ qua: luôn lấy theo JWT khi là admin"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
):
    query = db.query(Conversation)

    if principal.role == "admin":
        # Quản lý chỉ được xem các hội thoại do nhân viên chuyển lên cho chính mình
        clean_mgr = principal.email.strip().lower()
        query = query.filter(
            or_(
                Conversation.escalation_target == "manager",
                Conversation.status == "escalated_manager",
            )
        ).filter(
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
def get_admin_conversation_messages(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
):
    conv = _get_authorized_admin_conversation(conversation_id, principal, db)
    return [ChatMessageResponse.model_validate(m) for m in conv.messages]


@admin_router.post("/{conversation_id}/takeover", summary="Nhân viên hoặc Quản lý tiếp quản phiên chat")
def takeover_conversation(
    conversation_id: uuid.UUID,
    request: TakeoverRequest,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
):
    conv = _get_authorized_admin_conversation(conversation_id, principal, db)
    handler_role = "manager" if principal.role == "admin" else "agent"
    formatted_name = _format_handler_display_name(
        handler_role,
        principal.full_name or principal.email or request.handler_name,
    )

    conv.status = "in_progress"
    conv.assigned_handler_name = formatted_name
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
    _broadcast_conv_event(
        conv,
        event_type="new_message",
        triage_event_type="conversation_updated",
        message=sys_msg,
    )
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
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
):
    conv = _get_authorized_admin_conversation(conversation_id, principal, db)

    if conv.status in ("bot_handling", "escalated_staff", "escalated_manager"):
        conv.status = "in_progress"
    sender_role = "manager" if principal.role == "admin" else "agent"
    formatted_name = _format_handler_display_name(
        sender_role,
        principal.full_name or principal.email or request.sender_name,
    )
    conv.assigned_handler_name = formatted_name

    msg = append_message(
        db,
        conv,
        sender=sender_role,
        sender_name=formatted_name,
        content=request.content.strip(),
    )
    db.refresh(conv)
    _broadcast_conv_event(
        conv,
        event_type="new_message",
        triage_event_type="new_message",
        message=msg,
    )
    return {
        "success": True,
        "message": ChatMessageResponse.model_validate(msg),
        "conversation": ConversationResponse(**serialize_conversation(conv)),
    }


@admin_router.post("/{conversation_id}/resolve", summary="Đánh dấu phiên hỗ trợ đã hoàn tất")
def resolve_conversation(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
):
    conv = _get_authorized_admin_conversation(conversation_id, principal, db)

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
    _broadcast_conv_event(
        conv,
        event_type="new_message",
        triage_event_type="conversation_updated",
        message=sys_msg,
    )
    return {
        "success": True,
        "conversation": ConversationResponse(**serialize_conversation(conv)),
        "system_message": ChatMessageResponse.model_validate(sys_msg),
    }


@admin_router.get(
    "/{conversation_id}/orders",
    response_model=List[TransactionResponse],
    summary="Tra cứu các đơn hàng thuộc khách hàng của phiên hội thoại để nhân viên xử lý",
)
def get_conversation_customer_orders(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
):
    conv = _get_authorized_admin_conversation(conversation_id, principal, db)
    ownership_filter = _get_customer_ownership_filter(conv, db)

    orders = (
        db.query(Transaction)
        .filter(ownership_filter)
        .order_by(Transaction.created_at.desc())
        .all()
    )
    return [TransactionResponse.model_validate(o) for o in orders]


@admin_router.patch(
    "/{conversation_id}/orders/{order_code}/status",
    summary="Nhân viên hoặc Quản lý cập nhật trạng thái đơn hàng thuộc khách hàng của phiên hội thoại",
)
def update_customer_order_status(
    conversation_id: uuid.UUID,
    order_code: str,
    request: OrderStatusUpdateRequest,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
):
    conv = _get_authorized_admin_conversation(conversation_id, principal, db)
    ownership_filter = _get_customer_ownership_filter(conv, db)

    clean_code = order_code.strip().upper().lstrip("#")
    tx = (
        db.query(Transaction)
        .filter(Transaction.order_code == clean_code, ownership_filter)
        .first()
    )
    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy đơn #{clean_code} thuộc khách hàng của phiên hội thoại này.",
        )

    old_status = tx.status
    tx.status = request.status
    db.commit()
    db.refresh(tx)

    note_text = f" ({request.note.strip()})" if request.note and request.note.strip() else ""
    sys_msg = append_message(
        db,
        conv,
        sender="system",
        sender_name="Hệ thống CSKH",
        content=f"Chuyên viên đã cập nhật trạng thái đơn #{tx.order_code} từ '{old_status}' sang '{tx.status}'{note_text}.",
    )
    db.refresh(conv)
    order_payload = TransactionResponse.model_validate(tx)
    _broadcast_conv_event(
        conv,
        event_type="new_message",
        triage_event_type="order_updated",
        message=sys_msg,
        extra={"order": order_payload.model_dump(mode="json")},
    )
    return {"success": True, "order": order_payload}


@admin_router.post(
    "/{conversation_id}/escalate-manager",
    summary="Nhân viên chuyển tiếp ca khó lên Quản lý (Admin) xử lý",
)
def staff_escalate_to_manager(
    conversation_id: uuid.UUID,
    request: StaffEscalateManagerRequest,
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("agent")),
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

    staff_display = _format_handler_display_name(
        "agent",
        principal.full_name or principal.email or request.staff_name,
    )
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
    _broadcast_conv_event(
        conv,
        event_type="new_message",
        triage_event_type="conversation_escalated_manager",
        message=sys_msg,
        extra={
            "escalated_by_name": conv.escalated_by_name,
            "target_manager_email": conv.target_manager_email,
            "target_manager_name": conv.target_manager_name,
            "escalation_reason": conv.escalation_reason,
        },
    )
    return {
        "success": True,
        "message": f"Đã chuyển tiếp phiên chat lên {mgr_display}!",
        "conversation": ConversationResponse(**serialize_conversation(conv)),
        "system_message": ChatMessageResponse.model_validate(sys_msg),
    }
