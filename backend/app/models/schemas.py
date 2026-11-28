import uuid
from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, EmailStr, Field

class UserRegisterRequest(BaseModel):
    email: EmailStr = Field(..., description="Email đăng nhập của người dùng")
    password: str = Field(..., min_length=6, max_length=100, description="Mật khẩu tối thiểu 6 ký tự")
    full_name: str = Field(..., min_length=2, max_length=100, description="Họ và tên")
    phone_number: Optional[str] = Field(None, max_length=20, description="Số điện thoại liên hệ")
    role: Literal["admin", "agent", "customer"] = Field(
        default="customer",
        description="Vai trò: customer (khách hàng), agent (nhân viên tư vấn), admin (quản trị viên)"
    )

class UserLoginRequest(BaseModel):
    email: str = Field(..., min_length=2, description="Email hoặc tên tài khoản đăng nhập")
    password: str

class SendOtpRequest(BaseModel):
    email: EmailStr = Field(..., description="Email nhận mã xác thực OTP")
    full_name: Optional[str] = Field(None, description="Họ và tên người nhận")

class SendOtpResponse(BaseModel):
    success: bool
    message: str
    cooldown_seconds: int = 60
    dev_otp: Optional[str] = Field(None, description="Mã OTP hỗ trợ test nhanh khi chạy chế độ dev")

class RegisterWithOtpRequest(BaseModel):
    email: EmailStr = Field(..., description="Email đăng ký")
    password: str = Field(..., min_length=6, max_length=100, description="Mật khẩu từ 6 ký tự")
    full_name: str = Field(..., min_length=2, max_length=100, description="Họ và tên")
    phone_number: Optional[str] = Field(None, max_length=20, description="Số điện thoại")
    otp_code: str = Field(..., min_length=6, max_length=6, description="Mã OTP 6 chữ số")

class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: Optional[str] = None
    phone_number: Optional[str] = None
    role: str
    is_active: bool
    is_verified: bool
    salary: float = 0
    created_at: datetime

    class Config:
        from_attributes = True

class AuthResponse(BaseModel):
    success: bool
    message: str
    user: Optional[UserResponse] = None
    access_token: Optional[str] = None
    token_type: str = "bearer"


class UpdateSalaryRequest(BaseModel):
    salary: float = Field(..., ge=0, description="Mức lương hàng tháng (VNĐ)")


class TransactionCreateRequest(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=100)
    customer_email: Optional[str] = Field(None, max_length=255)
    product_name: str = Field(..., min_length=2, max_length=255)
    product_sku: Optional[str] = Field(None, max_length=64)
    size: Optional[str] = Field(None, max_length=20)
    quantity: int = Field(default=1, ge=1)
    unit_price: float = Field(..., gt=0)
    payment_method: Literal["COD", "Chuyển khoản", "VNPay", "MoMo"] = "VNPay"
    status: Literal["pending", "paid", "shipping", "completed", "returned", "refunded", "cancelled"] = "completed"


class TransactionResponse(BaseModel):
    id: uuid.UUID
    order_code: str
    user_id: Optional[uuid.UUID] = None
    customer_name: str
    customer_email: Optional[str] = None
    product_name: str
    product_sku: Optional[str] = None
    size: Optional[str] = None
    quantity: int
    unit_price: float
    total_amount: float
    payment_method: str
    status: str
    handled_by_id: Optional[uuid.UUID] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationCreateRequest(BaseModel):
    customer_email: Optional[str] = Field(default=None, max_length=255)
    customer_name: Optional[str] = Field(default="Khách hàng", max_length=100)
    title: Optional[str] = Field(default="Cuộc trò chuyện mới", max_length=255)


class EscalateConversationRequest(BaseModel):
    customer_email: Optional[str] = Field(default=None, max_length=255)
    target: Literal["staff"] = Field(default="staff", description="Khách hàng chỉ được gửi yêu cầu lên Nhân viên Tư vấn (staff)")
    reason: Optional[str] = Field(default="", max_length=1000)
    message_id: Optional[uuid.UUID] = Field(default=None, description="ID tin nhắn AI bị đánh dấu chưa rõ")


class AgentReplyRequest(BaseModel):
    sender_role: Literal["agent", "manager"] = Field(default="agent")
    sender_name: Optional[str] = Field(default="Chuyên viên CSKH", max_length=100)
    content: str = Field(..., min_length=1, max_length=5000)


class MessageFeedbackRequest(BaseModel):
    feedback: Literal["helpful", "unhelpful"]


class ChatMessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender: str
    sender_name: Optional[str] = None
    content: str
    confidence: Optional[float] = None
    is_unclear_flagged: bool = False
    feedback: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    id: uuid.UUID
    customer_email: str
    customer_name: str
    title: str
    status: str
    escalation_target: Optional[str] = None
    escalation_reason: Optional[str] = None
    escalated_by_name: Optional[str] = None
    target_manager_email: Optional[str] = None
    target_manager_name: Optional[str] = None
    assigned_handler_name: Optional[str] = None
    last_confidence: float
    last_message: Optional[str] = None
    bot_reply_preview: Optional[str] = None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
