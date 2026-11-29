import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.core.rate_limiter import SlidingWindowRateLimiter, rate_limiter
from backend.app.main import app


class TestRateLimiterAndHealth(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        rate_limiter.reset()

    def tearDown(self):
        rate_limiter.reset()

    def test_sliding_window_limiter_enforces_quota(self):
        limiter = SlidingWindowRateLimiter()
        self.assertEqual(limiter.allow("ip1", max_requests=2, window_seconds=60), (True, 0))
        self.assertEqual(limiter.allow("ip1", max_requests=2, window_seconds=60), (True, 0))
        allowed, retry_after = limiter.allow("ip1", max_requests=2, window_seconds=60)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 1)
        # IP khác không bị ảnh hưởng
        self.assertEqual(limiter.allow("ip2", max_requests=2, window_seconds=60), (True, 0))

    def test_send_otp_endpoint_rate_limited(self):
        with patch.object(settings, "OTP_RATE_LIMIT_PER_MINUTE", 2), patch(
            "backend.app.api.v1.auth.AuthService.check_email_exists_in_any_table",
            return_value=False,
        ), patch(
            "backend.app.api.v1.auth.OTPService.generate_otp",
            return_value="123456",
        ), patch(
            "backend.app.api.v1.auth.EmailService.send_otp_email",
            return_value={"dev_otp": "123456"},
        ):
            headers = {"X-Forwarded-For": "203.0.113.10"}
            payload = {"email": "ratelimit_otp_test@example.com", "full_name": "Test OTP"}

            r1 = self.client.post("/api/v1/auth/send-otp", json=payload, headers=headers)
            r2 = self.client.post("/api/v1/auth/send-otp", json=payload, headers=headers)
            r3 = self.client.post("/api/v1/auth/send-otp", json=payload, headers=headers)

            self.assertEqual(r1.status_code, 200, r1.text)
            self.assertEqual(r2.status_code, 200, r2.text)
            self.assertEqual(r3.status_code, 429, r3.text)
            self.assertIn("Retry-After", r3.headers)

    def test_chat_stream_endpoint_rate_limited(self):
        async def fake_stream(*args, **kwargs):
            yield json.dumps({"type": "token", "content": "Xin chào!"})
            yield json.dumps({"type": "done", "sources": ["test"], "confidence": 1.0})

        with patch.object(settings, "CHAT_RATE_LIMIT_PER_MINUTE", 2), patch(
            "backend.app.api.v1.chat.rag_service.stream_chat",
            side_effect=fake_stream,
        ):
            headers = {"X-Forwarded-For": "203.0.113.20"}
            payload = {"message": "Xin chào shop"}

            r1 = self.client.post("/api/v1/chat/stream", json=payload, headers=headers)
            r2 = self.client.post("/api/v1/chat/stream", json=payload, headers=headers)
            r3 = self.client.post("/api/v1/chat/stream", json=payload, headers=headers)

            self.assertEqual(r1.status_code, 200, r1.text)
            self.assertEqual(r2.status_code, 200, r2.text)
            self.assertEqual(r3.status_code, 429, r3.text)
            self.assertIn("Retry-After", r3.headers)

    def test_health_endpoint_stays_up_when_milvus_offline(self):
        res_ok = self.client.get("/health")
        self.assertEqual(res_ok.status_code, 200)
        body_ok = res_ok.json()
        self.assertIn(body_ok["status"], ("healthy", "degraded"))
        self.assertTrue(body_ok["database"]["connected"])

        with patch(
            "backend.app.api.v1.chat.rag_service.milvus_service.get_stats",
            return_value={"exists": False, "count": 0, "connected": False},
        ):
            res_degraded = self.client.get("/health")
            self.assertEqual(res_degraded.status_code, 200)
            body_deg = res_degraded.json()
            self.assertEqual(body_deg["status"], "degraded")
            self.assertFalse(body_deg["milvus"]["connected"])


if __name__ == "__main__":
    unittest.main()
