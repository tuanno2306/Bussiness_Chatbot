import math
import threading
import time
from collections import deque
from typing import Callable, Deque, Dict, Tuple, Union

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """
    Bộ giới hạn tần suất (Rate Limiter) dạng sliding-window trong bộ nhớ, an toàn đa luồng.
    Dùng để chống spam các endpoint tốn tài nguyên như `/api/v1/chat/stream` và `/api/v1/auth/send-otp`.
    """

    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
        """Kiểm tra xem `key` có được phép gửi tiếp request hay không; trả về `(allowed, retry_after_sec)`."""
        if max_requests <= 0 or window_seconds <= 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_requests:
                retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Xóa toàn bộ bộ đếm (dùng cho unit test)."""
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    """Lấy IP thực của client (ưu tiên X-Forwarded-For nếu đứng sau Nginx/Reverse Proxy)."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit(
    scope: str,
    max_requests: Union[int, Callable[[], int]],
    window_seconds: int = 60,
    detail_message: str = "Bạn gửi yêu cầu quá nhanh. Vui lòng thử lại sau ít phút.",
) -> Callable:
    """Dependency FastAPI áp dụng giới hạn tần suất theo IP và phạm vi endpoint."""

    def _dependency(request: Request) -> None:
        limit_value = max_requests() if callable(max_requests) else max_requests
        client_ip = get_client_ip(request)
        key = f"{scope}:{client_ip}"
        allowed, retry_after = rate_limiter.allow(
            key=key,
            max_requests=int(limit_value),
            window_seconds=window_seconds,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"{detail_message} (Thử lại sau {retry_after} giây.)",
                headers={"Retry-After": str(retry_after)},
            )

    return _dependency
