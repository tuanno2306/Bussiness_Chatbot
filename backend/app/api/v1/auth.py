from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.models.db import User
from backend.app.models.schemas import (
    UserRegisterRequest, 
    UserLoginRequest, 
    UserResponse, 
    AuthResponse,
    SendOtpRequest,
    SendOtpResponse,
    RegisterWithOtpRequest
)
from backend.app.services.auth_service import AuthService
from backend.app.services.otp_service import OTPService
from backend.app.services.email_service import EmailService

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post(
    "/send-otp",
    response_model=SendOtpResponse,
    status_code=status.HTTP_200_OK,
    summary="Gửi mã OTP xác thực qua Email trước khi đăng ký"
)
def send_otp(request: SendOtpRequest, db: Session = Depends(get_db)):
    """
    Quy trình gửi OTP:
    1. Kiểm tra email đã có tài khoản trong hệ thống chưa (tránh trùng email).
    2. Sinh mã OTP 6 chữ số ngẫu nhiên an toàn (TTL 5 phút, cooldown 60 giây).
    3. Gửi email xác thực tới hòm thư người dùng qua SMTP (hoặc hiển thị console/dev_otp nếu ở môi trường dev).
    """
    # 1. Kiểm tra email đã tồn tại trong bất kỳ bảng nào chưa
    if AuthService.check_email_exists_in_any_table(db, request.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Email '{request.email}' đã được đăng ký trong hệ thống. Vui lòng đăng nhập hoặc sử dụng email khác."
        )

    # 2. Sinh mã OTP
    otp_code = OTPService.generate_otp(request.email)

    # 3. Gửi mã OTP qua email
    send_result = EmailService.send_otp_email(
        recipient_email=request.email, 
        otp_code=otp_code, 
        full_name=request.full_name or ""
    )

    return SendOtpResponse(
        success=True,
        message=f"Mã OTP đã được gửi đến email {request.email}. Vui lòng kiểm tra hộp thư đến (hoặc thư mục Spam)!",
        cooldown_seconds=60,
        dev_otp=send_result.get("dev_otp")
    )

@router.post(
    "/verify-and-register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Xác nhận OTP và hoàn tất đăng ký tài khoản Khách hàng"
)
def verify_and_register(request: RegisterWithOtpRequest, db: Session = Depends(get_db)):
    """
    Endpoint xác nhận OTP & hoàn tất đăng ký:
    - Kiểm tra mã OTP người dùng nhập khớp với mã đã gửi
    - Tạo tài khoản khách hàng mới với `is_verified = True`
    - Tự động xóa OTP sau khi xác minh xong
    """
    user = AuthService.register_customer_with_otp(db, request)
    return AuthResponse(
        success=True,
        message="Xác thực email và tạo tài khoản Khách hàng thành công!",
        user=UserResponse.model_validate(user)
    )

@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản Khách hàng công khai (Legacy)"
)
def register(request: UserRegisterRequest, db: Session = Depends(get_db)):
    """
    Endpoint tạo tài khoản khách hàng công khai:
    - Bắt buộc gán role='customer' (ngăn chặn leo thang quyền hạn)
    - Kiểm tra định dạng email và tính duy nhất
    - Mã hóa mật khẩu với bcrypt
    """
    # Ép buộc quyền Khách hàng cho đăng ký công khai
    request.role = "customer"
    user = AuthService.register_user(db, request)
    return AuthResponse(
        success=True,
        message="Đăng ký tài khoản Khách hàng thành công!",
        user=UserResponse.model_validate(user)
    )

@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Đăng nhập tài khoản"
)
def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    """
    Endpoint xác thực đăng nhập:
    - So khớp email và mật khẩu
    - Kiểm tra trạng thái is_active
    """
    user = AuthService.authenticate_user(db, request.email, request.password)
    return AuthResponse(
        success=True,
        message="Đăng nhập thành công!",
        user=UserResponse.model_validate(user)
    )
