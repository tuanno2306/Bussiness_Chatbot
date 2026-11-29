import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect

from backend.app.core.auth_deps import PrincipalType, _resolve_principal
from backend.app.core.database import SessionLocal
from backend.app.models.db import Conversation
from backend.app.services.ws_manager import ws_manager

ws_router = APIRouter(tags=["Realtime WebSocket"])


def _authenticate_ws_token(token: Optional[str]) -> Optional[PrincipalType]:
    """Xác thực JWT truyền qua query parameter `?token=` cho kết nối WebSocket."""
    if not token or not token.strip():
        return None
    db = SessionLocal()
    try:
        return _resolve_principal(token.strip(), db)
    except HTTPException:
        return None
    finally:
        db.close()


def _can_access_conversation(conversation_id: str, principal: PrincipalType) -> bool:
    """Kiểm tra quyền đăng ký kênh WebSocket của một phiên hội thoại cụ thể."""
    try:
        conv_uuid = uuid.UUID(str(conversation_id))
    except ValueError:
        return False

    db = SessionLocal()
    try:
        conv = db.query(Conversation).filter(Conversation.id == conv_uuid).first()
        if not conv:
            return False

        clean_email = (principal.email or "").strip().lower()
        if principal.role == "customer":
            return (conv.customer_email or "").strip().lower() == clean_email
        if principal.role == "agent":
            return True
        if principal.role == "admin":
            is_manager_scope = (
                conv.escalation_target == "manager" or conv.status == "escalated_manager"
            )
            assigned_to_me = (
                conv.target_manager_email is None
                or conv.target_manager_email.strip().lower() == clean_email
            )
            return is_manager_scope and assigned_to_me
        return False
    finally:
        db.close()


@ws_router.websocket("/ws/conversations/{conversation_id}")
async def ws_conversation_endpoint(
    websocket: WebSocket,
    conversation_id: str,
    token: Optional[str] = Query(default=None),
):
    """
    Kênh WebSocket realtime cho từng phiên hội thoại cụ thể.
    Khách hàng, Nhân viên CSKH và Quản lý được gán đều nhận tin nhắn mới tức thì.
    """
    principal = _authenticate_ws_token(token)
    if principal is None or not _can_access_conversation(conversation_id, principal):
        await websocket.close(code=1008, reason="Unauthorized conversation websocket")
        return

    await ws_manager.connect_conversation(conversation_id, websocket)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "channel": "conversation",
                "conversation_id": conversation_id,
                "role": principal.role,
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect_conversation(conversation_id, websocket)


@ws_router.websocket("/ws/admin/triage")
async def ws_admin_triage_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
):
    """
    Kênh WebSocket realtime cho bảng điều khiển Nhân viên CSKH (`agent`) và Quản lý (`admin`).
    Quản lý chỉ nhận sự kiện của các ca được nhân viên chuyển vượt cấp lên cho mình.
    """
    principal = _authenticate_ws_token(token)
    if principal is None or principal.role not in ("admin", "agent"):
        await websocket.close(code=1008, reason="Unauthorized triage websocket")
        return

    clean_email = (principal.email or "").strip().lower()
    await ws_manager.connect_triage(websocket, role=principal.role, email=clean_email)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "channel": "triage",
                "role": principal.role,
                "email": clean_email,
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect_triage(websocket)
