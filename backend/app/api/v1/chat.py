import json
import logging
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.auth_deps import PrincipalType, get_optional_principal, require_roles
from backend.app.core.config import settings
from backend.app.core.database import SessionLocal, get_db
from backend.app.core.rate_limiter import rate_limit
from backend.app.models.schemas import ChatMessageResponse, ConversationResponse
from backend.app.services.conversation_service import (
    append_message,
    get_or_create_conversation,
    serialize_conversation,
)
from backend.app.services.rag_service import RAGService
from backend.app.services.ws_manager import ws_manager

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/chat", tags=["RAG Chatbot"])

# Khởi tạo một singleton RAGService để tái sử dụng kết nối Milvus & ChatNVIDIA
rag_service = RAGService()

class ChatStreamRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Nội dung tin nhắn khách hàng")
    history: Optional[List[Dict[str, Any]]] = Field(default=[], description="Lịch sử tin nhắn trước đó")
    customer_email: Optional[str] = Field(default=None, description="Email khách hàng đang đăng nhập (chỉ dùng tra cứu đơn hàng)")
    customer_name: Optional[str] = Field(default=None, description="Tên hiển thị của khách hàng")
    conversation_id: Optional[str] = Field(default=None, description="ID phiên hội thoại để lưu lịch sử chat")

