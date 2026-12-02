from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.auth_deps import PrincipalType, get_current_principal
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.rate_limiter import rate_limit
from backend.app.core.security import create_access_token
from backend.app.models.schemas import (
    AuthResponse,
    RegisterWithOtpRequest,
    SendOtpRequest,
    SendOtpResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from backend.app.services.auth_service import AuthService
from backend.app.services.email_service import EmailService
from backend.app.services.otp_service import OTPService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _build_auth_response(account: PrincipalType, message: str) -> AuthResponse:
    """Đóng gói thông tin người dùng kèm JWT access token."""
    user_resp = UserResponse.model_validate(account)
    token = create_access_token(
        subject=str(account.id),
        role=user_resp.role,
        email=user_resp.email,
        full_name=user_resp.full_name or user_resp.email,
    )
    return AuthResponse(
        success=True,
        message=message,
        user=user_resp,
        access_token=token,
        token_type="bearer",
    )


@router.post(
    "/send-otp",
    response_model=SendOtpResponse,
    status_code=status.HTTP_200_OK,
    summary="Gửi mã OTP xác thực qua Email trước khi đăng ký",
    dependencies=[
        Depends(
            rate_limit(
                scope="auth_send_otp",
                max_requests=lambda: settings.OTP_RATE_LIMIT_PER_MINUTE,
                window_seconds=60,
                detail_message="Bạn đã yêu cầu gửi OTP quá số lần cho phép.",
            )
        )
    ],
)
def send_otp(request: SendOtpRequest, db: Session = Depends(get_db)):
    """
    Quy trình gửi OTP:
    1. Kiểm tra email đã có tài khoản trong hệ thống chưa (tránh trùng email).
    2. Sinh mã OTP 6 chữ số ngẫu nhiên an toàn (TTL 5 phút, cooldown 60 giây).
    3. Gửi email xác thực tới hòm thư người dùng qua SMTP (hoặc hiển thị console/dev_otp nếu ở môi trường dev).
    """
    if AuthService.check_email_exists_in_any_table(db, request.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Email '{request.email}' đã được đăng ký trong hệ thống. Vui lòng đăng nhập hoặc sử dụng email khác.",
        )

    otp_code = OTPService.generate_otp(request.email)
    send_result = EmailService.send_otp_email(
        recipient_email=request.email,
        otp_code=otp_code,
        full_name=request.full_name or "",
    )

    if not send_result.get("sent") and not send_result.get("dev_otp"):
        OTPService.clear_otp(request.email)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Hệ thống hiện không thể gửi email xác thực OTP. "
                "Vui lòng thử lại sau hoặc kiểm tra cấu hình dịch vụ Email "
                "(Gmail API OAuth2 / EMAIL_WEBHOOK_URL / BREVO_API_KEY / RESEND_API_KEY)."
            ),
        )

    dev_otp = send_result.get("dev_otp")
    msg = (
        f"Mã OTP đã được gửi đến email {request.email}. Vui lòng kiểm tra hộp thư đến (hoặc thư mục Spam)!"
        if not dev_otp
        else f"[Chế độ Dev] Không gửi qua email thật. Mã OTP thử nghiệm cho {request.email} là: {dev_otp}"
    )

    return SendOtpResponse(
        success=True,
        message=msg,
        cooldown_seconds=60,
        dev_otp=dev_otp if isinstance(dev_otp, str) else None,
    )


@router.post(
    "/verify-and-register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Xác nhận OTP và hoàn tất đăng ký tài khoản Khách hàng",
)
def verify_and_register(request: RegisterWithOtpRequest, db: Session = Depends(get_db)):
    """
    Endpoint xác nhận OTP & hoàn tất đăng ký:
    - Kiểm tra mã OTP người dùng nhập khớp với mã đã gửi
    - Tạo tài khoản khách hàng mới với `is_verified = True`
    - Tự động xóa OTP sau khi xác minh xong
    """
    user = AuthService.register_customer_with_otp(db, request)
    return _build_auth_response(user, "Xác thực email và tạo tài khoản Khách hàng thành công!")


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản Khách hàng công khai (Legacy)",
)
def register(request: UserRegisterRequest, db: Session = Depends(get_db)):
    """
    Endpoint tạo tài khoản khách hàng công khai:
    - Bắt buộc gán role='customer' (ngăn chặn leo thang quyền hạn)
    - Kiểm tra định dạng email và tính duy nhất
    - Mã hóa mật khẩu với bcrypt
    """
    request.role = "customer"
    user = AuthService.register_user(db, request)
    return _build_auth_response(user, "Đăng ký tài khoản Khách hàng thành công!")


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Đăng nhập tài khoản",
)
def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    """
    Endpoint xác thực đăng nhập:
    - So khớp email và mật khẩu
    - Kiểm tra trạng thái is_active
    - Trả về JWT access_token kèm thông tin người dùng
    """
    user = AuthService.authenticate_user(db, request.email, request.password)
    return _build_auth_response(user, "Đăng nhập thành công!")


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Lấy thông tin tài khoản hiện tại từ JWT",
)
def get_me(principal: PrincipalType = Depends(get_current_principal)):
    """Xác thực Bearer token và trả về thông tin tài khoản hiện tại."""
    return UserResponse.model_validate(principal)
