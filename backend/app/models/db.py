import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, DateTime, Text, Numeric, Integer, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from backend.app.core.database import Base

class Manager(Base):
    """Bảng managers: Dành cho Ban Quản Trị / Sếp / System Administrator"""
    __tablename__ = "managers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=True)
    phone_number = Column(String(20), nullable=True)
    department = Column(String(100), nullable=True, default="Ban Quản Trị Hệ Thống")
    salary = Column(Numeric(14, 0), nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    avatar_url = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    @property
    def role(self) -> str:
        return "admin"

    @property
    def is_verified(self) -> bool:
        return True


class Employee(Base):
    """Bảng employees: Dành cho Nhân viên Tư vấn CSKH trực ca"""
    __tablename__ = "employees"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=True)
    phone_number = Column(String(20), nullable=True)
    assigned_team = Column(String(100), nullable=True, default="CSKH Trực Tuyến NovaSport")
    salary = Column(Numeric(14, 0), nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    is_online = Column(Boolean, nullable=False, default=False)
    avatar_url = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    @property
    def role(self) -> str:
        return "agent"

    @property
    def is_verified(self) -> bool:
        return True


class User(Base):
    """Bảng users: Dành cho Khách hàng sử dụng dịch vụ và chatbot"""
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=True)
    phone_number = Column(String(20), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    is_verified = Column(Boolean, nullable=False, default=False)
    avatar_url = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    @property
    def role(self) -> str:
        return "customer"


class Transaction(Base):
    """Bảng transactions: Lưu giao dịch mua bán với khách hàng (bao gồm dữ liệu demo)"""
    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_code = Column(String(30), unique=True, nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    customer_name = Column(String(100), nullable=False)
    customer_email = Column(String(255), nullable=True)
    product_name = Column(String(255), nullable=False)
    product_sku = Column(String(64), nullable=True)
    size = Column(String(20), nullable=True)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Numeric(14, 0), nullable=False)
    total_amount = Column(Numeric(14, 0), nullable=False)
    payment_method = Column(String(50), nullable=False, default="COD")
    status = Column(String(30), nullable=False, default="completed")
    handled_by_id = Column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
