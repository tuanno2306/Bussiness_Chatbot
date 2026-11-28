import unittest
import uuid
from datetime import timedelta
from unittest.mock import patch

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.auth_deps import get_current_principal, get_optional_principal, require_roles
from backend.app.core.config import settings
from backend.app.core.database import Base, get_db
from backend.app.core.security import create_access_token, decode_access_token, hash_password
from backend.app.models.db import Employee, Manager, User


class TestJWTSecurityAndAuthDeps(unittest.TestCase):
    """Kiểm thử tạo/giải mã JWT và dependency get_current_principal / require_roles."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        db = self.SessionTesting()
        self.admin_id = uuid.uuid4()
        self.agent_id = uuid.uuid4()
        self.customer_id = uuid.uuid4()
        self.locked_id = uuid.uuid4()

        db.add_all(
            [
                Manager(
                    id=self.admin_id,
                    email="boss@enterprise.com",
                    hashed_password=hash_password("123456"),
                    full_name="Sếp Admin",
                    is_active=True,
                ),
                Employee(
                    id=self.agent_id,
                    email="staff@enterprise.com",
                    hashed_password=hash_password("123456"),
                    full_name="Nhân Viên CSKH",
                    is_active=True,
                ),
                User(
                    id=self.customer_id,
                    email="customer@example.com",
                    hashed_password=hash_password("123456"),
                    full_name="Khách Hàng",
                    is_active=True,
                    is_verified=True,
                ),
                Employee(
                    id=self.locked_id,
                    email="locked@enterprise.com",
                    hashed_password=hash_password("123456"),
                    full_name="Nhân Viên Bị Khóa",
                    is_active=False,
                ),
            ]
        )
        db.commit()
        db.close()

        test_app = FastAPI()

        def override_get_db():
            session = self.SessionTesting()
            try:
                yield session
            finally:
                session.close()

        test_app.dependency_overrides[get_db] = override_get_db

        @test_app.get("/me")
        def read_me(principal=Depends(get_current_principal)):
            return {"id": str(principal.id), "role": principal.role, "email": principal.email}

        @test_app.get("/optional")
        def read_optional(principal=Depends(get_optional_principal)):
            return {"authenticated": principal is not None, "role": principal.role if principal else None}

        @test_app.get("/admin-only")
        def admin_only(principal=Depends(require_roles("admin"))):
            return {"ok": True, "role": principal.role}

        @test_app.get("/staff-or-admin")
        def staff_or_admin(principal=Depends(require_roles("admin", "agent"))):
            return {"ok": True, "role": principal.role}

        self.client = TestClient(test_app)

    def tearDown(self):
        Base.metadata.drop_all(bind=self.engine)

    def test_create_and_decode_token_roundtrip(self):
        with patch.object(settings, "JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long"):
            token = create_access_token(
                subject=str(self.admin_id),
                role="admin",
                email="Boss@Enterprise.com",
                full_name="Sếp Admin",
            )
            payload = decode_access_token(token)
            self.assertEqual(payload["sub"], str(self.admin_id))
            self.assertEqual(payload["role"], "admin")
            self.assertEqual(payload["email"], "boss@enterprise.com")
            self.assertEqual(payload["full_name"], "Sếp Admin")

    def test_expired_and_tampered_tokens_raise_401(self):
        with patch.object(settings, "JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long"):
            expired = create_access_token(
                subject=str(self.admin_id),
                role="admin",
                email="boss@enterprise.com",
                full_name="Sếp Admin",
                expires_delta=timedelta(seconds=-5),
            )
            with self.assertRaises(HTTPException) as ctx_exp:
                decode_access_token(expired)
            self.assertEqual(ctx_exp.exception.status_code, 401)

            with self.assertRaises(HTTPException) as ctx_bad:
                decode_access_token(expired + "tampered")
            self.assertEqual(ctx_bad.exception.status_code, 401)

    def test_production_requires_explicit_jwt_secret(self):
        with patch.object(settings, "APP_ENV", "production"), patch.object(settings, "JWT_SECRET_KEY", ""):
            with self.assertRaises(RuntimeError):
                create_access_token(
                    subject=str(self.admin_id),
                    role="admin",
                    email="boss@enterprise.com",
                    full_name="Sếp Admin",
                )

    def test_auth_deps_and_rbac_enforcement(self):
        with patch.object(settings, "JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long"):
            # Missing token -> 401 on protected routes, None on optional
            self.assertEqual(self.client.get("/me").status_code, 401)
            self.assertEqual(self.client.get("/admin-only").status_code, 401)
            opt_anon = self.client.get("/optional")
            self.assertEqual(opt_anon.status_code, 200)
            self.assertFalse(opt_anon.json()["authenticated"])

            admin_tok = create_access_token(str(self.admin_id), "admin", "boss@enterprise.com", "Sếp Admin")
            agent_tok = create_access_token(str(self.agent_id), "agent", "staff@enterprise.com", "Nhân Viên")
            cust_tok = create_access_token(str(self.customer_id), "customer", "customer@example.com", "Khách")
            locked_tok = create_access_token(str(self.locked_id), "agent", "locked@enterprise.com", "Khóa")

            # Admin can access both admin-only and staff-or-admin
            self.assertEqual(
                self.client.get("/admin-only", headers={"Authorization": f"Bearer {admin_tok}"}).status_code,
                200,
            )
            self.assertEqual(
                self.client.get("/staff-or-admin", headers={"Authorization": f"Bearer {admin_tok}"}).status_code,
                200,
            )

            # Agent gets 403 on admin-only, 200 on staff-or-admin
            self.assertEqual(
                self.client.get("/admin-only", headers={"Authorization": f"Bearer {agent_tok}"}).status_code,
                403,
            )
            self.assertEqual(
                self.client.get("/staff-or-admin", headers={"Authorization": f"Bearer {agent_tok}"}).status_code,
                200,
            )

            # Customer gets 403 on staff-or-admin, 200 on /me and /optional
            self.assertEqual(
                self.client.get("/staff-or-admin", headers={"Authorization": f"Bearer {cust_tok}"}).status_code,
                403,
            )
            opt_cust = self.client.get("/optional", headers={"Authorization": f"Bearer {cust_tok}"})
            self.assertTrue(opt_cust.json()["authenticated"])
            self.assertEqual(opt_cust.json()["role"], "customer")

            # Locked account gets 403 even with valid token
            self.assertEqual(
                self.client.get("/me", headers={"Authorization": f"Bearer {locked_tok}"}).status_code,
                403,
            )


if __name__ == "__main__":
    unittest.main()
