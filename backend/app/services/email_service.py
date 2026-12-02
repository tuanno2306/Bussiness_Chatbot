import base64
import logging
import smtplib
import threading
import time
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Any, Dict, Optional

import requests

from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

GMAIL_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
RESEND_API_URL = "https://api.resend.com/emails"


class EmailService:
    _gmail_token_lock = threading.Lock()
    _gmail_token_cache: Dict[str, Any] = {
        "cache_key": None,
        "access_token": None,
        "expires_at": 0.0,
    }

    @staticmethod
    def _is_production() -> bool:
        return (settings.APP_ENV or "").strip().lower() == "production"

    @classmethod
    def _clear_gmail_token_cache(cls) -> None:
        with cls._gmail_token_lock:
            cls._gmail_token_cache["cache_key"] = None
            cls._gmail_token_cache["access_token"] = None
            cls._gmail_token_cache["expires_at"] = 0.0

    @classmethod
    def _get_gmail_access_token(cls, force_refresh: bool = False) -> str:
        client_id = (settings.GMAIL_CLIENT_ID or "").strip()
        client_secret = (settings.GMAIL_CLIENT_SECRET or "").strip()
        refresh_token = (settings.GMAIL_REFRESH_TOKEN or "").strip()
        cache_key = (client_id, client_secret, refresh_token)

        now = time.monotonic()
        if not force_refresh:
            with cls._gmail_token_lock:
                if (
                    cls._gmail_token_cache["cache_key"] == cache_key
                    and cls._gmail_token_cache["access_token"]
                    and now < float(cls._gmail_token_cache["expires_at"])
                ):
                    return str(cls._gmail_token_cache["access_token"])

        resp = requests.post(
            GMAIL_TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=15,
        )

        try:
            data = resp.json()
        except ValueError:
            data = {}

        if resp.status_code != 200 or not isinstance(data, dict) or not data.get("access_token"):
            error_code = data.get("error") if isinstance(data, dict) else None
            if error_code == "invalid_grant":
                raise RuntimeError(
                    "Gmail OAuth2 lỗi invalid_grant (GMAIL_REFRESH_TOKEN đã hết hạn hoặc bị thu hồi; "
                    "hãy đảm bảo OAuth App đã chuyển sang In production và tạo lại refresh token)."
                )
            raise RuntimeError(f"Gmail OAuth2 token HTTP {resp.status_code}: {resp.text[:250]}")

        access_token = str(data["access_token"])
        expires_in = int(data.get("expires_in", 3600) or 3600)
        expires_at = time.monotonic() + max(30, expires_in - 60)

        with cls._gmail_token_lock:
            cls._gmail_token_cache["cache_key"] = cache_key
            cls._gmail_token_cache["access_token"] = access_token
            cls._gmail_token_cache["expires_at"] = expires_at

        return access_token

    @staticmethod
    def _build_otp_plain_text(display_name: str, otp_code: str) -> str:
        return (
            f"Xin chào {display_name},\n\n"
            f"Bạn vừa yêu cầu tạo tài khoản trên hệ thống Nova AI Assistant (NovaSport).\n"
            f"Mã xác thực OTP của bạn là: {otp_code}\n\n"
            f"Mã xác nhận này sẽ hết hạn sau {settings.OTP_EXPIRE_MINUTES} phút.\n"
            f"Vì lý do bảo mật, vui lòng không chia sẻ mã này cho bất kỳ ai.\n"
        )

    @staticmethod
    def _build_otp_html(display_name: str, otp_code: str) -> str:
        return f"""
        <!DOCTYPE html>
        <html lang="vi">
        <head>
            <meta charset="UTF-8">
            <style>
                body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f8fafc; margin: 0; padding: 24px; color: #1e293b; }}
                .container {{ max-width: 520px; margin: 0 auto; background: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; padding: 32px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); }}
                .logo {{ text-align: center; margin-bottom: 24px; }}
                .logo-text {{ font-size: 22px; font-weight: 800; color: #4f46e5; letter-spacing: -0.5px; }}
                .title {{ font-size: 18px; font-weight: 700; color: #0f172a; margin-bottom: 12px; }}
                .text {{ font-size: 14px; line-height: 1.6; color: #475569; margin-bottom: 20px; }}
                .otp-box {{ background: #f1f5f9; border: 2px dashed #6366f1; border-radius: 12px; padding: 18px; text-align: center; margin: 24px 0; }}
                .otp-code {{ font-size: 32px; font-weight: 800; font-family: monospace; letter-spacing: 8px; color: #4338ca; }}
                .note {{ font-size: 12px; color: #64748b; line-height: 1.5; margin-top: 20px; border-top: 1px solid #f1f5f9; padding-top: 16px; }}
                .highlight {{ color: #dc2626; font-weight: 600; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="logo">
                    <span class="logo-text">Nova AI Assistant &bull; NovaSport</span>
                </div>
                <div class="title">Xác thực đăng ký tài khoản mới</div>
                <p class="text">
                    Xin chào <strong>{display_name}</strong>,<br>
                    Bạn vừa yêu cầu tạo tài khoản trên hệ thống Nova AI Assistant. Dưới đây là mã xác thực OTP của bạn:
                </p>
                <div class="otp-box">
                    <div class="otp-code">{otp_code}</div>
                </div>
                <p class="text">
                    Mã xác nhận này sẽ <span class="highlight">hết hạn sau {settings.OTP_EXPIRE_MINUTES} phút</span>.
                    Vì lý do bảo mật, vui lòng không chia sẻ mã này cho bất kỳ ai.
                </p>
                <div class="note">
                    Nếu bạn không thực hiện yêu cầu này, vui lòng bỏ qua email này hoặc liên hệ bộ phận hỗ trợ.
                </div>
            </div>
        </body>
        </html>
        """

    @staticmethod
    def _build_mime_message(
        recipient_email: str,
        subject: str,
        plain_text: str,
        html_content: str,
        sender_email: str = "",
    ) -> MIMEMultipart:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = str(Header(subject, "utf-8"))
        msg["To"] = recipient_email
        if sender_email:
            sender_name = (settings.SMTP_FROM_NAME or "Nova AI Assistant - NovaSport").strip()
            msg["From"] = formataddr((str(Header(sender_name, "utf-8")), sender_email))
        msg.attach(MIMEText(plain_text, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))
        return msg

    @classmethod
    def _send_via_gmail_api(
        cls,
        recipient_email: str,
        subject: str,
        plain_text: str,
        html_content: str,
    ) -> None:
        sender_email = (
            settings.GMAIL_SENDER_EMAIL
            or settings.SMTP_FROM_EMAIL
            or settings.SMTP_USER
            or ""
        ).strip()
        msg = cls._build_mime_message(
            recipient_email=recipient_email,
            subject=subject,
            plain_text=plain_text,
            html_content=html_content,
            sender_email=sender_email,
        )
        raw_message = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

        access_token = cls._get_gmail_access_token(force_refresh=False)
        resp = requests.post(
            GMAIL_SEND_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={"raw": raw_message},
            timeout=15,
        )

        # Nếu access token trong cache vừa hết hạn / bị thu hồi -> làm mới 1 lần và gửi lại
        if resp.status_code == 401:
            cls._clear_gmail_token_cache()
            access_token = cls._get_gmail_access_token(force_refresh=True)
            resp = requests.post(
                GMAIL_SEND_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json={"raw": raw_message},
                timeout=15,
            )

        if resp.status_code not in (200, 201, 202):
            raise RuntimeError(f"Gmail API HTTP {resp.status_code}: {resp.text[:250]}")

        try:
            data = resp.json()
        except ValueError as exc:
            raise RuntimeError(f"Gmail API trả về phản hồi không phải JSON: {resp.text[:200]}") from exc

        if not isinstance(data, dict) or not data.get("id"):
            raise RuntimeError(f"Gmail API không trả về message id hợp lệ: {str(data)[:200]}")

    @staticmethod
    def _send_via_webhook(
        recipient_email: str,
        display_name: str,
        subject: str,
        html_content: str,
    ) -> None:
        webhook_url = (settings.EMAIL_WEBHOOK_URL or "").strip()
        webhook_secret = (settings.EMAIL_WEBHOOK_SECRET or "").strip()
        payload = {
            "secret": webhook_secret,
            "to": recipient_email,
            "name": display_name,
            "subject": subject,
            "html": html_content,
            "from_name": settings.SMTP_FROM_NAME or "Nova AI Assistant - NovaSport",
        }
        resp = requests.post(
            webhook_url,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            json=payload,
            timeout=20,
            allow_redirects=True,
        )
        if resp.status_code not in (200, 201, 202):
            raise RuntimeError(f"Email Webhook HTTP {resp.status_code}: {resp.text[:250]}")
        try:
            data = resp.json()
        except ValueError as exc:
            content_type = resp.headers.get("Content-Type", "unknown")
            raise RuntimeError(
                f"Email Webhook trả về dữ liệu không phải JSON (Content-Type={content_type}): {resp.text[:200]}"
            ) from exc

        if not isinstance(data, dict) or data.get("ok") is not True:
            err_detail = data.get("error", "missing ok=true") if isinstance(data, dict) else str(data)[:200]
            raise RuntimeError(f"Email Webhook error: {err_detail}")

    @staticmethod
    def _send_via_brevo(
        recipient_email: str,
        display_name: str,
        subject: str,
        html_content: str,
    ) -> None:
        api_key = (settings.BREVO_API_KEY or "").strip()
        sender_email = (settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "").strip()
        if not sender_email:
            raise ValueError("Thiếu SMTP_FROM_EMAIL (địa chỉ email gửi đã xác minh trên Brevo).")

        payload = {
            "sender": {
                "name": settings.SMTP_FROM_NAME or "Nova AI Assistant - NovaSport",
                "email": sender_email,
            },
            "to": [{"email": recipient_email, "name": display_name}],
            "subject": subject,
            "htmlContent": html_content,
        }
        resp = requests.post(
            BREVO_API_URL,
            headers={
                "api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
            timeout=15,
        )
        if resp.status_code not in (200, 201, 202):
            raise RuntimeError(f"Brevo API HTTP {resp.status_code}: {resp.text[:250]}")

    @staticmethod
    def _send_via_resend(
        recipient_email: str,
        subject: str,
        html_content: str,
    ) -> None:
        api_key = (settings.RESEND_API_KEY or "").strip()
        sender_email = (settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "onboarding@resend.dev").strip()
        sender_name = (settings.SMTP_FROM_NAME or "Nova AI Assistant - NovaSport").strip()

        payload = {
            "from": f"{sender_name} <{sender_email}>",
            "to": [recipient_email],
            "subject": subject,
            "html": html_content,
        }
        resp = requests.post(
            RESEND_API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15,
        )
        if resp.status_code not in (200, 201, 202):
            raise RuntimeError(f"Resend API HTTP {resp.status_code}: {resp.text[:250]}")

    @classmethod
    def _send_via_smtp(
        cls,
        recipient_email: str,
        subject: str,
        plain_text: str,
        html_content: str,
    ) -> None:
        sender_email = (settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "").strip()
        msg = cls._build_mime_message(
            recipient_email=recipient_email,
            subject=subject,
            plain_text=plain_text,
            html_content=html_content,
            sender_email=sender_email,
        )

        clean_password = settings.SMTP_PASSWORD.replace(" ", "")
        if int(settings.SMTP_PORT) == 465:
            server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=12)
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=12)
            if settings.SMTP_USE_TLS:
                server.starttls()
        try:
            server.login(settings.SMTP_USER, clean_password)
            server.send_message(msg)
        finally:
            try:
                server.quit()
            except Exception:
                pass

    @classmethod
    def send_otp_email(cls, recipient_email: str, otp_code: str, full_name: str = "") -> Dict[str, Optional[str] | bool]:
        """
        Gửi mã OTP xác nhận đăng ký tài khoản qua Email theo thứ tự ưu tiên:
        1. Gmail API OAuth2 (`GMAIL_CLIENT_ID` + `GMAIL_CLIENT_SECRET` + `GMAIL_REFRESH_TOKEN`) — HTTPS cổng 443.
        2. Email Webhook (`EMAIL_WEBHOOK_URL`) — HTTPS cổng 443.
        3. Brevo HTTP API (`BREVO_API_KEY`) — HTTPS cổng 443.
        4. Resend HTTP API (`RESEND_API_KEY`) — HTTPS cổng 443.
        5. SMTP (`SMTP_HOST` + `SMTP_USER` + `SMTP_PASSWORD`) — dùng cho local / VPS / Render trả phí.
        6. Dev Console Fallback — chỉ áp dụng khi không ở `APP_ENV=production`.
        """
        display_name = full_name.strip() if full_name else recipient_email.split("@")[0]
        subject = f"[{otp_code}] Mã xác nhận đăng ký tài khoản Nova AI Assistant - NovaSport"
        plain_text = cls._build_otp_plain_text(display_name=display_name, otp_code=otp_code)
        html_content = cls._build_otp_html(display_name=display_name, otp_code=otp_code)

        gmail_api_configured = bool(
            (settings.GMAIL_CLIENT_ID or "").strip()
            and (settings.GMAIL_CLIENT_SECRET or "").strip()
            and (settings.GMAIL_REFRESH_TOKEN or "").strip()
        )
        webhook_configured = bool((settings.EMAIL_WEBHOOK_URL or "").strip())
        brevo_configured = bool((settings.BREVO_API_KEY or "").strip())
        resend_configured = bool((settings.RESEND_API_KEY or "").strip())
        smtp_configured = bool(
            (settings.SMTP_HOST or "").strip()
            and (settings.SMTP_USER or "").strip()
            and (settings.SMTP_PASSWORD or "").strip()
        )
        any_configured = (
            gmail_api_configured
            or webhook_configured
            or brevo_configured
            or resend_configured
            or smtp_configured
        )
        last_error: Optional[str] = None

        if gmail_api_configured:
            try:
                cls._send_via_gmail_api(recipient_email, subject, plain_text, html_content)
                logger.info(f"[EMAIL] Đã gửi mã OTP thành công qua Gmail API tới: {recipient_email}")
                return {"sent": True, "method": "gmail_api", "dev_otp": None}
            except Exception as exc:
                last_error = str(exc)
                logger.error(f"[EMAIL ERROR] Lỗi gửi email qua Gmail API: {last_error}")

        if webhook_configured:
            try:
                cls._send_via_webhook(recipient_email, display_name, subject, html_content)
                logger.info(f"[EMAIL] Đã gửi mã OTP thành công qua Email Webhook tới: {recipient_email}")
                return {"sent": True, "method": "email_webhook", "dev_otp": None}
            except Exception as exc:
                last_error = str(exc)
                logger.error(f"[EMAIL ERROR] Lỗi gửi email qua Email Webhook: {last_error}")

        if brevo_configured:
            try:
                cls._send_via_brevo(recipient_email, display_name, subject, html_content)
                logger.info(f"[EMAIL] Đã gửi mã OTP thành công qua Brevo API tới: {recipient_email}")
                return {"sent": True, "method": "brevo_api", "dev_otp": None}
            except Exception as exc:
                last_error = str(exc)
                logger.error(f"[EMAIL ERROR] Lỗi gửi email qua Brevo API: {last_error}")

        if resend_configured:
            try:
                cls._send_via_resend(recipient_email, subject, html_content)
                logger.info(f"[EMAIL] Đã gửi mã OTP thành công qua Resend API tới: {recipient_email}")
                return {"sent": True, "method": "resend_api", "dev_otp": None}
            except Exception as exc:
                last_error = str(exc)
                logger.error(f"[EMAIL ERROR] Lỗi gửi email qua Resend API: {last_error}")

        if smtp_configured:
            try:
                cls._send_via_smtp(recipient_email, subject, plain_text, html_content)
                logger.info(f"[EMAIL] Đã gửi mã OTP thành công qua SMTP tới: {recipient_email}")
                return {"sent": True, "method": "smtp", "dev_otp": None}
            except Exception as exc:
                last_error = str(exc)
                logger.error(f"[EMAIL ERROR] Không thể gửi email qua SMTP: {last_error}")

        # Nếu ở production mà gửi thất bại hoặc chưa cấu hình -> tuyệt đối KHÔNG trả dev_otp và báo lỗi rõ
        if cls._is_production():
            err_msg = last_error or (
                "Chưa cấu hình dịch vụ gửi email "
                "(GMAIL_CLIENT_ID/GMAIL_CLIENT_SECRET/GMAIL_REFRESH_TOKEN, EMAIL_WEBHOOK_URL, BREVO_API_KEY, RESEND_API_KEY hoặc SMTP)."
            )
            return {"sent": False, "method": "failed", "dev_otp": None, "error": err_msg}

        # Chế độ Development fallback (local test mượt mà)
        if any_configured:
            print(f"\n[DEV FALLBACK] Email Error: {last_error}. OTP for {recipient_email}: {otp_code}\n")
            return {"sent": False, "method": "fallback_console", "dev_otp": otp_code, "error": last_error}

        banner = f"""
========================================================================
🔔 [NOVA AI ASSISTANT OTP VERIFICATION - CHẾ ĐỘ PHÁT TRIỂN / DEV]
------------------------------------------------------------------------
Người nhận: {display_name} <{recipient_email}>
MÃ XÁC THỰC OTP: >>>  {otp_code}  <<<
Thời hạn hiệu lực: {settings.OTP_EXPIRE_MINUTES} phút
(Lưu ý: Trên Render Free, cấu hình Gmail API OAuth2: GMAIL_CLIENT_ID / GMAIL_CLIENT_SECRET / GMAIL_REFRESH_TOKEN)
========================================================================
        """
        print(banner)
        logger.info(f"[DEV OTP] Generated OTP for {recipient_email}: {otp_code}")
        return {"sent": True, "method": "console_dev", "dev_otp": otp_code}
