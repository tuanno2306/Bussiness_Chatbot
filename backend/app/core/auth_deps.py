import uuid
from typing import Callable, Optional, Union

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.security import decode_access_token
from backend.app.models.db import Employee, Manager, User

PrincipalType = Union[Manager, Employee, User]

_ROLE_MODEL_MAP = {
    "admin": Manager,
    "agent": Employee,
    "customer": User,
}

_bearer_scheme = HTTPBearer(auto_error=False)


def _resolve_principal(token: str, db: Session) -> PrincipalType:
    """Giải mã JWT và đối chiếu tài khoản đang hoạt động trong PostgreSQL."""
    payload = decode_access_token(token)
    role = payload["role"]
    email = str(payload["email"]).strip().lower()

    try:
        user_uuid = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token chứa định danh tài khoản không hợp lệ.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    model_cls = _ROLE_MODEL_MAP.get(role)
    if model_cls is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vai trò trong token không hợp lệ.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    account = db.query(model_cls).filter(model_cls.id == user_uuid).first()
    if account is None or (account.email or "").strip().lower() != email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tài khoản không tồn tại hoặc token không còn hợp lệ.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not account.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản hiện đang bị tạm khóa.",
        )

    return account


def get_current_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> PrincipalType:
    """Bắt buộc xác thực Bearer JWT và trả về tài khoản hiện tại."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu đăng nhập để thực hiện thao tác này.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _resolve_principal(credentials.credentials, db)


def get_optional_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[PrincipalType]:
    """Xác thực Bearer JWT nếu client có gửi lên; trả None nếu là khách vãng lai."""
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header xác thực Bearer không hợp lệ.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _resolve_principal(credentials.credentials, db)


def require_roles(*allowed_roles: str) -> Callable:
    """Dependency kiểm tra vai trò người dùng thuộc danh sách được phép."""
    allowed = set(allowed_roles)

    def _role_checker(principal: PrincipalType = Depends(get_current_principal)) -> PrincipalType:
        if principal.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn không có quyền truy cập tài nguyên này.",
            )
        return principal

    return _role_checker
