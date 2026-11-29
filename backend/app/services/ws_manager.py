import asyncio
import logging
from typing import Any, Dict, Optional, Set, Tuple

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder

logger = logging.getLogger("uvicorn.error")


class ConnectionManager:
    """
    Quản lý kết nối WebSocket thời gian thực cho luồng CSKH HITL:
    - `conversation_rooms`: nhóm theo conversation_id (Khách hàng / Nhân viên / Quản lý cùng xem 1 phiên).
    - `triage_connections`: nhóm theo vai trò (`agent` / `admin`) và email để đẩy cảnh báo theo đúng phân quyền.
    """

    def __init__(self) -> None:
        self.conversation_rooms: Dict[str, Set[WebSocket]] = {}
        self.triage_connections: Dict[WebSocket, Dict[str, str]] = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def _capture_loop(self) -> None:
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            pass

    async def connect_conversation(self, conversation_id: str, websocket: WebSocket) -> None:
        self._capture_loop()
        await websocket.accept()
        room = self.conversation_rooms.setdefault(conversation_id, set())
        room.add(websocket)

    def disconnect_conversation(self, conversation_id: str, websocket: WebSocket) -> None:
        room = self.conversation_rooms.get(conversation_id)
        if not room:
            return
        room.discard(websocket)
        if not room:
            self.conversation_rooms.pop(conversation_id, None)

    async def connect_triage(self, websocket: WebSocket, role: str, email: str) -> None:
        self._capture_loop()
        await websocket.accept()
        self.triage_connections[websocket] = {
            "role": role,
            "email": email.strip().lower(),
        }

    def disconnect_triage(self, websocket: WebSocket) -> None:
        self.triage_connections.pop(websocket, None)

    async def _safe_send(self, websocket: WebSocket, data: Dict[str, Any]) -> bool:
        try:
            await websocket.send_json(data)
            return True
        except Exception as exc:
            logger.debug(f"[WS] Ngắt kết nối client lỗi khi gửi sự kiện: {exc}")
            return False

    async def broadcast_conversation_event(
        self,
        conversation_id: str,
        payload: Dict[str, Any],
    ) -> None:
        """Đẩy sự kiện tới tất cả các tab đang mở cùng phiên hội thoại."""
        room = list(self.conversation_rooms.get(conversation_id, ()))
        if not room:
            return
        encoded = jsonable_encoder(payload)
        dead: list[WebSocket] = []
        for ws in room:
            ok = await self._safe_send(ws, encoded)
            if not ok:
                dead.append(ws)
        for ws in dead:
            self.disconnect_conversation(conversation_id, ws)

    async def broadcast_triage_event(
        self,
        payload: Dict[str, Any],
        *,
        escalation_target: Optional[str] = None,
        conv_status: Optional[str] = None,
        target_manager_email: Optional[str] = None,
    ) -> None:
        """
        Đẩy sự kiện tới bảng điều khiển CSKH/Quản lý theo đúng quy tắc cách ly dữ liệu:
        - Nhân viên (`agent`): nhận mọi sự kiện hội thoại.
        - Quản lý (`admin`): CHỈ nhận các phiên được nhân viên chuyển cấp lên Quản lý
          (`escalation_target == 'manager'` hoặc `status == 'escalated_manager'`)
          và khớp `target_manager_email` (hoặc chưa gán manager cụ thể).
        """
        if not self.triage_connections:
            return

        encoded = jsonable_encoder(payload)
        is_manager_scope = escalation_target == "manager" or conv_status == "escalated_manager"
        clean_target_mgr = target_manager_email.strip().lower() if target_manager_email else None

        dead: list[WebSocket] = []
        for ws, meta in list(self.triage_connections.items()):
            role = meta.get("role")
            email = meta.get("email", "")

            if role == "admin":
                if not is_manager_scope:
                    continue
                if clean_target_mgr is not None and email != clean_target_mgr:
                    continue
            elif role != "agent":
                continue

            ok = await self._safe_send(ws, encoded)
            if not ok:
                dead.append(ws)

        for ws in dead:
            self.disconnect_triage(ws)

    async def broadcast_all(
        self,
        *,
        conversation_id: str,
        conversation_payload: Optional[Dict[str, Any]] = None,
        triage_payload: Optional[Dict[str, Any]] = None,
        escalation_target: Optional[str] = None,
        conv_status: Optional[str] = None,
        target_manager_email: Optional[str] = None,
    ) -> None:
        if conversation_payload is not None:
            await self.broadcast_conversation_event(conversation_id, conversation_payload)
        if triage_payload is not None:
            await self.broadcast_triage_event(
                triage_payload,
                escalation_target=escalation_target,
                conv_status=conv_status,
                target_manager_email=target_manager_email,
            )

    def has_active_subscribers(self, conversation_id: Optional[str] = None) -> bool:
        if self.triage_connections:
            return True
        if conversation_id and self.conversation_rooms.get(conversation_id):
            return True
        return False

    def notify_from_thread(
        self,
        *,
        conversation_id: str,
        conversation_payload: Optional[Dict[str, Any]] = None,
        triage_payload: Optional[Dict[str, Any]] = None,
        escalation_target: Optional[str] = None,
        conv_status: Optional[str] = None,
        target_manager_email: Optional[str] = None,
    ) -> None:
        """
        Gửi sự kiện WebSocket an toàn từ các sync route handler (chạy trong AnyIO worker thread).
        Nếu chưa có client nào kết nối thì bỏ qua ngay lập tức (O(1)).
        """
        if not self.has_active_subscribers(conversation_id):
            return

        loop = self._loop
        if loop is None or loop.is_closed() or not loop.is_running():
            return

        coro = self.broadcast_all(
            conversation_id=conversation_id,
            conversation_payload=conversation_payload,
            triage_payload=triage_payload,
            escalation_target=escalation_target,
            conv_status=conv_status,
            target_manager_email=target_manager_email,
        )

        try:
            running = asyncio.get_running_loop()
            if running is loop:
                loop.create_task(coro)
                return
        except RuntimeError:
            pass

        try:
            future = asyncio.run_coroutine_threadsafe(coro, loop)
            future.result(timeout=2.0)
        except Exception as exc:
            logger.debug(f"[WS] Không thể đẩy sự kiện từ sync thread: {exc}")


ws_manager = ConnectionManager()
