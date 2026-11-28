import unittest
import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token, hash_password
from backend.app.main import app
from backend.app.models.db import ChatMessage, Conversation, Employee, Manager, Transaction, User


class TestPhase2AnalyticsAndFeedback(unittest.TestCase):
    """Kiểm thử feedback CSAT, API thống kê KPI thật và tìm kiếm tổng hợp Ctrl+K."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        def override_get_db():
            db = self.SessionTesting()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        db = self.SessionTesting()
        now = datetime.now(timezone.utc)
        self.mgr = Manager(
            id=uuid.uuid4(),
            email="boss@enterprise.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Sếp Tổng",
            is_active=True,
        )
        self.agent = Employee(
            id=uuid.uuid4(),
            email="agent@enterprise.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Nguyễn Thu Thảo",
            is_active=True,
        )
        self.agent_inactive = Employee(
            id=uuid.uuid4(),
            email="locked_agent@enterprise.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Nhân Viên Nghỉ",
            is_active=False,
        )
        self.cust = User(
            id=uuid.uuid4(),
            email="khach@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Trần Công Tuấn",
            is_active=True,
            is_verified=True,
        )
        self.other_cust = User(
            id=uuid.uuid4(),
            email="other@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Khách Khác",
            is_active=True,
            is_verified=True,
        )
        self.conv_ai = Conversation(
            id=uuid.uuid4(),
            user_id=self.cust.id,
            customer_email=self.cust.email,
            customer_name=self.cust.full_name,
            title="Hỏi freeship",
            status="bot_handling",
            created_at=now,
            updated_at=now,
        )
        self.conv_escalated = Conversation(
            id=uuid.uuid4(),
            user_id=self.cust.id,
            customer_email=self.cust.email,
            customer_name=self.cust.full_name,
            title="Khiếu nại hoàn tiền",
            status="escalated_manager",
            escalation_target="manager",
            target_manager_email=self.mgr.email,
            created_at=now,
            updated_at=now,
        )
        self.bot_msg_1 = ChatMessage(
            id=uuid.uuid4(),
            conversation_id=self.conv_ai.id,
            sender="bot",
            sender_name="Nova AI Assistant",
            content="Đơn từ 300k được freeship ạ.",
        )
        self.bot_msg_2 = ChatMessage(
            id=uuid.uuid4(),
            conversation_id=self.conv_escalated.id,
            sender="bot",
            sender_name="Nova AI Assistant",
            content="Xin lỗi quý khách.",
        )
        self.user_msg = ChatMessage(
            id=uuid.uuid4(),
            conversation_id=self.conv_ai.id,
            sender="user",
            sender_name=self.cust.full_name,
            content="Shop có freeship không?",
        )
        self.tx = Transaction(
            id=uuid.uuid4(),
            order_code="DH-889900",
            user_id=self.cust.id,
            customer_name=self.cust.full_name,
            customer_email=self.cust.email,
            product_name="Áo Đấu NovaPro DryFit",
            product_sku="NV-AO-DRY-01",
            quantity=1,
            unit_price=349000,
            total_amount=349000,
            payment_method="VNPay",
            status="completed",
        )
        db.add_all(
            [
                self.mgr,
                self.agent,
                self.agent_inactive,
                self.cust,
                self.other_cust,
                self.conv_ai,
                self.conv_escalated,
                self.bot_msg_1,
                self.bot_msg_2,
                self.user_msg,
                self.tx,
            ]
        )
        db.commit()

        self.conv_ai_id = str(self.conv_ai.id)
        self.conv_esc_id = str(self.conv_escalated.id)
        self.bot_msg_1_id = str(self.bot_msg_1.id)
        self.bot_msg_2_id = str(self.bot_msg_2.id)
        self.user_msg_id = str(self.user_msg.id)

        self.admin_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.mgr.id), 'admin', self.mgr.email, self.mgr.full_name)}"
        }
        self.agent_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.agent.id), 'agent', self.agent.email, self.agent.full_name)}"
        }
        self.cust_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.cust.id), 'customer', self.cust.email, self.cust.full_name)}"
        }
        self.other_cust_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.other_cust.id), 'customer', self.other_cust.email, self.other_cust.full_name)}"
        }
        db.close()

    def tearDown(self):
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)

    def test_feedback_persistence_and_real_analytics_overview(self):
        # 0. Khi chưa có feedback nào: satisfaction_rate phải là None (không bịa số giả)
        init_ov = self.client.get("/api/v1/admin/analytics/overview", headers=self.admin_headers)
        self.assertEqual(init_ov.status_code, 200)
        ov0 = init_ov.json()
        self.assertEqual(ov0["total_conversations"], 2)
        self.assertEqual(ov0["conversations_today"], 2)
        self.assertEqual(ov0["ai_resolved_count"], 1)
        self.assertEqual(ov0["ai_resolved_rate"], 50.0)
        self.assertIsNone(ov0["satisfaction_rate"])
        self.assertEqual(ov0["feedback_count"], 0)
        self.assertEqual(ov0["active_staff_count"], 1)
        self.assertEqual(ov0["total_staff_count"], 2)
        self.assertEqual(ov0["pending_escalations"], 1)

        # 1. Khách gửi feedback helpful & unhelpful cho 2 tin nhắn bot
        r1 = self.client.post(
            f"/api/v1/conversations/{self.conv_ai_id}/messages/{self.bot_msg_1_id}/feedback",
            headers=self.cust_headers,
            json={"feedback": "helpful"},
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["message"]["feedback"], "helpful")

        r2 = self.client.post(
            f"/api/v1/conversations/{self.conv_esc_id}/messages/{self.bot_msg_2_id}/feedback",
            headers=self.cust_headers,
            json={"feedback": "unhelpful"},
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["message"]["feedback"], "unhelpful")
        self.assertTrue(r2.json()["message"]["is_unclear_flagged"])

        # Khách khác hoặc đánh giá tin nhắn user phải bị từ chối
        self.assertEqual(
            self.client.post(
                f"/api/v1/conversations/{self.conv_ai_id}/messages/{self.bot_msg_1_id}/feedback",
                headers=self.other_cust_headers,
                json={"feedback": "helpful"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/conversations/{self.conv_ai_id}/messages/{self.user_msg_id}/feedback",
                headers=self.cust_headers,
                json={"feedback": "helpful"},
            ).status_code,
            404,
        )

        # 2. Overview cập nhật CSAT = 50.0% (1/2)
        ov1 = self.client.get("/api/v1/admin/analytics/overview", headers=self.agent_headers).json()
        self.assertEqual(ov1["helpful_count"], 1)
        self.assertEqual(ov1["unhelpful_count"], 1)
        self.assertEqual(ov1["feedback_count"], 2)
        self.assertEqual(ov1["satisfaction_rate"], 50.0)

        # Customer không được xem analytics
        self.assertEqual(
            self.client.get("/api/v1/admin/analytics/overview", headers=self.cust_headers).status_code,
            403,
        )

    def test_global_quick_search_ctrl_k(self):
        # Tìm theo mã đơn #DH-889900 với quyền admin
        res_order = self.client.get(
            "/api/v1/admin/search",
            headers=self.admin_headers,
            params={"q": "#DH-889900"},
        )
        self.assertEqual(res_order.status_code, 200)
        data = res_order.json()
        self.assertEqual(len(data["transactions"]), 1)
        self.assertEqual(data["transactions"][0]["order_code"], "DH-889900")

        # Tìm file policy
        res_pol = self.client.get(
            "/api/v1/admin/search",
            headers=self.admin_headers,
            params={"q": "doi_tra"},
        )
        self.assertEqual(res_pol.status_code, 200)
        self.assertTrue(any("doi_tra" in p["filename"] for p in res_pol.json()["policies"]))

        # Agent tìm được hội thoại của khách nhưng không nhận transaction/policy
        res_agent = self.client.get(
            "/api/v1/admin/search",
            headers=self.agent_headers,
            params={"q": "freeship"},
        )
        self.assertEqual(res_agent.status_code, 200)
        self.assertEqual(len(res_agent.json()["conversations"]), 1)
        self.assertEqual(res_agent.json()["transactions"], [])


if __name__ == "__main__":
    unittest.main()
