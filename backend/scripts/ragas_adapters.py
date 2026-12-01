"""
Adapters kết nối Google Gemini (mặc định: gemini-3.8-flash) và NVIDIA NIM
với Ragas 0.4.x (`InstructorBaseRagasLLM` & `BaseRagasEmbedding`).

Tích hợp sẵn cơ chế điều tiết RPM (rate-limit pacing) và retry an toàn cho
Gemini API Free Tier (5 RPM / 20 RPD).
"""

import asyncio
import logging
import os
import time
from typing import Any, List, Optional, Type, TypeVar

from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms.base import InstructorBaseRagasLLM

from backend.app.core.config import settings
from backend.app.services.embedding_service import EmbeddingService

logger = logging.getLogger("uvicorn.error")

T = TypeVar("T")

DEFAULT_GEMINI_JUDGE_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"


class RateLimitedRagasLLM(InstructorBaseRagasLLM):
    """
    Wrapper bao quanh `InstructorBaseRagasLLM` để:
    - Điều tiết tốc độ gọi API theo `max_rpm` (tránh vượt ngưỡng 5 RPM của Gemini Free Tier).
    - Tự động retry có backoff khi gặp lỗi 429 tạm thời theo phút; dừng sớm nếu cạn RPD ngày.
    - Đếm chính xác số lượt gọi Judge LLM đã tiêu thụ.
    """

    def __init__(
        self,
        inner_llm: InstructorBaseRagasLLM,
        provider_name: str,
        model_name: str,
        max_rpm: Optional[float] = 4.0,
        max_retries: int = 3,
    ):
        self.inner = inner_llm
        self.provider_name = provider_name
        self.model_name = model_name
        self.min_interval = (60.0 / max_rpm) if (max_rpm and max_rpm > 0) else 0.0
        self.max_retries = max_retries
        self.total_calls = 0
        self._last_call_ts = 0.0
        self._async_lock = asyncio.Lock()

    @staticmethod
    def _is_non_retryable_error(exc: Exception) -> bool:
        if isinstance(exc, (ImportError, ModuleNotFoundError, ValueError, TypeError)):
            return True
        msg = str(exc).lower()
        return "is required for" in msg or "pip install" in msg or "api_key_invalid" in msg

    @staticmethod
    def _is_daily_quota_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return any(
            marker in msg
            for marker in (
                "perday",
                "per_day",
                "daily",
                "requestsperday",
                "generate_requests_per_model_per_day",
            )
        )

    @staticmethod
    def _is_rate_limit_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return "429" in msg or "resource_exhausted" in msg or "rate limit" in msg or "too many requests" in msg

    def generate(self, prompt: str, response_model: Type[T]) -> T:
        if self.min_interval > 0:
            elapsed = time.monotonic() - self._last_call_ts
            if self._last_call_ts > 0 and elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)

        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                self._last_call_ts = time.monotonic()
                self.total_calls += 1
                return self.inner.generate(prompt, response_model)
            except Exception as exc:
                last_err = exc
                if self._is_non_retryable_error(exc) or self._is_daily_quota_error(exc) or attempt == self.max_retries:
                    raise
                wait_sec = max(self.min_interval, 15.0 * (attempt + 1)) if self._is_rate_limit_error(exc) else 2.0 * (attempt + 1)
                logger.warning(f"[RagasLLM] Thử lại lần {attempt + 2} sau {wait_sec:.1f}s do lỗi: {exc}")
                time.sleep(wait_sec)
        raise RuntimeError(f"Ragas LLM failed after retries: {last_err}")

    async def agenerate(self, prompt: str, response_model: Type[T]) -> T:
        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            async with self._async_lock:
                if self.min_interval > 0 and self._last_call_ts > 0:
                    elapsed = time.monotonic() - self._last_call_ts
                    if elapsed < self.min_interval:
                        await asyncio.sleep(self.min_interval - elapsed)
                self._last_call_ts = time.monotonic()
                self.total_calls += 1
                try:
                    return await self.inner.agenerate(prompt, response_model)
                except Exception as exc:
                    last_err = exc
                    if self._is_daily_quota_error(exc) or attempt == self.max_retries:
                        raise
                    wait_sec = (
                        max(self.min_interval, 16.0 * (attempt + 1))
                        if self._is_rate_limit_error(exc)
                        else 2.0 * (attempt + 1)
                    )
                    logger.warning(f"[RagasLLM] Thử lại lần {attempt + 2} sau {wait_sec:.1f}s do lỗi: {exc}")
            await asyncio.sleep(wait_sec)
        raise RuntimeError(f"Ragas async LLM failed after retries: {last_err}")


