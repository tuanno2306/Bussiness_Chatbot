import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

class EmailService:
    @staticmethod
    def send_otp_email(recipient_email: str, otp_code: str, full_name: str = "") -> dict:
        """
        Gửi mã OTP xác nhận đăng ký tài khoản qua Email:
        - Nếu có cấu hình SMTP trong .env (hoặc biến môi trường), gửi qua máy chủ SMTP thực tế.
        - Nếu chưa cấu hình SMTP, in mã OTP ra Terminal/Console và trả về mã dev_otp để lập trình viên test mượt mà.
        """
        display_name = full_name.strip() if full_name else recipient_email.split("@")[0]
        smtp_configured = bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)
        
        # 1. Nếu có cấu hình SMTP thực tế
        if smtp_configured:
            try:
                msg = MIMEMultipart("alternative")
                msg["Subject"] = f"[{otp_code}] Mã xác nhận đăng ký tài khoản Nova AI Assistant - NovaSport"
                msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL or settings.SMTP_USER}>"
                msg["To"] = recipient_email

                # HTML Email Template phong cách Modern Minimalist
                html_content = f"""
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
                            <span class="logo-text">🤖 Nova AI Assistant • NovaSport</span>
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

                msg.attach(MIMEText(html_content, "html", "utf-8"))

                server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=12)
                if settings.SMTP_USE_TLS:
                    server.starttls()
                # Tự động loại bỏ dấu cách nếu có trong Mật khẩu ứng dụng Gmail (16 ký tự)
                clean_password = settings.SMTP_PASSWORD.replace(" ", "")
                server.login(settings.SMTP_USER, clean_password)
                server.send_message(msg)
                server.quit()

                logger.info(f"[EMAIL] Đã gửi mã OTP thành công tới: {recipient_email}")
                return {"sent": True, "method": "smtp", "dev_otp": None}
            except Exception as e:
                logger.error(f"[EMAIL ERROR] Không thể gửi email qua SMTP: {str(e)}")
                # Khi lỗi gửi SMTP, fallback in ra console để dev vẫn tiếp tục test được
                print(f"\n[DEV FALLBACK] SMTP Error: {e}. OTP for {recipient_email}: {otp_code}\n")
                return {"sent": False, "method": "fallback_console", "dev_otp": otp_code}

        # 2. Chế độ Dev (chưa cấu hình SMTP credentials)
        banner = f"""
========================================================================
🔔 [NOVA AI ASSISTANT OTP VERIFICATION - CHẾ ĐỘ PHÁT TRIỂN / DEV]
------------------------------------------------------------------------
Người nhận: {display_name} <{recipient_email}>
MÃ XÁC THỰC OTP: >>>  {otp_code}  <<<
Thời hạn hiệu lực: {settings.OTP_EXPIRE_MINUTES} phút
(Lưu ý: Để gửi email thật tới Gmail/Outlook, cấu hình biến SMTP trong .env)
========================================================================
        """
        print(banner)
        logger.info(f"[DEV OTP] Generated OTP for {recipient_email}: {otp_code}")
        return {"sent": True, "method": "console_dev", "dev_otp": otp_code}
