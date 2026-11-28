import unittest
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token, hash_password
from backend.app.main import app
from backend.app.models.db import Conversation, Employee, Manager


class TestManagerEscalation(unittest.TestCase):
    """Kiểm thử chuyển yêu cầu chat từ nhân viên lên quản lý và lọc riêng theo quản lý."""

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
        self.mgr_a = Manager(
            id=uuid.uuid4(),
            email="mgr_a@enterprise.com",
            hashed_password=hash_password("123456"),
            full_name="Quản Lý A",
            is_active=True,
        )
        self.mgr_b = Manager(
            id=uuid.uuid4(),
            email="mgr_b@enterprise.com",
            hashed_password=hash_password("123456"),
            full_name="Quản Lý B",
            is_active=True,
        )
        self.agent = Employee(
            id=uuid.uuid4(),
            email="thao@enterprise.com",
            hashed_password=hash_password("123456"),
            full_name="Nguyễn Thu Thảo",
            is_active=True,
        )
        self.conv_bot = Conversation(
            id=uuid.uuid4(),
            customer_email="khach_bot@example.com",
            customer_name="Khách Bot",
            title="Hỏi size áo",
            status="bot_handling",
        )
        self.conv_staff = Conversation(
            id=uuid.uuid4(),
            customer_email="khach_staff@example.com",
            customer_name="Khách Staff",
            title="Hỏi đổi hàng",
            status="escalated_staff",
            escalation_target="staff",
            escalation_reason="Cần nhân viên tư vấn size",
        )
        self.conv_for_a = Conversation(
            id=uuid.uuid4(),
            customer_email="khach_vip@example.com",
            customer_name="Khách VIP",
            title="Khiếu nại hoàn tiền",
            status="escalated_staff",
            escalation_target="staff",
            escalation_reason="Khách yêu cầu hoàn tiền gấp",
        )
        self.conv_for_b = Conversation(
            id=uuid.uuid4(),
            customer_email="khach_b@example.com",
            customer_name="Khách B",
            title="Báo giá sỉ B2B",
            status="in_progress",
            escalation_target="staff",
            assigned_handler_name="CSKH - Nguyễn Thu Thảo",
        )
        db.add_all([self.mgr_a, self.mgr_b, self.agent, self.conv_bot, self.conv_staff, self.conv_for_a, self.conv_for_b])
        db.commit()

        self.conv_bot_id = str(self.conv_bot.id)
        self.conv_staff_id = str(self.conv_staff.id)
        self.conv_for_a_id = str(self.conv_for_a.id)
        self.conv_for_b_id = str(self.conv_for_b.id)

        self.agent_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.agent.id), 'agent', self.agent.email, self.agent.full_name)}"
        }
        self.mgr_a_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.mgr_a.id), 'admin', self.mgr_a.email, self.mgr_a.full_name)}"
        }
        self.mgr_b_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.mgr_b.id), 'admin', self.mgr_b.email, self.mgr_b.full_name)}"
        }
        db.close()

    def tearDown(self):
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)

    def test_staff_escalates_and_manager_only_sees_assigned_escalations(self):
        # 1. Nhân viên chuyển conv_for_a lên Quản lý A
        res_a = self.client.post(
            f"/api/v1/admin/conversations/{self.conv_for_a_id}/escalate-manager",
            headers=self.agent_headers,
            json={
                "reason": "Cần Quản lý A phê duyệt hoàn tiền",
                "staff_name": "Nguyễn Thu Thảo",
                "manager_email": "mgr_a@enterprise.com",
            },
        )
        self.assertEqual(res_a.status_code, 200)
        body_a = res_a.json()
        self.assertEqual(body_a["conversation"]["status"], "escalated_manager")
        self.assertEqual(body_a["conversation"]["escalation_target"], "manager")
        self.assertEqual(body_a["conversation"]["target_manager_email"], "mgr_a@enterprise.com")
        self.assertEqual(body_a["conversation"]["escalated_by_name"], "CSKH - Nguyễn Thu Thảo")

        # 2. Nhân viên chuyển conv_for_b lên Quản lý B
        res_b = self.client.post(
            f"/api/v1/admin/conversations/{self.conv_for_b_id}/escalate-manager",
            headers=self.agent_headers,
            json={
                "reason": "Báo giá sỉ 1000 áo",
                "staff_name": "Trần Thị Mai",
                "manager_email": "mgr_b@enterprise.com",
            },
        )
        self.assertEqual(res_b.status_code, 200)

        # 3. Giao diện Quản lý A chỉ hiện đúng conv_for_a (không hiện bot, staff-only, hay ca của Quản lý B)
        list_a = self.client.get(
            "/api/v1/admin/conversations",
            headers=self.mgr_a_headers,
            params={"filter": "all"},
        )
        self.assertEqual(list_a.status_code, 200)
        ids_a = [c["id"] for c in list_a.json()]
        self.assertEqual(ids_a, [self.conv_for_a_id])

        # 4. Quản lý A tiếp quản và trả lời -> cuộc chat vẫn còn trong danh sách của Quản lý A
        takeover = self.client.post(
            f"/api/v1/admin/conversations/{self.conv_for_a_id}/takeover",
            headers=self.mgr_a_headers,
            json={"handler_name": "QL - Quản Lý A"},
        )
        self.assertEqual(takeover.status_code, 200)
        self.assertEqual(takeover.json()["conversation"]["status"], "in_progress")

        list_a_after_takeover = self.client.get(
            "/api/v1/admin/conversations",
            headers=self.mgr_a_headers,
            params={"filter": "escalated_manager"},
        )
        self.assertEqual([c["id"] for c in list_a_after_takeover.json()], [self.conv_for_a_id])

        # 5. Nhân viên vẫn xem được danh sách cần hỗ trợ gồm cả escalated_staff và escalated_manager
        list_agent = self.client.get(
            "/api/v1/admin/conversations",
            headers=self.agent_headers,
            params={"filter": "needs_attention"},
        )
        agent_ids = {c["id"] for c in list_agent.json()}
        self.assertIn(self.conv_staff_id, agent_ids)
        self.assertIn(self.conv_for_a_id, agent_ids)
        self.assertNotIn(self.conv_bot_id, agent_ids)

    def test_escalate_to_unknown_manager_returns_404(self):
        res = self.client.post(
            f"/api/v1/admin/conversations/{self.conv_for_a_id}/escalate-manager",
            headers=self.agent_headers,
            json={
                "reason": "Test",
                "staff_name": "Nguyễn Thu Thảo",
                "manager_email": "missing@enterprise.com",
            },
        )
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
