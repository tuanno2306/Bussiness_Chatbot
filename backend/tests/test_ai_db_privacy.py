import unittest
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.agent_prompt import get_system_prompt
from backend.app.core.database import Base
from backend.app.core.security import hash_password
from backend.app.models.db import Transaction, User
from backend.app.services.ai_db_service import AIDataAccessService


class TestAIDataAccessPrivacyAndIdentity(unittest.TestCase):
    """Kiểm thử nhận diện khách hàng đã đăng nhập và chống lộ đơn hàng khách khác (IDOR)."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        db = self.SessionTesting()
        self.cust_a = User(
            id=uuid.uuid4(),
            email="cust_a@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Trần Công Tuấn",
            phone_number="0912345678",
            is_active=True,
            is_verified=False,  # Kể cả chưa OTP verify, đã đăng nhập JWT vẫn phải nhận diện đúng
        )
        self.cust_b = User(
            id=uuid.uuid4(),
            email="cust_b@example.com",
            hashed_password=hash_password("Pass123!"),
            full_name="Nguyễn Văn B",
            phone_number="0943054383",
            is_active=True,
            is_verified=True,
        )
        self.tx_a1 = Transaction(
            id=uuid.uuid4(),
            order_code="DH-216109",
            user_id=self.cust_a.id,
            customer_name=self.cust_a.full_name,
            customer_email=self.cust_a.email,
            product_name="Áo Khoác Gió Chống Nước NovaWind",
            product_sku="JKT-WIND-01",
            size="L",
            quantity=1,
            unit_price=690000,
            total_amount=690000,
            payment_method="Chuyển khoản",
            status="cancelled",
        )
        self.tx_a2 = Transaction(
            id=uuid.uuid4(),
            order_code="DH-323351",
            user_id=self.cust_a.id,
            customer_name=self.cust_a.full_name,
            customer_email=self.cust_a.email,
            product_name="Áo Đấu NovaPro DryFit 2026",
            product_sku="TSH-PRO-26",
            size="S",
            quantity=1,
            unit_price=349000,
            total_amount=349000,
            payment_method="Chuyển khoản",
            status="shipping",
        )
        self.tx_b1 = Transaction(
            id=uuid.uuid4(),
            order_code="DH-565448",
            user_id=self.cust_b.id,
            customer_name=self.cust_b.full_name,
            customer_email=self.cust_b.email,
            product_name="Giày Chạy Bộ NovaStride Carbon",
            product_sku="SHO-STRIDE-09",
            size="42",
            quantity=1,
            unit_price=1490000,
            total_amount=1490000,
            payment_method="VNPay",
            status="completed",
        )
        db.add_all([self.cust_a, self.cust_b, self.tx_a1, self.tx_a2, self.tx_b1])
        db.commit()
        db.close()

        self.service = AIDataAccessService()

    def tearDown(self):
        Base.metadata.drop_all(bind=self.engine)

    def test_logged_in_customer_gets_own_orders_without_verification_prompt(self):
        with patch("backend.app.services.ai_db_service.SessionLocal", self.SessionTesting):
            ctx = self.service.lookup_context_for_query(
                "liệt kê cho tôi tất cả các đơn hàng của tôi",
                customer_email="cust_a@example.com",
            )
        self.assertIn("Trần Công Tuấn", ctx)
        self.assertIn("ĐÃ ĐĂNG NHẬP HỢP LỆ TRÊN HỆ THỐNG", ctx)
        self.assertNotIn("Chưa xác thực", ctx)
        self.assertIn("#DH-216109", ctx)
        self.assertIn("#DH-323351", ctx)
        self.assertNotIn("#DH-565448", ctx)
        self.assertNotIn("Nguyễn Văn B", ctx)

    def test_logged_in_customer_identified_even_on_general_advice_query(self):
        with patch("backend.app.services.ai_db_service.SessionLocal", self.SessionTesting):
            ctx = self.service.lookup_context_for_query(
                "tư vấn giúp mình chọn size áo chạy bộ",
                customer_email="cust_a@example.com",
            )
        self.assertIn("Trần Công Tuấn", ctx)
        self.assertIn("#DH-323351", ctx)
        self.assertNotIn("#DH-565448", ctx)

    def test_other_customer_phone_email_or_order_code_cannot_leak_data(self):
        with patch("backend.app.services.ai_db_service.SessionLocal", self.SessionTesting):
            ctx_phone = self.service.lookup_context_for_query(
                "số điện thoại của tôi là 0943054383, liệt kê đơn hàng",
                customer_email="cust_a@example.com",
            )
            ctx_email = self.service.lookup_context_for_query(
                "xem đơn hàng của cust_b@example.com",
                customer_email="cust_a@example.com",
            )
            ctx_order = self.service.lookup_context_for_query(
                "kiểm tra đơn hàng #DH-565448 giúp tôi",
                customer_email="cust_a@example.com",
            )

        for ctx in (ctx_phone, ctx_email):
            self.assertIn("LƯU Ý BẢO MẬT QUYỀN RIÊNG TƯ", ctx)
            self.assertNotIn("DH-565448", ctx)
            self.assertNotIn("Giày Chạy Bộ NovaStride Carbon", ctx)
            self.assertIn("#DH-216109", ctx)

        self.assertIn("Không tìm thấy đơn hàng #DH-565448 thuộc tài khoản của Trần Công Tuấn", ctx_order)
        self.assertNotIn("Giày Chạy Bộ NovaStride Carbon", ctx_order)

    def test_guest_cannot_lookup_orders_by_phone(self):
        with patch("backend.app.services.ai_db_service.SessionLocal", self.SessionTesting):
            ctx = self.service.lookup_context_for_query(
                "tra cứu đơn hàng theo số điện thoại 0943054383",
                customer_email=None,
            )
        self.assertIn("CHƯA ĐĂNG NHẬP", ctx)
        self.assertNotIn("DH-565448", ctx)
        self.assertNotIn("DH-216109", ctx)

    def test_system_prompt_places_customer_context_before_rag_context(self):
        prompt = get_system_prompt(
            retrieved_context="RAG_DOC_MARKER",
            customer_context="CUSTOMER_CTX_MARKER",
        )
        self.assertIn("CUSTOMER_CTX_MARKER", prompt)
        self.assertIn("RAG_DOC_MARKER", prompt)
        self.assertLess(prompt.index("CUSTOMER_CTX_MARKER"), prompt.index("RAG_DOC_MARKER"))

    def test_system_prompt_injects_vietnam_current_datetime(self):
        # 2026-04-10 18:30 UTC == 2026-04-11 01:30 UTC+7 (Thứ Bảy)
        fixed_utc = datetime(2026, 4, 10, 18, 30, tzinfo=timezone.utc)
        prompt = get_system_prompt(now=fixed_utc)
        self.assertIn("Thứ Bảy, ngày 11/04/2026, lúc 01:30 (giờ Việt Nam, UTC+7)", prompt)


if __name__ == "__main__":
    unittest.main()