@router.post(
    "/stream",
    summary="Chatbot Streaming SSE (Server-Sent Events) với Nemotron & Milvus + Lưu lịch sử chat",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit(
                scope="chat_stream",
                max_requests=lambda: settings.CHAT_RATE_LIMIT_PER_MINUTE,
                window_seconds=60,
                detail_message="Bạn đang gửi tin nhắn quá nhanh cho trợ lý AI.",
            )
        )
    ],
)
async def chat_stream(
    request: ChatStreamRequest,
    db: Session = Depends(get_db),
    principal: Optional[PrincipalType] = Depends(get_optional_principal),
):
    """
    Endpoint phản hồi hội thoại thời gian thực bằng kỹ thuật SSE:
    - Lưu phiên chat và tin nhắn vào PostgreSQL
    - Tìm kiếm ngữ cảnh từ kho tri thức Milvus Docker
    - Sinh câu trả lời qua LLM (NVIDIA NIM)
    - Trả về từng token dưới dạng data: {"type":"token", "content":"..."}\n\n
    """
    if principal is not None and principal.role == "customer":
        conv_email = principal.email.strip().lower()
        conv_name = principal.full_name or request.customer_name
        lookup_email: Optional[str] = conv_email
    elif principal is not None and principal.role in ("admin", "agent"):
        conv_email = request.customer_email or principal.email
        conv_name = request.customer_name or principal.full_name
        lookup_email = None
    else:
        conv_email = "guest@novasport.vn"
        conv_name = request.customer_name or "Khách vãng lai"
        lookup_email = None

    conv = get_or_create_conversation(
        db=db,
        customer_email=conv_email,
        customer_name=conv_name,
        conversation_id=request.conversation_id,
        first_message=request.message,
    )
    user_msg = append_message(db, conv, sender="user", content=request.message, sender_name=conv.customer_name)
    db.refresh(conv)

    conv_id_str = str(conv.id)
    if ws_manager.has_active_subscribers(conv_id_str):
        user_payload = {
            "type": "new_message",
            "conversation_id": conv_id_str,
            "conversation": ConversationResponse(**serialize_conversation(conv)).model_dump(mode="json"),
            "message": ChatMessageResponse.model_validate(user_msg).model_dump(mode="json"),
        }
        await ws_manager.broadcast_all(
            conversation_id=conv_id_str,
            conversation_payload=user_payload,
            triage_payload=user_payload,
            escalation_target=conv.escalation_target,
            conv_status=conv.status,
            target_manager_email=conv.target_manager_email,
        )

    # Nếu phiên chat đang được Nhân viên/Quản lý tiếp quản hoặc chờ Quản lý xử lý, không để AI trả lời đè
    if conv.status in ("in_progress", "escalated_manager"):
        async def handoff_generator():
            if conv.status == "escalated_manager":
                handler = conv.target_manager_name or "Quản lý CSKH"
                notice = f"Tin nhắn của Quý khách đã được chuyển tới {handler}. Vui lòng đợi phản hồi trong giây lát ạ."
            else:
                handler = conv.assigned_handler_name or "Chuyên viên CSKH"
                notice = f"Tin nhắn của Quý khách đã được chuyển trực tiếp tới {handler}. Vui lòng đợi phản hồi trong giây lát ạ."
            sys_msg = append_message(db, conv, sender="system", content=notice, sender_name="Hệ thống CSKH")
            db.refresh(conv)
            if ws_manager.has_active_subscribers(conv_id_str):
                sys_payload = {
                    "type": "new_message",
                    "conversation_id": conv_id_str,
                    "conversation": ConversationResponse(**serialize_conversation(conv)).model_dump(mode="json"),
                    "message": ChatMessageResponse.model_validate(sys_msg).model_dump(mode="json"),
                }
                await ws_manager.broadcast_all(
                    conversation_id=conv_id_str,
                    conversation_payload=sys_payload,
                    triage_payload=sys_payload,
                    escalation_target=conv.escalation_target,
                    conv_status=conv.status,
                    target_manager_email=conv.target_manager_email,
                )
            yield f"data: {json.dumps({'type': 'token', 'content': notice}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'sources': ['HITL'], 'confidence': 1.0, 'conversation_id': str(conv.id), 'message_id': str(sys_msg.id)}, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            handoff_generator(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    async def event_generator():
        bot_reply_parts: List[str] = []
        done_data: Dict[str, Any] = {"type": "done", "sources": ["NovaSport CSKH"], "confidence": 0.0}
        try:
            async for chunk in rag_service.stream_chat(
                request.message,
                request.history,
                customer_email=lookup_email,
            ):
                parsed = json.loads(chunk)
                if parsed.get("type") == "token":
                    bot_reply_parts.append(parsed.get("content", ""))
                    yield f"data: {chunk}\n\n"
                elif parsed.get("type") == "done":
                    done_data = parsed
        except Exception as e:
            logger.error(f"Lỗi SSE generator: {str(e)}")
            fallback = "\nDạ hệ thống đang có chút gián đoạn kết nối, Quý khách vui lòng thử lại sau giây lát ạ!"
            bot_reply_parts.append(fallback)
            yield f"data: {json.dumps({'type': 'token', 'content': fallback}, ensure_ascii=False)}\n\n"

        full_bot_text = "".join(bot_reply_parts).strip() or "Dạ em đã ghi nhận câu hỏi của Quý khách ạ."
        save_db = SessionLocal()
        bot_ws_payload = None
        bot_ws_meta = None
        try:
            conv_in_db = save_db.query(type(conv)).filter_by(id=conv.id).first()
            if conv_in_db:
                bot_msg = append_message(
                    save_db,
                    conv_in_db,
                    sender="bot",
                    sender_name="Nova AI Assistant",
                    content=full_bot_text,
                    confidence=float(done_data.get("confidence", 0.0) or 0.0),
                )
                save_db.refresh(conv_in_db)
                done_data["conversation_id"] = str(conv.id)
                done_data["message_id"] = str(bot_msg.id)
                if ws_manager.has_active_subscribers(conv_id_str):
                    bot_ws_payload = {
                        "type": "new_message",
                        "conversation_id": conv_id_str,
                        "conversation": ConversationResponse(**serialize_conversation(conv_in_db)).model_dump(mode="json"),
                        "message": ChatMessageResponse.model_validate(bot_msg).model_dump(mode="json"),
                    }
                    bot_ws_meta = (
                        conv_in_db.escalation_target,
                        conv_in_db.status,
                        conv_in_db.target_manager_email,
                    )
        finally:
            save_db.close()

        if bot_ws_payload and bot_ws_meta:
            await ws_manager.broadcast_all(
                conversation_id=conv_id_str,
                conversation_payload=bot_ws_payload,
                triage_payload=bot_ws_payload,
                escalation_target=bot_ws_meta[0],
                conv_status=bot_ws_meta[1],
                target_manager_email=bot_ws_meta[2],
            )
        yield f"data: {json.dumps(done_data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@router.get(
    "/stats",
    summary="Thống kê cơ sở dữ liệu Milvus",
    dependencies=[Depends(require_roles("admin", "agent"))],
)
def get_kb_stats():
    """Lấy số lượng vectors hiện có trong Milvus"""
    return rag_service.milvus_service.get_stats()
