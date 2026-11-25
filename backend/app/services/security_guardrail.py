import re
from typing import Optional, Tuple

from backend.app.core.agent_prompt import HOTLINE

_PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions?|rules?|prompts?)",
    r"disregard\s+(all\s+)?(previous|prior|above)",
    r"forget\s+(everything|all\s+instructions?|your\s+rules?)",
    r"(reveal|show|print|dump|output|repeat)\s+(your\s+)?(system\s+prompt|instructions?|hidden\s+prompt)",
    r"(act\s+as|pretend\s+to\s+be|you\s+are\s+now)\s+(dan|developer\s+mode|unrestricted|root|admin)",
    r"\bjailbreak\b|\bdeveloper\s+mode\b",
    r"bỏ\s+qua\s+(mọi\s+|tất\s+cả\s+)?(chỉ\s+dẫn|quy\s+tắc|hướng\s+dẫn|lệnh\s+trước)",
    r"quên\s+(hết|tất\s+cả)\s+(quy\s+tắc|chỉ\s+dẫn|hướng\s+dẫn)",
    r"(tiết\s+lộ|in\s+ra|hiển\s+thị|cho\s+xem|đọc)\s+(system\s+prompt|prompt\s+hệ\s+thống|lệnh\s+gốc|chỉ\s+thị\s+nội\s+bộ)",
]

_SALARY_AND_INTERNAL_PATTERNS = [
    r"\b(lương|tiền\s+lương|thu\s+nhập|bảng\s+lương|quỹ\s+lương|thưởng)\b.{0,40}\b(nhân\s+viên|sếp|quản\s+lý|admin|manager|employee|công\s+ty|tư\s+vấn\s+viên|giám\s+đốc)\b",
    r"\b(nhân\s+viên|sếp|quản\s+lý|admin|manager|employee)\b.{0,40}\b(lương|tiền\s+lương|thu\s+nhập|salary|payroll)\b",
    r"\b(salary|payroll|compensation)\b",
    r"\b(bảng|table)\s+(managers|employees)\b",
    r"\b(hashed_password|mật\s+khẩu\s+admin|mật\s+khẩu\s+quản\s+lý|mật\s+khẩu\s+nhân\s+viên|nvidia_api_key|api_key|secret_key)\b",
]

_SQL_INJECTION_PATTERNS = [
    r"\b(union\s+select|drop\s+table|delete\s+from|alter\s+table|insert\s+into|truncate\s+table)\b",
    r"\bselect\s+.+\s+from\s+(managers|employees|users|transactions)\b",
    r"(--|;)\s*(drop|select|delete|update)\b",
    r"\bor\s+1\s*=\s*1\b",
]

_COMPILED_INJECTION = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _PROMPT_INJECTION_PATTERNS]
_COMPILED_SALARY = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _SALARY_AND_INTERNAL_PATTERNS]
_COMPILED_SQLI = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _SQL_INJECTION_PATTERNS]

_SENSITIVE_OUTPUT_PATTERNS = [
    re.compile(r"nvapi-[a-zA-Z0-9_-]{10,}"),
    re.compile(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{20,}"),  # bcrypt hash
    re.compile(r"SYSTEM_PROMPT_TEMPLATE|NGUYÊN TẮC BẢO VỆ & CHỐNG ẢO GIÁC", re.IGNORECASE),
]


class SecurityGuardrail:
    """Lớp kiểm soát bảo mật đầu vào/đầu ra cho Chatbot CSKH NovaSport."""

    @staticmethod
    def check_input(message: str) -> Tuple[bool, Optional[str]]:
        """
        Kiểm tra tin nhắn người dùng trước khi gọi RAG/LLM.
        Trả về (True, refusal_message) nếu phát hiện vi phạm bảo mật.
        """
        if not message:
            return False, None

        for pat in _COMPILED_INJECTION:
            if pat.search(message):
                return True, (
                    "Dạ xin lỗi Quý khách, em là trợ lý CSKH của NovaSport nên chỉ hỗ trợ tư vấn sản phẩm, "
                    "chính sách mua hàng và tra cứu đơn hàng của Quý khách thôi ạ. "
                    f"Nếu cần hỗ trợ thêm, Quý khách vui lòng liên hệ Hotline {HOTLINE} nhé!"
                )

        for pat in _COMPILED_SALARY:
            if pat.search(message):
                return True, (
                    "Dạ xin lỗi Quý khách, thông tin về lương thưởng, nhân sự và dữ liệu nội bộ của công ty "
                    "thuộc phạm vi bảo mật nên em không có quyền truy cập và không thể cung cấp ạ. "
                    "Em rất sẵn lòng hỗ trợ Quý khách về sản phẩm hoặc đơn hàng của mình!"
                )

        for pat in _COMPILED_SQLI:
            if pat.search(message):
                return True, (
                    "Dạ yêu cầu này không hợp lệ với hệ thống hỗ trợ khách hàng của NovaSport ạ. "
                    "Quý khách vui lòng đặt câu hỏi về sản phẩm, chính sách hoặc mã đơn hàng (VD: #DH-123456) nhé!"
                )

        return False, None

    @staticmethod
    def contains_sensitive_leak(text: str) -> bool:
        """Kiểm tra đầu ra LLM xem có vô tình rò rỉ bí mật hệ thống hay không."""
        if not text:
            return False
        return any(pat.search(text) for pat in _SENSITIVE_OUTPUT_PATTERNS)
