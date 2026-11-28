import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from backend.app.models.db import ChatMessage, Conversation, User


def serialize_conversation(conv: Conversation) -> Dict:
    """Chuyển đổi bản ghi Conversation kèm preview tin nhắn cuối cho Frontend."""
    msgs = conv.messages or []
    last_user_msg = next((m.content for m in reversed(msgs) if m.sender == "user"), None)
    last_bot_msg = next((m.content for m in reversed(msgs) if m.sender in ("bot", "agent", "manager")), None)
    return {
        "id": conv.id,
        "customer_email": conv.customer_email,
        "customer_name": conv.customer_name,
        "title": conv.title,
        "status": conv.status,
        "escalation_target": conv.escalation_target,
        "escalation_reason": conv.escalation_reason,
        "escalated_by_name": conv.escalated_by_name,
        "target_manager_email": conv.target_manager_email,
        "target_manager_name": conv.target_manager_name,
        "assigned_handler_name": conv.assigned_handler_name,
        "last_confidence": conv.last_confidence,
        "last_message": last_user_msg or (msgs[-1].content if msgs else None),
        "bot_reply_preview": last_bot_msg,
        "message_count": len(msgs),
        "created_at": conv.created_at,
        "updated_at": conv.updated_at,
    }


def get_or_create_conversation(
    db: Session,
    customer_email: str,
    customer_name: Optional[str] = None,
    conversation_id: Optional[str] = None,
    first_message: Optional[str] = None,
) -> Conversation:
    """Tìm phiên hội thoại hiện có của khách hàng hoặc tạo mới nếu chưa có."""
    clean_email = (customer_email or "guest@novasport.vn").strip().lower()
    clean_name = (customer_name or clean_email.split("@")[0]).strip()

    if conversation_id:
        try:
            conv_uuid = uuid.UUID(str(conversation_id))
            existing = (
                db.query(Conversation)
                .filter(Conversation.id == conv_uuid, Conversation.customer_email == clean_email)
                .first()
            )
            if existing:
                return existing
        except ValueError:
            pass

    user = db.query(User).filter(User.email == clean_email).first()
    title = (first_message or "Cuộc trò chuyện mới").strip()
    if len(title) > 70:
        title = title[:67] + "..."

    conv = Conversation(
        user_id=user.id if user else None,
        customer_email=clean_email,
        customer_name=user.full_name if (user and user.full_name) else clean_name,
        title=title,
        status="bot_handling",
        last_confidence=1.0,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def append_message(
    db: Session,
    conversation: Conversation,
    sender: str,
    content: str,
    sender_name: Optional[str] = None,
    confidence: Optional[float] = None,
) -> ChatMessage:
    """Lưu một tin nhắn mới và cập nhật updated_at / title của Conversation."""
    if sender == "user" and conversation.title == "Cuộc trò chuyện mới" and content.strip():
        clean_title = content.strip()
        conversation.title = clean_title[:67] + "..." if len(clean_title) > 70 else clean_title

    if confidence is not None:
        conversation.last_confidence = confidence

    conversation.updated_at = datetime.now(timezone.utc)
    msg = ChatMessage(
        conversation_id=conversation.id,
        sender=sender,
        sender_name=sender_name,
        content=content,
        confidence=confidence,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg
