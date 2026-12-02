import secrets
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional
from fastapi import HTTPException, status
from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

class OTPService:
    # Lưu trữ OTP trong bộ nhớ RAM, phân định theo email đã được chuẩn hóa (lowercase)
    _otp_store: Dict[str, dict] = {}

    @classmethod
    def generate_otp(cls, email: str) -> str:
        """
        Tạo mã OTP 6 chữ số ngẫu nhiên với cơ chế chống spam (cooldown 60s).
        """
        normalized_email = email.strip().lower()
        now = datetime.utcnow()

        # Kiểm tra cooldown gửi lại (tối thiểu 60 giây)
        existing = cls._otp_store.get(normalized_email)
        if existing:
            last_sent = existing.get("last_sent_at", now)
            elapsed = (now - last_sent).total_seconds()
            if elapsed < 60:
                wait_time = int(60 - elapsed)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Vui lòng đợi thêm {wait_time} giây trước khi yêu cầu mã OTP mới."
                )

        # Sinh mã 6 chữ số ngẫu nhiên an toàn bằng thư viện secrets
        code_int = secrets.randbelow(900000) + 100000  # Luôn nằm trong khoảng 100000 -> 999999
        otp_code = str(code_int)
        
        expires_at = now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)

        cls._otp_store[normalized_email] = {
            "code": otp_code,
            "expires_at": expires_at,
            "created_at": now,
            "last_sent_at": now,
            "attempts": 0
        }

        logger.info(f"[OTP SERVICE] Created new OTP for {normalized_email}, expires at {expires_at}")
        return otp_code

    @classmethod
    def verify_otp(cls, email: str, code: str) -> bool:
        """
        Kiểm tra tính hợp lệ của mã OTP người dùng nhập:
        - Kiểm tra mã có tồn tại không
        - Kiểm tra thời hạn hiệu lực (TTL 5 phút)
        - Giới hạn số lần thử (tối đa 5 lần)
        - Xóa OTP sau khi xác minh thành công (One-Time Password)
        """
        normalized_email = email.strip().lower()
        now = datetime.utcnow()

        otp_record = cls._otp_store.get(normalized_email)
        if not otp_record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mã OTP không tồn tại hoặc đã hết hạn. Vui lòng bấm gửi lại mã mới."
            )

        # Kiểm tra hết hạn
        if now > otp_record["expires_at"]:
            del cls._otp_store[normalized_email]
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mã OTP đã hết hạn hiệu lực (5 phút). Vui lòng yêu cầu mã mới."
            )

        # Kiểm tra giới hạn số lần nhập sai
        if otp_record["attempts"] >= 5:
            del cls._otp_store[normalized_email]
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bạn đã nhập sai mã OTP quá 5 lần. Vì lý do bảo mật, vui lòng yêu cầu mã mới."
            )

        # So khớp mã
        if otp_record["code"] != code.strip():
            otp_record["attempts"] += 1
            remaining = 5 - otp_record["attempts"]
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Mã OTP không chính xác. Bạn còn {remaining} lần thử lại."
            )

        # Xác thực thành công: xóa OTP để không thể tái sử dụng
        del cls._otp_store[normalized_email]
        logger.info(f"[OTP SERVICE] Verified OTP successfully for {normalized_email}")
        return True

    @classmethod
    def clear_otp(cls, email: str) -> None:
        """Xóa OTP đã sinh (dùng khi gửi email thất bại để tránh kẹt cooldown 60s)."""
        normalized_email = email.strip().lower()
        if normalized_email in cls._otp_store:
            del cls._otp_store[normalized_email]
            logger.info(f"[OTP SERVICE] Cleared OTP for {normalized_email}")
