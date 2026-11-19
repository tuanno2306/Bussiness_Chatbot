from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from backend.app.models.db import Manager, Employee, User
from backend.app.models.schemas import UserRegisterRequest, RegisterWithOtpRequest
from backend.app.core.security import hash_password, verify_password
from backend.app.services.otp_service import OTPService

class AuthService:
    @staticmethod
    def check_email_exists_in_any_table(db: Session, email: str) -> bool:
        """Kiểm tra email đã tồn tại trong bất kỳ bảng nào (managers, employees, users)"""
        clean_email = email.strip().lower()
        if db.query(Manager).filter(Manager.email == clean_email).first():
            return True
        if db.query(Employee).filter(Employee.email == clean_email).first():
            return True
        if db.query(User).filter(User.email == clean_email).first():
            return True
        return False

    @staticmethod
    def register_customer_with_otp(db: Session, request: RegisterWithOtpRequest) -> User:
        """
        Xác minh OTP và đăng ký tài khoản Khách hàng vào bảng `users`:
        - Kiểm tra mã OTP người dùng nhập
        - Đảm bảo email chưa tồn tại trong bất kỳ bảng nào
        - Băm mật khẩu bcrypt
        - Lưu vào bảng users với is_verified = True
        """
        # 1. Xác thực mã OTP
        OTPService.verify_otp(request.email, request.otp_code)

        # 2. Kiểm tra email đã có người dùng khác đăng ký chưa
        if AuthService.check_email_exists_in_any_table(db, request.email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Email '{request.email}' đã được đăng ký trong hệ thống."
            )

        # 3. Mã hóa mật khẩu
        hashed_pwd = hash_password(request.password)

        # 4. Tạo tài khoản Khách hàng trong bảng users
        new_user = User(
            email=request.email.lower().strip(),
            hashed_password=hashed_pwd,
            full_name=request.full_name.strip(),
            phone_number=request.phone_number.strip() if request.phone_number else None,
            is_active=True,
            is_verified=True  # Đã xác thực qua OTP email thành công!
        )

        try:
            db.add(new_user)
            db.commit()
            db.refresh(new_user)
            return new_user
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Lỗi khi lưu tài khoản vào cơ sở dữ liệu: {str(e)}"
            )

    @staticmethod
    def register_user(db: Session, request: UserRegisterRequest) -> User:
        """Đăng ký tài khoản khách hàng chuẩn vào bảng `users` (Legacy endpoint)"""
        if AuthService.check_email_exists_in_any_table(db, request.email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Email '{request.email}' đã được đăng ký trong hệ thống."
            )

        hashed_pwd = hash_password(request.password)
        new_user = User(
            email=request.email.lower().strip(),
            hashed_password=hashed_pwd,
            full_name=request.full_name.strip() if request.full_name else None,
            phone_number=request.phone_number.strip() if request.phone_number else None,
            is_active=True,
            is_verified=False
        )

        try:
            db.add(new_user)
            db.commit()
            db.refresh(new_user)
            return new_user
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Lỗi khi tạo tài khoản: {str(e)}"
            )

    @staticmethod
    def authenticate_user(db: Session, email: str, password: str):
        """
        Xác thực đăng nhập đa bảng (Multi-Table Authentication):
        Hệ thống tự động tra cứu lần lượt qua 3 bảng:
        1. `managers` (Quản trị viên) -> role = 'admin'
        2. `employees` (Nhân viên tư vấn) -> role = 'agent'
        3. `users` (Khách hàng) -> role = 'customer'
        """
        clean_input = email.strip().lower()

        # 1. Tra cứu trong bảng managers (Quản trị viên)
        manager = db.query(Manager).filter(
            (Manager.email == clean_input) | (Manager.email.startswith(f"{clean_input}@"))
        ).first()
        if manager:
            if not verify_password(password, manager.hashed_password):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Tài khoản hoặc mật khẩu không chính xác."
                )
            if not manager.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tài khoản Quản lý này hiện đang bị tạm khóa."
                )
            return manager

        # 2. Tra cứu trong bảng employees (Nhân viên CSKH)
        employee = db.query(Employee).filter(
            (Employee.email == clean_input) | (Employee.email.startswith(f"{clean_input}@"))
        ).first()
        if employee:
            if not verify_password(password, employee.hashed_password):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Tài khoản hoặc mật khẩu không chính xác."
                )
            if not employee.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tài khoản Nhân viên này hiện đang bị tạm khóa."
                )
            return employee

        # 3. Tra cứu trong bảng users (Khách hàng)
        user = db.query(User).filter(
            (User.email == clean_input) | (User.email.startswith(f"{clean_input}@"))
        ).first()
        if user:
            if not verify_password(password, user.hashed_password):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Tài khoản hoặc mật khẩu không chính xác."
                )
            if not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tài khoản Khách hàng này hiện đang bị tạm khóa."
                )
            return user

        # Không tìm thấy tài khoản trong cả 3 bảng
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tài khoản hoặc mật khẩu không chính xác."
        )
