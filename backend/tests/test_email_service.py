import base64
import email
from email.header import decode_header, make_header
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from backend.app.api.v1.auth import send_otp
from backend.app.core.config import settings
from backend.app.models.schemas import SendOtpRequest
from backend.app.services.email_service import (
    BREVO_API_URL,
    GMAIL_SEND_URL,
    GMAIL_TOKEN_URL,
    RESEND_API_URL,
    EmailService,
)
from backend.app.services.otp_service import OTPService


class TestEmailServiceOTP(unittest.TestCase):
    """Kiểm thử gửi OTP qua Gmail API OAuth2 / Webhook / Brevo / Resend và hành vi lỗi production."""

    def setUp(self):
        EmailService._clear_gmail_token_cache()
        OTPService._otp_store.clear()

    def tearDown(self):
        EmailService._clear_gmail_token_cache()
        OTPService._otp_store.clear()

    def test_send_via_gmail_api_prioritized_first_and_encodes_utf8_mime(self):
        token_resp = MagicMock(status_code=200, text='{"access_token":"ya29.test","expires_in":3600}')
        token_resp.json.return_value = {"access_token": "ya29.test", "expires_in": 3600}

        send_resp = MagicMock(status_code=200, text='{"id":"msg_123"}')
        send_resp.json.return_value = {"id": "msg_123"}

        with patch.object(settings, "GMAIL_CLIENT_ID", "cid-123"), patch.object(
            settings, "GMAIL_CLIENT_SECRET", "csec-456"
        ), patch.object(settings, "GMAIL_REFRESH_TOKEN", "rtok-789"), patch.object(
            settings, "GMAIL_SENDER_EMAIL", "noct2306@gmail.com"
        ), patch.object(
            settings, "EMAIL_WEBHOOK_URL", "https://script.google.com/macros/s/ignored/exec"
        ), patch.object(
            settings, "BREVO_API_KEY", "xkeysib-ignored"
        ), patch(
            "backend.app.services.email_service.requests.post",
            side_effect=[token_resp, send_resp],
        ) as mock_post:
            res = EmailService.send_otp_email("customer@gmail.com", "345678", "Trần Công Tuấn")

        self.assertTrue(res["sent"])
        self.assertEqual(res["method"], "gmail_api")
        self.assertIsNone(res["dev_otp"])
        self.assertEqual(mock_post.call_count, 2)
        self.assertEqual(mock_post.call_args_list[0].args[0], GMAIL_TOKEN_URL)
        self.assertEqual(mock_post.call_args_list[1].args[0], GMAIL_SEND_URL)
        self.assertEqual(
            mock_post.call_args_list[1].kwargs["headers"]["Authorization"],
            "Bearer ya29.test",
        )

        raw_b64 = mock_post.call_args_list[1].kwargs["json"]["raw"]
        mime_msg = email.message_from_bytes(base64.urlsafe_b64decode(raw_b64.encode("ascii")))
        decoded_subject = str(make_header(decode_header(mime_msg["Subject"])))
        self.assertEqual(decoded_subject, "Mã xác nhận đăng ký tài khoản Nova AI Assistant - NovaSport")
        self.assertNotIn("345678", decoded_subject)
        self.assertEqual(mime_msg["To"], "customer@gmail.com")
        self.assertIn("noct2306@gmail.com", mime_msg["From"])
        parts = {part.get_content_type(): part.get_payload(decode=True).decode("utf-8") for part in mime_msg.walk() if part.get_content_maintype() == "text"}
        self.assertIn("text/plain", parts)
        self.assertIn("text/html", parts)
        self.assertIn("345678", parts["text/plain"])
        self.assertIn("345678", parts["text/html"])
        self.assertIn("Trần Công Tuấn", parts["text/html"])

    def test_gmail_api_caches_access_token_and_retries_once_on_401(self):
        token_resp_1 = MagicMock(status_code=200, text='{"access_token":"tok-1","expires_in":3600}')
        token_resp_1.json.return_value = {"access_token": "tok-1", "expires_in": 3600}

        send_ok_1 = MagicMock(status_code=200, text='{"id":"m1"}')
        send_ok_1.json.return_value = {"id": "m1"}

        send_ok_2 = MagicMock(status_code=200, text='{"id":"m2"}')
        send_ok_2.json.return_value = {"id": "m2"}

        send_401 = MagicMock(status_code=401, text='{"error":{"code":401}}')
        token_resp_2 = MagicMock(status_code=200, text='{"access_token":"tok-2","expires_in":3600}')
        token_resp_2.json.return_value = {"access_token": "tok-2", "expires_in": 3600}
        send_ok_3 = MagicMock(status_code=200, text='{"id":"m3"}')
        send_ok_3.json.return_value = {"id": "m3"}

        with patch.object(settings, "GMAIL_CLIENT_ID", "cid-123"), patch.object(
            settings, "GMAIL_CLIENT_SECRET", "csec-456"
        ), patch.object(settings, "GMAIL_REFRESH_TOKEN", "rtok-789"), patch(
            "backend.app.services.email_service.requests.post",
            side_effect=[token_resp_1, send_ok_1, send_ok_2, send_401, token_resp_2, send_ok_3],
        ) as mock_post:
            r1 = EmailService.send_otp_email("u1@gmail.com", "111111", "User 1")
            r2 = EmailService.send_otp_email("u2@gmail.com", "222222", "User 2")
            r3 = EmailService.send_otp_email("u3@gmail.com", "333333", "User 3")

        self.assertTrue(r1["sent"])
        self.assertTrue(r2["sent"])
        self.assertTrue(r3["sent"])
        # Gọi 6 lần: token1 -> send1 -> send2 (dùng cache) -> send3(401) -> token2 -> send3(ok)
        self.assertEqual(mock_post.call_count, 6)
        self.assertEqual(mock_post.call_args_list[2].args[0], GMAIL_SEND_URL)
        self.assertEqual(mock_post.call_args_list[2].kwargs["headers"]["Authorization"], "Bearer tok-1")
        self.assertEqual(mock_post.call_args_list[5].kwargs["headers"]["Authorization"], "Bearer tok-2")

    def test_gmail_api_invalid_grant_fails_cleanly_on_production(self):
        err_resp = MagicMock(status_code=400, text='{"error":"invalid_grant"}')
        err_resp.json.return_value = {"error": "invalid_grant"}

        with patch.object(settings, "APP_ENV", "production"), patch.object(
            settings, "GMAIL_CLIENT_ID", "cid-123"
        ), patch.object(settings, "GMAIL_CLIENT_SECRET", "csec-456"), patch.object(
            settings, "GMAIL_REFRESH_TOKEN", "expired-token"
        ), patch.object(settings, "EMAIL_WEBHOOK_URL", ""), patch.object(
            settings, "BREVO_API_KEY", ""
        ), patch.object(settings, "RESEND_API_KEY", ""), patch.object(
            settings, "SMTP_HOST", ""
        ), patch(
            "backend.app.services.email_service.requests.post", return_value=err_resp
        ):
            res = EmailService.send_otp_email("user@gmail.com", "999888", "Prod User")

        self.assertFalse(res["sent"])
        self.assertIsNone(res["dev_otp"])
        self.assertEqual(res["method"], "failed")
        self.assertIn("invalid_grant", str(res.get("error", "")))

    def test_send_via_google_apps_script_webhook_when_gmail_api_not_configured(self):
        mock_resp = MagicMock(status_code=200, text='{"ok": true}')
        mock_resp.json.return_value = {"ok": True}
        with patch.object(settings, "GMAIL_CLIENT_ID", ""), patch.object(
            settings, "EMAIL_WEBHOOK_URL", "https://script.google.com/macros/s/demo/exec"
        ), patch.object(settings, "EMAIL_WEBHOOK_SECRET", "my-secret"), patch.object(
            settings, "BREVO_API_KEY", "xkeysib-ignored"
        ), patch("backend.app.services.email_service.requests.post", return_value=mock_resp) as mock_post:
            res = EmailService.send_otp_email("hocgioi1972@gmail.com", "246810", "Trần Công Tuấn")

        self.assertTrue(res["sent"])
        self.assertEqual(res["method"], "email_webhook")
        self.assertIsNone(res["dev_otp"])
        self.assertEqual(mock_post.call_args.args[0], "https://script.google.com/macros/s/demo/exec")
        self.assertEqual(mock_post.call_args.kwargs["json"]["secret"], "my-secret")
        self.assertEqual(mock_post.call_args.kwargs["json"]["to"], "hocgioi1972@gmail.com")

    def test_webhook_rejects_html_200_page_on_production(self):
        html_resp = MagicMock(
            status_code=200,
            text="<!DOCTYPE html><html><body>Sign in - Google Accounts</body></html>",
            headers={"Content-Type": "text/html; charset=utf-8"},
        )
        html_resp.json.side_effect = ValueError("No JSON object could be decoded")

        with patch.object(settings, "APP_ENV", "production"), patch.object(
            settings, "GMAIL_CLIENT_ID", ""
        ), patch.object(
            settings, "EMAIL_WEBHOOK_URL", "https://script.google.com/macros/s/demo/exec"
        ), patch.object(settings, "BREVO_API_KEY", ""), patch.object(
            settings, "RESEND_API_KEY", ""
        ), patch.object(settings, "SMTP_HOST", ""), patch(
            "backend.app.services.email_service.requests.post", return_value=html_resp
        ):
            res = EmailService.send_otp_email("user@gmail.com", "246810", "Prod User")

        self.assertFalse(res["sent"])
        self.assertIsNone(res["dev_otp"])
        self.assertEqual(res["method"], "failed")
        self.assertIn("không phải JSON", str(res.get("error", "")))

    def test_send_via_brevo_api_prioritized_over_smtp(self):
        mock_resp = MagicMock(status_code=201, text='{"messageId":"<ok>"}')
        with patch.object(settings, "GMAIL_CLIENT_ID", ""), patch.object(
            settings, "EMAIL_WEBHOOK_URL", ""
        ), patch.object(settings, "BREVO_API_KEY", "xkeysib-test-key"), patch.object(
            settings, "RESEND_API_KEY", ""
        ), patch.object(settings, "SMTP_FROM_EMAIL", "sender@example.com"), patch.object(
            settings, "SMTP_HOST", "smtp.gmail.com"
        ), patch("backend.app.services.email_service.requests.post", return_value=mock_resp) as mock_post:
            res = EmailService.send_otp_email("user@gmail.com", "123456", "Trần Công Tuấn")

        self.assertTrue(res["sent"])
        self.assertEqual(res["method"], "brevo_api")
        self.assertIsNone(res["dev_otp"])
        mock_post.assert_called_once()
        self.assertEqual(mock_post.call_args.args[0], BREVO_API_URL)
        self.assertEqual(mock_post.call_args.kwargs["headers"]["api-key"], "xkeysib-test-key")

    def test_send_via_resend_api_when_configured(self):
        mock_resp = MagicMock(status_code=200, text='{"id":"re_123"}')
        with patch.object(settings, "GMAIL_CLIENT_ID", ""), patch.object(
            settings, "EMAIL_WEBHOOK_URL", ""
        ), patch.object(settings, "BREVO_API_KEY", ""), patch.object(
            settings, "RESEND_API_KEY", "re_test_key"
        ), patch.object(settings, "SMTP_FROM_EMAIL", "no-reply@novasport.vn"), patch(
            "backend.app.services.email_service.requests.post", return_value=mock_resp
        ) as mock_post:
            res = EmailService.send_otp_email("user@gmail.com", "654321", "Khách Hàng")

        self.assertTrue(res["sent"])
        self.assertEqual(res["method"], "resend_api")
        self.assertIsNone(res["dev_otp"])
        self.assertEqual(mock_post.call_args.args[0], RESEND_API_URL)

    def test_production_failure_never_leaks_dev_otp(self):
        with patch.object(settings, "APP_ENV", "production"), patch.object(
            settings, "GMAIL_CLIENT_ID", ""
        ), patch.object(settings, "EMAIL_WEBHOOK_URL", ""), patch.object(
            settings, "BREVO_API_KEY", ""
        ), patch.object(settings, "RESEND_API_KEY", ""), patch.object(
            settings, "SMTP_HOST", "smtp.gmail.com"
        ), patch.object(settings, "SMTP_USER", "sender@gmail.com"), patch.object(
            settings, "SMTP_PASSWORD", "secret"
        ), patch("backend.app.services.email_service.smtplib.SMTP", side_effect=OSError("Port 587 blocked")):
            res = EmailService.send_otp_email("user@gmail.com", "999888", "Prod User")

        self.assertFalse(res["sent"])
        self.assertIsNone(res["dev_otp"])
        self.assertEqual(res["method"], "failed")
        self.assertIn("Port 587 blocked", str(res.get("error", "")))

    def test_dev_fallback_returns_dev_otp_when_unconfigured(self):
        with patch.object(settings, "APP_ENV", "development"), patch.object(
            settings, "GMAIL_CLIENT_ID", ""
        ), patch.object(settings, "EMAIL_WEBHOOK_URL", ""), patch.object(
            settings, "BREVO_API_KEY", ""
        ), patch.object(settings, "RESEND_API_KEY", ""), patch.object(
            settings, "SMTP_HOST", ""
        ), patch.object(settings, "SMTP_USER", ""), patch.object(
            settings, "SMTP_PASSWORD", ""
        ):
            res = EmailService.send_otp_email("dev@gmail.com", "112233", "Dev User")

        self.assertTrue(res["sent"])
        self.assertEqual(res["method"], "console_dev")
        self.assertEqual(res["dev_otp"], "112233")

    def test_otp_clear_otp_resets_cooldown(self):
        email_addr = "Retry.User@Example.com"
        first_code = OTPService.generate_otp(email_addr)
        self.assertEqual(len(first_code), 6)

        with self.assertRaises(HTTPException) as ctx:
            OTPService.generate_otp(email_addr)
        self.assertEqual(ctx.exception.status_code, 429)

        OTPService.clear_otp(email_addr)
        second_code = OTPService.generate_otp(email_addr)
        self.assertEqual(len(second_code), 6)

    def test_send_otp_route_returns_503_and_clears_otp_on_failure(self):
        req = SendOtpRequest(email="fail_prod@example.com", full_name="Prod Tester")
        mock_db = MagicMock()

        with patch(
            "backend.app.api.v1.auth.AuthService.check_email_exists_in_any_table",
            return_value=False,
        ), patch(
            "backend.app.api.v1.auth.EmailService.send_otp_email",
            return_value={"sent": False, "method": "failed", "dev_otp": None, "error": "Gmail API error"},
        ):
            with self.assertRaises(HTTPException) as ctx:
                send_otp(req, db=mock_db)

        self.assertEqual(ctx.exception.status_code, 503)
        self.assertNotIn("fail_prod@example.com", OTPService._otp_store)


if __name__ == "__main__":
    unittest.main()
