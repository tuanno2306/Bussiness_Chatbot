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
_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?84|0)\d{8,10}(?!\d)")
_EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_OTHER_LOOKUP_PHRASES = (
    "số điện thoại",
    "sdt",
    "sđt",
    "mã khách hàng",
    "mã kh",
    "customer id",
    "người khác",
)

_ORDER_INTENT_KEYWORDS = (
    "đơn hàng",
    "đơn của tôi",
    "đơn của anh",
    "đơn của chị",
    "đơn của em",
    "đơn của mình",
    "trạng thái đơn",
    "lịch sử mua",
    "mua hàng",
    "đã mua",
    "đã đặt",
    "giao hàng chưa",
    "mã đơn",
    "vận đơn",
    "sản phẩm tôi",
    "tôi mua",
    "mình mua",
    "em mua",
    "anh mua",
    "chị mua",
    "liệt kê",
)

_STATUS_LABELS = {
    "pending": "Chờ xác nhận",
    "paid": "Đã thanh toán",
    "shipping": "Đang giao hàng",
    "completed": "Đã hoàn thành",
    "cancelled": "Đã hủy",
    "returned": "Đã trả hàng",
    "refunded": "Đã hoàn tiền",
}


class AIDataAccessService:
    """
    Dịch vụ truy cập dữ liệu giới hạn quyền (Read-Only) dành riêng cho Chatbot AI.
    Chỉ được phép đọc bảng `users` (thông tin cơ bản, không bao gồm mật khẩu) và `transactions`.
    Mọi truy vấn đơn hàng ĐỀU bị khóa chặt theo `customer_email` đã xác thực từ JWT.
    Tuyệt đối KHÔNG tra cứu theo số điện thoại, email hay mã khách hàng lấy từ nội dung chat.
    """

    @staticmethod
    def _format_vnd(amount: float) -> str:
        return f"{int(amount):,} VNĐ".replace(",", ".")

    @staticmethod
    def _format_status(status: Optional[str]) -> str:
        raw = (status or "").strip().lower()
        label = _STATUS_LABELS.get(raw)
        return f"{label} ({raw})" if label else (status or "Không rõ")

    @classmethod
    def _format_transaction_line(cls, tx: Transaction) -> str:
        created = tx.created_at.strftime("%d/%m/%Y %H:%M") if tx.created_at else "N/A"
        return (
            f"  + #{tx.order_code}: {tx.product_name} "
            f"(SKU: {tx.product_sku or 'N/A'}, Size: {tx.size or 'N/A'}, SL: {tx.quantity}) "
            f"- Tổng tiền: {cls._format_vnd(float(tx.total_amount))} "
            f"- Thanh toán: {tx.payment_method} "
            f"- Trạng thái: {cls._format_status(tx.status)} "
            f"- Ngày đặt: {created}"
        )

    @staticmethod
    def _mentions_external_identifier(query: str, own_email: Optional[str]) -> bool:
        """Kiểm tra xem tin nhắn có chứa SĐT, mã KH, hoặc email khác với tài khoản đang đăng nhập không."""
        lowered = query.lower()
        if _PHONE_PATTERN.search(query):
            return True
        mentioned_emails = [e.strip().lower() for e in _EMAIL_PATTERN.findall(query)]
        if mentioned_emails:
            clean_own = (own_email or "").strip().lower()
            if any(e != clean_own for e in mentioned_emails):
                return True
        if any(phrase in lowered for phrase in _OTHER_LOOKUP_PHRASES):
            return True
        return False

    def lookup_context_for_query(self, query: str, customer_email: Optional[str] = None) -> str:
        """
        Cung cấp ngữ cảnh khách hàng đang đăng nhập và đơn hàng thuộc chính tài khoản đó.
        - Khi khách đã đăng nhập (`customer_email` từ JWT): LUÔN nhận diện danh tính khách hàng
          và cung cấp danh sách đơn hàng thuộc chính tài khoản đó (để tư vấn & tra cứu ngay mà
          không bao giờ hỏi SĐT / mã khách hàng).
        - Khi khách chưa đăng nhập: chỉ nhắc đăng nhập nếu khách hỏi về đơn hàng/cung cấp SĐT.
        """
        query_text = (query or "").strip()
        lowered = query_text.lower()
        order_codes = _ORDER_CODE_PATTERN.findall(query_text)
        has_order_intent = bool(order_codes) or any(kw in lowered for kw in _ORDER_INTENT_KEYWORDS)
        mentions_ext_id = self._mentions_external_identifier(query_text, customer_email)

        if not customer_email or not customer_email.strip():
            if has_order_intent or mentions_ext_id:
                return (
                    "- Trạng thái đăng nhập: CHƯA ĐĂNG NHẬP.\n"
                    "- Quy định bảo mật: Hệ thống KHÔNG tra cứu đơn hàng qua số điện thoại, email hay mã khách hàng gửi trong khung chat. "
                    "Hãy lịch sự mời Quý khách đăng nhập vào tài khoản NovaSport để hệ thống tự động nhận diện và hiển thị đơn hàng của chính Quý khách."
                )
            return ""

        clean_email = customer_email.strip().lower()
        db = SessionLocal()
        try:
            lines: List[str] = []
            user = db.query(User).filter(User.email == clean_email).first()
            display_name = (user.full_name if user and user.full_name else "Quý khách")
            lines.append(
                f"- Khách hàng đang trò chuyện: {display_name} (Email đăng nhập: {clean_email})."
            )
            lines.append(
                "- Trạng thái phiên đăng nhập: ĐÃ ĐĂNG NHẬP HỢP LỆ TRÊN HỆ THỐNG. "
                "Tuyệt đối KHÔNG yêu cầu khách cung cấp số điện thoại, email hay mã khách hàng để xác minh."
            )

            ownership_filter = (
                or_(Transaction.customer_email == clean_email, Transaction.user_id == user.id)
                if user
                else (Transaction.customer_email == clean_email)
            )

            if mentions_ext_id:
                lines.append(
                    "- [LƯU Ý BẢO MẬT QUYỀN RIÊNG TƯ]: Tin nhắn của khách có đề cập số điện thoại/mã khách hàng/email khác. "
                    "Hệ thống TUYỆT ĐỐI KHÔNG tra cứu đơn hàng bằng SĐT, mã khách hàng hoặc thông tin của người khác để tránh lộ dữ liệu cá nhân. "
                    "Chỉ sử dụng danh sách đơn hàng thuộc chính tài khoản đang đăng nhập bên dưới."
                )

            if order_codes:
                requested_codes = list(dict.fromkeys(code.upper() for code in order_codes))
                found_any = False
                for code in requested_codes:
                    tx = (
                        db.query(Transaction)
                        .filter(Transaction.order_code == code, ownership_filter)
                        .first()
                    )
                    if tx:
                        found_any = True
                        lines.append(f"- Chi tiết đơn hàng #{tx.order_code} thuộc tài khoản của {display_name}:")
                        lines.append(self._format_transaction_line(tx))
                    else:
                        lines.append(
                            f"- Không tìm thấy đơn hàng #{code} thuộc tài khoản của {display_name} "
                            f"(vì lý do bảo mật, hệ thống chỉ cho phép tra cứu đơn hàng thuộc chính tài khoản đang đăng nhập)."
                        )
                if not found_any:
                    # Kèm danh sách ngắn các đơn thực có của khách để hỗ trợ đối chiếu
                    own_txs = (
                        db.query(Transaction)
                        .filter(ownership_filter)
                        .order_by(Transaction.created_at.desc())
                        .limit(10)
                        .all()
                    )
                    if own_txs:
                        lines.append(
                            f"- Các đơn hàng thực tế hiện thuộc tài khoản {display_name} ({len(own_txs)} đơn gần nhất):"
                        )
                        for tx in own_txs:
                            lines.append(self._format_transaction_line(tx))
            else:
                order_limit = 50 if has_order_intent else 10
                total_orders = db.query(Transaction).filter(ownership_filter).count()
                txs = (
                    db.query(Transaction)
                    .filter(ownership_filter)
                    .order_by(Transaction.created_at.desc())
                    .limit(order_limit)
                    .all()
                )
                if txs:
                    lines.append(
                        f"- Tổng số đơn hàng thuộc tài khoản {display_name}: {total_orders} đơn "
                        f"(hiển thị {len(txs)} đơn mới nhất, CHỈ dùng đúng các đơn dưới đây, tuyệt đối không bịa thêm):"
                    )
                    for tx in txs:
                        lines.append(self._format_transaction_line(tx))
                else:
                    lines.append(
                        f"- Tài khoản của {display_name} hiện CHƯA có đơn hàng nào được ghi nhận trên hệ thống."
                    )

            return "\n".join(lines)
        except Exception as e:
            logger.error(f"[AIDataAccess] Lỗi tra cứu dữ liệu đơn hàng: {e}")
            return ""
        finally:
            db.close()
