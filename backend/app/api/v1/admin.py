import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from backend.app.core.auth_deps import require_roles
from backend.app.core.database import get_db
from backend.app.models.db import Employee, User, Manager
from backend.app.models.schemas import UserResponse, AuthResponse, UpdateSalaryRequest
from backend.app.services.auth_service import AuthService
from backend.app.core.security import hash_password

router = APIRouter(
    prefix="/admin",
    tags=["Admin & Staff Management"],
    dependencies=[Depends(require_roles("admin"))],
)

class CreateStaffRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100, description="Họ và tên nhân viên")
    email: EmailStr = Field(..., description="Email công vụ của nhân viên tư vấn")
    password: str = Field(..., min_length=6, description="Mật khẩu khởi tạo ban đầu")
    phone_number: Optional[str] = Field(None, max_length=20, description="Số điện thoại nội bộ")
    assigned_team: Optional[str] = Field(default="CSKH Trực Tuyến NovaSport", description="Bộ phận trực")
    salary: float = Field(default=12000000, ge=0, description="Mức lương cơ bản (VNĐ)")

@router.get(
    "/staff",
    response_model=List[UserResponse],
    summary="Lấy danh sách tất cả Nhân viên Tư vấn từ bảng employees"
)
def get_staff_list(db: Session = Depends(get_db)):
    """Lấy danh sách nhân viên tư vấn trong bảng employees do Sếp quản lý"""
    staff_members = db.query(Employee).order_by(Employee.created_at.desc()).all()
    return [UserResponse.model_validate(u) for u in staff_members]

@router.post(
    "/staff",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Sếp cấp tài khoản mới cho Nhân viên Tư vấn vào bảng employees"
)
def create_staff_member(request: CreateStaffRequest, db: Session = Depends(get_db)):
    """
    Sếp tạo tài khoản nhân viên tư vấn:
    - Lưu trực tiếp vào bảng `employees`
    - Tự động kích hoạt tài khoản is_active = True
    """
    # 1. Kiểm tra email đã tồn tại hay chưa trong bất kỳ bảng nào
    if AuthService.check_email_exists_in_any_table(db, request.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Email '{request.email}' đã tồn tại trong hệ thống."
        )

    # 2. Tạo đối tượng Employee mới
    new_staff = Employee(
        email=request.email.lower().strip(),
        hashed_password=hash_password(request.password),
        full_name=request.full_name.strip(),
        phone_number=request.phone_number.strip() if request.phone_number else None,
        assigned_team=request.assigned_team or "CSKH Trực Tuyến NovaSport",
        salary=request.salary,
        is_active=True,
        is_online=False
    )

    try:
        db.add(new_staff)
        db.commit()
        db.refresh(new_staff)
        return AuthResponse(
            success=True,
            message="Cấp tài khoản Nhân viên Tư vấn thành công vào bảng employees!",
            user=UserResponse.model_validate(new_staff)
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi khi cấp tài khoản: {str(e)}"
        )

@router.patch(
    "/staff/{user_id}/toggle-status",
    response_model=AuthResponse,
    summary="Khóa hoặc mở khóa tài khoản Nhân viên Tư vấn trong bảng employees"
)
def toggle_staff_status(user_id: uuid.UUID, db: Session = Depends(get_db)):
    """Khóa / mở khóa nhân viên trong bảng employees"""
    staff = db.query(Employee).filter(Employee.id == user_id).first()
    if not staff:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy nhân viên tư vấn này trong danh sách employees."
        )

    staff.is_active = not staff.is_active
    db.commit()
    db.refresh(staff)

    status_str = "kích hoạt" if staff.is_active else "tạm khóa"
    return AuthResponse(
        success=True,
        message=f"Đã {status_str} tài khoản của nhân viên {staff.full_name}!",
        user=UserResponse.model_validate(staff)
    )


@router.patch(
    "/staff/{user_id}/salary",
    response_model=AuthResponse,
    summary="Sếp cập nhật mức lương cho Nhân viên Tư vấn"
)
def update_staff_salary(user_id: uuid.UUID, request: UpdateSalaryRequest, db: Session = Depends(get_db)):
    staff = db.query(Employee).filter(Employee.id == user_id).first()
    if not staff:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy nhân viên.")
    staff.salary = request.salary
    db.commit()
    db.refresh(staff)
    return AuthResponse(
        success=True,
        message=f"Đã cập nhật lương cho {staff.full_name} thành {int(request.salary):,} VNĐ.",
        user=UserResponse.model_validate(staff)
    )


@router.get(
    "/managers",
    response_model=List[UserResponse],
    summary="Lấy danh sách Quản lý (Sếp) kèm mức lương"
)
def get_managers_list(db: Session = Depends(get_db)):
    managers = db.query(Manager).order_by(Manager.created_at.desc()).all()
    return [UserResponse.model_validate(m) for m in managers]


@router.patch(
    "/managers/{user_id}/salary",
    response_model=AuthResponse,
    summary="Cập nhật mức lương cho Quản lý"
)
def update_manager_salary(user_id: uuid.UUID, request: UpdateSalaryRequest, db: Session = Depends(get_db)):
    manager = db.query(Manager).filter(Manager.id == user_id).first()
    if not manager:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy quản lý.")
    manager.salary = request.salary
    db.commit()
    db.refresh(manager)
    return AuthResponse(
        success=True,
        message=f"Đã cập nhật lương quản lý {manager.full_name} thành {int(request.salary):,} VNĐ.",
        user=UserResponse.model_validate(manager)
    )

@router.get(
    "/customers",
    response_model=List[UserResponse],
    summary="Lấy danh sách Khách hàng từ bảng users"
)
def get_customers_list(db: Session = Depends(get_db)):
    """Lấy danh sách tất cả khách hàng trong bảng users"""
    customers = db.query(User).order_by(User.created_at.desc()).all()
    return [UserResponse.model_validate(c) for c in customers]