class GeminiRagasEmbedding(BaseRagasEmbedding):
    """Adapter embedding dùng `gemini-embedding-001` qua SDK `google-genai` (100 RPM / 1K RPD)."""

    def __init__(self, api_key: str, model: str = DEFAULT_GEMINI_EMBEDDING_MODEL):
        super().__init__()
        from google import genai

        self.client = genai.Client(api_key=api_key)
        self.model = model

    def embed_text(self, text: str, **kwargs: Any) -> List[float]:
        resp = self.client.models.embed_content(model=self.model, contents=text)
        if not resp.embeddings:
            raise RuntimeError("Gemini Embedding API trả về danh sách rỗng.")
        return list(resp.embeddings[0].values)

    async def aembed_text(self, text: str, **kwargs: Any) -> List[float]:
        return await asyncio.to_thread(self.embed_text, text, **kwargs)


class NvidiaRagasEmbedding(BaseRagasEmbedding):
    """Adapter bọc trực tiếp `EmbeddingService` (NVIDIA Nemotron Embed) cho Ragas."""

    def __init__(self, embedding_service: Optional[EmbeddingService] = None):
        super().__init__()
        self.service = embedding_service or EmbeddingService()

    def embed_text(self, text: str, **kwargs: Any) -> List[float]:
        return self.service.embed_query(text)

    async def aembed_text(self, text: str, **kwargs: Any) -> List[float]:
        return await asyncio.to_thread(self.service.embed_query, text)


def resolve_judge_provider(provider: str = "auto") -> str:
    clean = (provider or "auto").strip().lower()
    if clean in ("gemini", "nvidia"):
        return clean
    gemini_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
    return "gemini" if gemini_key.strip() else "nvidia"


def build_ragas_llm(
    provider: str = "auto",
    model: Optional[str] = None,
    max_rpm: Optional[float] = None,
) -> RateLimitedRagasLLM:
    """Khởi tạo Judge LLM cho Ragas từ Gemini API hoặc NVIDIA NIM."""
    from ragas.llms import llm_factory

    resolved_provider = resolve_judge_provider(provider)

    if resolved_provider == "gemini":
        from google import genai

        api_key = (settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")).strip()
        if not api_key:
            raise ValueError("Chưa cấu hình GEMINI_API_KEY trong .env để chạy Ragas với Gemini.")
        target_model = (model or settings.RAGAS_JUDGE_MODEL or DEFAULT_GEMINI_JUDGE_MODEL).strip()
        client = genai.Client(api_key=api_key)
        inner = llm_factory(target_model, provider="google", client=client)
        default_rpm = 12.0 if "lite" in target_model.lower() else 4.0
        effective_rpm = default_rpm if max_rpm is None else max_rpm
        return RateLimitedRagasLLM(
            inner_llm=inner,
            provider_name="gemini",
            model_name=target_model,
            max_rpm=effective_rpm,
        )

    from openai import AsyncOpenAI

    nvidia_key = (settings.NVIDIA_API_KEY or os.getenv("NVIDIA_API_KEY", "")).strip()
    if not nvidia_key:
        raise ValueError("Chưa cấu hình NVIDIA_API_KEY trong .env để chạy Ragas với NVIDIA NIM.")
    target_model = (model or settings.NVIDIA_MODEL).strip()
    client = AsyncOpenAI(api_key=nvidia_key, base_url="https://integrate.api.nvidia.com/v1")
    inner = llm_factory(target_model, provider="openai", client=client)
    effective_rpm = 20.0 if max_rpm is None else max_rpm
    return RateLimitedRagasLLM(
        inner_llm=inner,
        provider_name="nvidia",
        model_name=target_model,
        max_rpm=effective_rpm,
    )


def build_ragas_embeddings(
    provider: str = "auto",
    embedding_service: Optional[EmbeddingService] = None,
) -> BaseRagasEmbedding:
    """Khởi tạo Embedding adapter cho Ragas AnswerRelevancy."""
    resolved_provider = resolve_judge_provider(provider)
    gemini_key = (settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")).strip()

    if resolved_provider == "gemini" and gemini_key:
        return GeminiRagasEmbedding(api_key=gemini_key, model=DEFAULT_GEMINI_EMBEDDING_MODEL)
    return NvidiaRagasEmbedding(embedding_service=embedding_service)
