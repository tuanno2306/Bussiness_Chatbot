import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token, hash_password
from backend.app.main import app
from backend.app.models.db import Conversation, Employee, Manager, Transaction, User
from backend.app.services.otp_service import OTPService


class TestRBACAndAuthAPI(unittest.TestCase):
    """Kiểm thử end-to-end đăng nhập JWT, /auth/me, RBAC 401/403 và bảo vệ sở hữu đơn hàng/hội thoại."""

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
            email="admin_a@enterprise.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Quản Lý A",
            salary=40000000,
            is_active=True,
        )
        self.mgr_b = Manager(
            id=uuid.uuid4(),
            email="admin_b@enterprise.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Quản Lý B",
            salary=35000000,
            is_active=True,
        )
        self.agent = Employee(
            id=uuid.uuid4(),
            email="agent@enterprise.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Nhân Viên 1",
            salary=15000000,
            is_active=True,
        )
        self.cust_a = User(
            id=uuid.uuid4(),
            email="cust_a@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Khách A",
            is_active=True,
            is_verified=True,
        )
        self.cust_b = User(
            id=uuid.uuid4(),
            email="cust_b@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Khách B",
            is_active=True,
            is_verified=True,
        )
        self.conv_a = Conversation(
            id=uuid.uuid4(),
            user_id=self.cust_a.id,
            customer_email=self.cust_a.email,
            customer_name=self.cust_a.full_name,
            title="Hỏi đơn hàng A",
            status="escalated_manager",
            escalation_target="manager",
            target_manager_email=self.mgr_a.email,
        )
        self.conv_b = Conversation(
            id=uuid.uuid4(),
            user_id=self.cust_b.id,
            customer_email=self.cust_b.email,
            customer_name=self.cust_b.full_name,
            title="Hỏi đơn hàng B",
            status="escalated_manager",
            escalation_target="manager",
            target_manager_email=self.mgr_b.email,
        )
        self.tx_a = Transaction(
            id=uuid.uuid4(),
            order_code="DH-100001",
            user_id=self.cust_a.id,
            customer_name=self.cust_a.full_name,
            customer_email=self.cust_a.email,
            product_name="Áo Đấu NovaPro",
            quantity=1,
            unit_price=349000,
            total_amount=349000,
            payment_method="COD",
            status="returned",
        )
        self.tx_b = Transaction(
            id=uuid.uuid4(),
            order_code="DH-200002",
            user_id=self.cust_b.id,
            customer_name=self.cust_b.full_name,
            customer_email=self.cust_b.email,
            product_name="Giày NovaStride",
            quantity=1,
            unit_price=1490000,
            total_amount=1490000,
            payment_method="VNPay",
            status="returned",
        )
        db.add_all(
            [self.mgr_a, self.mgr_b, self.agent, self.cust_a, self.cust_b, self.conv_a, self.conv_b, self.tx_a, self.tx_b]
        )
        db.commit()

        self.conv_a_id = str(self.conv_a.id)
        self.conv_b_id = str(self.conv_b.id)
        self.admin_a_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.mgr_a.id), 'admin', self.mgr_a.email, self.mgr_a.full_name)}"
        }
        self.agent_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.agent.id), 'agent', self.agent.email, self.agent.full_name)}"
        }
        self.cust_a_headers = {
            "Authorization": f"Bearer {create_access_token(str(self.cust_a.id), 'customer', self.cust_a.email, self.cust_a.full_name)}"
        }
        db.close()

    def tearDown(self):
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)

    def test_login_and_auth_me_and_otp_register_return_jwt(self):
        login_res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin_a@enterprise.com", "password": "Pass123!"},
        )
        self.assertEqual(login_res.status_code, 200)
        login_data = login_res.json()
        self.assertTrue(login_data["access_token"])
        self.assertEqual(login_data["token_type"], "bearer")
        self.assertEqual(login_data["user"]["role"], "admin")

        me_res = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {login_data['access_token']}"},
        )
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["email"], "admin_a@enterprise.com")

        otp = OTPService.generate_otp("new_cust@example.com")
        reg_res = self.client.post(
            "/api/v1/auth/verify-and-register",
            json={
                "email": "new_cust@example.com",
                "password": "Password123!",
                "full_name": "Khách Mới",
                "otp_code": otp,
            },
        )
        self.assertEqual(reg_res.status_code, 201)
        self.assertTrue(reg_res.json()["access_token"])
        self.assertEqual(reg_res.json()["user"]["role"], "customer")

    def test_unauthenticated_requests_return_401(self):
        protected = [
            ("GET", "/api/v1/auth/me"),
            ("GET", "/api/v1/admin/staff"),
            ("GET", "/api/v1/admin/managers"),
            ("GET", "/api/v1/admin/policies"),
            ("GET", "/api/v1/admin/transactions"),
            ("GET", "/api/v1/admin/conversations"),
            ("GET", "/api/v1/conversations"),
            ("GET", "/api/v1/chat/stats"),
        ]
        for method, url in protected:
            res = self.client.request(method, url)
            self.assertEqual(res.status_code, 401, f"{method} {url} returned {res.status_code}")

    def test_role_based_access_control_403(self):
        admin_only = [
            "/api/v1/admin/staff",
            "/api/v1/admin/managers",
            "/api/v1/admin/policies",
            "/api/v1/admin/transactions",
        ]
        for url in admin_only:
            self.assertEqual(self.client.get(url, headers=self.cust_a_headers).status_code, 403)
            self.assertEqual(self.client.get(url, headers=self.agent_headers).status_code, 403)

        # Agent được phép xem danh sách quản lý tối giản để chuyển ca (không chứa salary)
        mgrs_res = self.client.get("/api/v1/admin/conversations/managers", headers=self.agent_headers)
        self.assertEqual(mgrs_res.status_code, 200)
        self.assertTrue(all("salary" not in m for m in mgrs_res.json()))

        # Customer không được vào endpoint nội bộ staff/admin
        self.assertEqual(
            self.client.get("/api/v1/admin/conversations", headers=self.cust_a_headers).status_code,
            403,
        )

    def test_customer_cannot_access_other_customer_conversations_or_spoof_chat_email(self):
        # Customer A truyền customer_email của B vẫn chỉ thấy hội thoại của chính A
        res = self.client.get(
            "/api/v1/conversations",
            headers=self.cust_a_headers,
            params={"customer_email": "cust_b@example.com"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual([c["id"] for c in res.json()], [self.conv_a_id])

        # Customer A không xem được messages của conv_b
        msg_res = self.client.get(
            f"/api/v1/conversations/{self.conv_b_id}/messages",
            headers=self.cust_a_headers,
            params={"customer_email": "cust_b@example.com"},
        )
        self.assertEqual(msg_res.status_code, 404)

        # /chat/stream với JWT customer A ép customer_email = cust_a@example.com; ẩn danh thì lookup_email=None
        async def fake_stream(message, history=None, customer_email=None):
            yield f'{{"type": "done", "sources": ["test"], "confidence": 1.0}}'

        with patch("backend.app.api.v1.chat.rag_service.stream_chat", side_effect=fake_stream) as mock_stream:
            r1 = self.client.post(
                "/api/v1/chat/stream",
                headers=self.cust_a_headers,
                json={"message": "Kiểm tra đơn hàng", "customer_email": "cust_b@example.com"},
            )
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(mock_stream.call_args.kwargs["customer_email"], "cust_a@example.com")

            r2 = self.client.post(
                "/api/v1/chat/stream",
                json={"message": "Kiểm tra đơn hàng", "customer_email": "cust_b@example.com"},
            )
            self.assertEqual(r2.status_code, 200)
            self.assertIsNone(mock_stream.call_args.kwargs["customer_email"])

    def test_manager_cannot_spoof_role_or_access_other_manager_and_order_ownership(self):
        # Quản lý A truyền role=agent & manager_email của B vẫn bị ép chỉ thấy ca của A
        res = self.client.get(
            "/api/v1/admin/conversations",
            headers=self.admin_a_headers,
            params={"role": "agent", "manager_email": "admin_b@enterprise.com", "filter": "all"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual([c["id"] for c in res.json()], [self.conv_a_id])

        # Quản lý A không thể xem/cập nhật hội thoại chuyển cho Quản lý B
        self.assertEqual(
            self.client.get(f"/api/v1/admin/conversations/{self.conv_b_id}/messages", headers=self.admin_a_headers).status_code,
            403,
        )

        # Trong conv_a (của Khách A), không thể cập nhật trạng thái đơn DH-200002 (của Khách B)
        bad_order = self.client.patch(
            f"/api/v1/admin/conversations/{self.conv_a_id}/orders/DH-200002/status",
            headers=self.admin_a_headers,
            json={"status": "refunded"},
        )
        self.assertEqual(bad_order.status_code, 404)

        # Đơn DH-100001 của Khách A cập nhật thành công
        good_order = self.client.patch(
            f"/api/v1/admin/conversations/{self.conv_a_id}/orders/DH-100001/status",
            headers=self.admin_a_headers,
            json={"status": "refunded", "note": "Đã hoàn tiền"},
        )
        self.assertEqual(good_order.status_code, 200)
        self.assertEqual(good_order.json()["order"]["status"], "refunded")


if __name__ == "__main__":
    unittest.main()
