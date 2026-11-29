import unittest
import uuid

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.app.core.database import SessionLocal
from backend.app.core.security import create_access_token, hash_password
from backend.app.main import app
from backend.app.models.db import Conversation, Employee, Manager, User


class WebSocketRealtimeTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.db = SessionLocal()
        suffix = uuid.uuid4().hex[:8]

        self.mgr_a_email = f"ws_mgr_a_{suffix}@enterprise.com"
        self.mgr_b_email = f"ws_mgr_b_{suffix}@enterprise.com"
        self.staff_email = f"ws_staff_{suffix}@enterprise.com"
        self.cust_a_email = f"ws_cust_a_{suffix}@example.com"
        self.cust_b_email = f"ws_cust_b_{suffix}@example.com"

        mgr_a = Manager(
            email=self.mgr_a_email,
            full_name="Quản Lý WS A",
            hashed_password=hash_password("Admin@123456"),
            is_active=True,
        )
        mgr_b = Manager(
            email=self.mgr_b_email,
            full_name="Quản Lý WS B",
            hashed_password=hash_password("Admin@123456"),
            is_active=True,
        )
        staff = Employee(
            email=self.staff_email,
            full_name="Nhân Viên WS",
            hashed_password=hash_password("Staff@123456"),
            is_active=True,
        )
        cust_a = User(
            email=self.cust_a_email,
            full_name="Khách Hàng WS A",
            hashed_password=hash_password("Cust@123456"),
            is_verified=True,
            is_active=True,
        )
        cust_b = User(
            email=self.cust_b_email,
            full_name="Khách Hàng WS B",
            hashed_password=hash_password("Cust@123456"),
            is_verified=True,
            is_active=True,
        )
        self.db.add_all([mgr_a, mgr_b, staff, cust_a, cust_b])
        self.db.flush()

        conv = Conversation(
            user_id=cust_a.id,
            customer_email=self.cust_a_email,
            customer_name="Khách Hàng WS A",
            title="Hỏi đổi size áo thể thao",
            status="escalated_staff",
            escalation_target="staff",
            escalation_reason="Cần nhân viên hỗ trợ đổi size",
        )
        self.db.add(conv)
        self.db.commit()

        self.mgr_a_id = str(mgr_a.id)
        self.mgr_b_id = str(mgr_b.id)
        self.staff_id = str(staff.id)
        self.cust_a_id = str(cust_a.id)
        self.cust_b_id = str(cust_b.id)
        self.conv_id = str(conv.id)

        self.mgr_a_token = create_access_token(
            subject=self.mgr_a_id, role="admin", email=self.mgr_a_email, full_name="Quản Lý WS A"
        )
        self.mgr_b_token = create_access_token(
            subject=self.mgr_b_id, role="admin", email=self.mgr_b_email, full_name="Quản Lý WS B"
        )
        self.staff_token = create_access_token(
            subject=self.staff_id, role="agent", email=self.staff_email, full_name="Nhân Viên WS"
        )
        self.cust_a_token = create_access_token(
            subject=self.cust_a_id, role="customer", email=self.cust_a_email, full_name="Khách Hàng WS A"
        )
        self.cust_b_token = create_access_token(
            subject=self.cust_b_id, role="customer", email=self.cust_b_email, full_name="Khách Hàng WS B"
        )
        self.db.close()

    def tearDown(self):
        db = SessionLocal()
        try:
            db.query(Conversation).filter(Conversation.id == uuid.UUID(self.conv_id)).delete()
            db.query(User).filter(User.email.in_([self.cust_a_email, self.cust_b_email])).delete(
                synchronize_session=False
            )
            db.query(Employee).filter(Employee.email == self.staff_email).delete()
            db.query(Manager).filter(Manager.email.in_([self.mgr_a_email, self.mgr_b_email])).delete(
                synchronize_session=False
            )
            db.commit()
        finally:
            db.close()

    def test_websocket_rejects_missing_or_unauthorized_tokens(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(f"/ws/conversations/{self.conv_id}"):
                pass

        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(f"/ws/admin/triage?token={self.cust_a_token}"):
                pass

        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(
                f"/ws/conversations/{self.conv_id}?token={self.cust_b_token}"
            ):
                pass

    def test_customer_receives_agent_reply_in_realtime(self):
        with self.client.websocket_connect(
            f"/ws/conversations/{self.conv_id}?token={self.cust_a_token}"
        ) as cust_ws:
            hello = cust_ws.receive_json()
            self.assertEqual(hello["type"], "connected")
            self.assertEqual(hello["conversation_id"], self.conv_id)

            res = self.client.post(
                f"/api/v1/admin/conversations/{self.conv_id}/reply",
                headers={"Authorization": f"Bearer {self.staff_token}"},
                json={"content": "Chào bạn, nhân viên đã kiểm tra đơn đổi size cho bạn ạ!"},
            )
            self.assertEqual(res.status_code, 200, res.text)

            pushed = cust_ws.receive_json()
            self.assertEqual(pushed["type"], "new_message")
            self.assertEqual(pushed["conversation_id"], self.conv_id)
            self.assertEqual(pushed["message"]["sender"], "agent")
            self.assertIn("đổi size", pushed["message"]["content"])

    def test_staff_escalate_to_manager_notifies_only_target_manager(self):
        with self.client.websocket_connect(
            f"/ws/admin/triage?token={self.mgr_a_token}"
        ) as mgr_a_ws, self.client.websocket_connect(
            f"/ws/admin/triage?token={self.mgr_b_token}"
        ) as mgr_b_ws:
            self.assertEqual(mgr_a_ws.receive_json()["type"], "connected")
            self.assertEqual(mgr_b_ws.receive_json()["type"], "connected")

            res = self.client.post(
                f"/api/v1/admin/conversations/{self.conv_id}/escalate-manager",
                headers={"Authorization": f"Bearer {self.staff_token}"},
                json={
                    "reason": "Khách yêu cầu hoàn tiền đặc biệt vượt hạn mức CSKH",
                    "manager_email": self.mgr_a_email,
                },
            )
            self.assertEqual(res.status_code, 200, res.text)

            # Quản lý A nhận ngay sự kiện conversation_escalated_manager
            mgr_a_event = mgr_a_ws.receive_json()
            self.assertEqual(mgr_a_event["type"], "conversation_escalated_manager")
            self.assertEqual(mgr_a_event["conversation_id"], self.conv_id)
            self.assertEqual(mgr_a_event["target_manager_email"], self.mgr_a_email)

            # Quản lý B KHÔNG được nhận bất kỳ sự kiện rò rỉ nào (gửi ping phải nhận ngay pong)
            mgr_b_ws.send_text("ping")
            mgr_b_next = mgr_b_ws.receive_json()
            self.assertEqual(mgr_b_next["type"], "pong")

        # Quản lý B cũng bị từ chối khi cố kết nối trực tiếp vào room hội thoại đó
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(
                f"/ws/conversations/{self.conv_id}?token={self.mgr_b_token}"
            ):
                pass


if __name__ == "__main__":
    unittest.main()
