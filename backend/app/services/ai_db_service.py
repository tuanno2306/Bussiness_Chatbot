import logging
import re
from typing import List, Optional
from sqlalchemy import or_

from backend.app.core.database import SessionLocal
# PHÂN QUYỀN TỐI THIỂU (LEAST PRIVILEGE):
# AI CHỈ ĐƯỢC PHÉP IMPORT VÀ TRUY VẤN 2 BẢNG `users` VÀ `transactions`.
# Tuyệt đối KHÔNG import `Manager` hay `Employee` tại đây.
from backend.app.models.db import Transaction, User

logger = logging.getLogger("uvicorn.error")

_ORDER_CODE_PATTERN = re.compile(r"#?(DH-\d{4,8})", re.IGNORECASE)
_ORDER_INTENT_KEYWORDS = (
    "đơn hàng",
    "đơn của tôi",
    "đơn của anh",
    "đơn của chị",
    "đơn của em",
    "trạng thái đơn",
    "lịch sử mua",
    "mua hàng",
    "đã đặt",
    "giao hàng chưa",
    "mã đơn",
)


class AIDataAccessService:
    """
    Dịch vụ truy cập dữ liệu giới hạn quyền (Read-Only) dành riêng cho Chatbot AI.
    Chỉ được phép đọc bảng `users` (thông tin cơ bản, không bao gồm mật khẩu) và `transactions`.
    """

    @staticmethod
    def _format_vnd(amount: float) -> str:
        return f"{int(amount):,} VNĐ".replace(",", ".")

    def lookup_context_for_query(self, query: str, customer_email: Optional[str] = None) -> str:
        """Tra cứu đơn hàng/thông tin khách hàng an toàn theo mã đơn hoặc email đăng nhập."""
        if not query:
            return ""

        order_codes = _ORDER_CODE_PATTERN.findall(query)
        lowered = query.lower()
        has_order_intent = bool(order_codes) or any(kw in lowered for kw in _ORDER_INTENT_KEYWORDS)

        if not has_order_intent:
            return ""

        db = SessionLocal()
        try:
            lines: List[str] = []

            if not customer_email or not customer_email.strip():
                return "- Khách hàng chưa đăng nhập/xác thực email tài khoản nên không thể tra cứu thông tin đơn hàng cá nhân."

            clean_email = customer_email.strip().lower()
            user = db.query(User).filter(User.email == clean_email).first()
            ownership_filter = (
                or_(Transaction.customer_email == clean_email, Transaction.user_id == user.id)
                if user
                else (Transaction.customer_email == clean_email)
            )

            if order_codes:
                code = order_codes[0].upper()
                tx = (
                    db.query(Transaction)
                    .filter(Transaction.order_code == code, ownership_filter)
                    .first()
                )
                if tx:
                    lines.append(
                        f"- Mã đơn #{tx.order_code} (thuộc tài khoản của Quý khách): Sản phẩm '{tx.product_name}' "
                        f"(SKU: {tx.product_sku or 'N/A'}, Size: {tx.size or 'N/A'}, SL: {tx.quantity}), "
                        f"Tổng tiền: {self._format_vnd(float(tx.total_amount))}, "
                        f"Thanh toán: {tx.payment_method}, Trạng thái: {tx.status}, "
                        f"Ngày đặt: {tx.created_at.strftime('%d/%m/%Y %H:%M')}."
                    )
                else:
                    lines.append(
                        f"- Không tìm thấy đơn hàng #{code} thuộc tài khoản của Quý khách "
                        f"(hệ thống chỉ cho phép tra cứu đơn hàng thuộc chính tài khoản đang đăng nhập)."
                    )

            else:
                txs = (
                    db.query(Transaction)
                    .filter(ownership_filter)
                    .order_by(Transaction.created_at.desc())
                    .limit(5)
                    .all()
                )
                if user:
                    lines.append(
                        f"- Khách hàng: {user.full_name or 'Quý khách'} "
                        f"(Trạng thái xác thực: {'Đã xác thực' if user.is_verified else 'Chưa xác thực'})."
                    )
                if txs:
                    lines.append("- Các đơn hàng gần đây của Quý khách:")
                    for tx in txs:
                        lines.append(
                            f"  + #{tx.order_code}: {tx.product_name} (Size {tx.size or 'N/A'}, SL {tx.quantity}) "
                            f"- {self._format_vnd(float(tx.total_amount))} - {tx.payment_method} - Trạng thái: {tx.status}"
                        )
                else:
                    lines.append("- Hiện chưa ghi nhận đơn hàng nào gắn với tài khoản của Quý khách.")

            return "\n".join(lines)
        except Exception as e:
            logger.error(f"[AIDataAccess] Lỗi tra cứu dữ liệu đơn hàng: {e}")
            return ""
        finally:
            db.close()
