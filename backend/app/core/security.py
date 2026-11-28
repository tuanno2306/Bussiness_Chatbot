import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt
from fastapi import HTTPException, status

from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

_VALID_ROLES = {"admin", "agent", "customer"}
_FALLBACK_DEV_SECRET: Optional[str] = None


def _get_jwt_secret() -> str:
    """Lấy secret ký JWT từ cấu hình môi trường; không hardcode secret production."""
    global _FALLBACK_DEV_SECRET
    configured = (settings.JWT_SECRET_KEY or "").strip()
    if configured:
        return configured

    if (settings.APP_ENV or "").strip().lower() == "production":
        raise RuntimeError("JWT_SECRET_KEY chưa được cấu hình trong môi trường production.")

    if _FALLBACK_DEV_SECRET is None:
        _FALLBACK_DEV_SECRET = secrets.token_urlsafe(32)
        logger.warning(
            "JWT_SECRET_KEY đang trống trong .env; đang dùng secret tạm thời cho tiến trình development."
        )
    return _FALLBACK_DEV_SECRET


def hash_password(password: str) -> str:
    """Mã hóa mật khẩu bằng thuật toán bcrypt an toàn"""
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Xác thực mật khẩu người dùng nhập vào"""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except Exception:
        return False


def create_access_token(
    subject: str,
    role: str,
    email: str,
    full_name: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Tạo JWT access token chứa thông tin định danh và vai trò người dùng."""
    if role not in _VALID_ROLES:
        raise ValueError(f"Vai trò không hợp lệ để cấp token: {role}")

    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.JWT_EXPIRE_MINUTES))
    payload: Dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "email": email.strip().lower(),
        "full_name": (full_name or "").strip(),
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Giải mã và xác thực chữ ký/hạn dùng của JWT access token."""
    credentials_headers = {"WWW-Authenticate": "Bearer"}
    try:
        payload = jwt.decode(
            token,
            _get_jwt_secret(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "role", "email", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.",
            headers=credentials_headers,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token xác thực không hợp lệ.",
            headers=credentials_headers,
        ) from exc

    if payload.get("role") not in _VALID_ROLES or not payload.get("sub") or not payload.get("email"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token xác thực thiếu thông tin hợp lệ.",
            headers=credentials_headers,
        )
    return payload
