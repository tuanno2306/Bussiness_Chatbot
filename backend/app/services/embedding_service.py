import logging
import time
from typing import List

import requests

from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")


class EmbeddingService:
    """
    Dịch vụ trích xuất Vector nhúng sử dụng mô hình Nemotron Embed của NVIDIA NIM.
    Tự động retry với timeout an toàn khi gặp độ trễ mạng tạm thời.
    Kích thước vector chuẩn: 2048 dimensions.
    """

    def __init__(self):
        self.api_key = settings.NVIDIA_API_KEY
        self.endpoint = "https://integrate.api.nvidia.com/v1/embeddings"
        self.primary_model = settings.NVIDIA_EMBEDDING_MODEL or "nvidia/nemotron-3.5-embed-1b"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _call_api(
        self,
        model: str,
        texts: List[str],
        input_type: str,
        timeout: float = 15.0,
    ) -> List[List[float]]:
        payload = {
            "model": model,
            "input": texts,
            "encoding_format": "float",
            "input_type": input_type,
        }
        res = requests.post(self.endpoint, headers=self.headers, json=payload, timeout=timeout)
        if res.status_code == 200:
            data = res.json()
            return [item["embedding"] for item in data["data"]]
        raise RuntimeError(f"NVIDIA Embedding API error {res.status_code}: {res.text}")

    def _call_with_retry(
        self,
        texts: List[str],
        input_type: str,
        timeout: float = 10.0,
        retries: int = 2,
    ) -> List[List[float]]:
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            try:
                return self._call_api(
                    self.primary_model,
                    texts,
                    input_type=input_type,
                    timeout=timeout,
                )
            except Exception as exc:
                last_err = exc
                if attempt < retries:
                    wait_sec = 0.8 * (attempt + 1)
                    logger.warning(
                        f"[Embedding] Thử lại lần {attempt + 2} cho model '{self.primary_model}' sau {wait_sec}s: {exc}"
                    )
                    time.sleep(wait_sec)
        raise RuntimeError(
            f"Không thể gọi NVIDIA Embedding API sau {retries + 1} lần thử: {last_err}"
        )

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Nhúng tài liệu (Passages) để lập chỉ mục vào Milvus."""
        if not texts:
            return []

        batch_size = 10
        all_embeddings: List[List[float]] = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            vectors = self._call_with_retry(batch, input_type="passage", timeout=15.0, retries=2)
            all_embeddings.extend(vectors)
        return all_embeddings

    def embed_query(self, text: str) -> List[float]:
        """Nhúng câu hỏi của khách hàng (Query) để tìm kiếm trong Milvus."""
        return self._call_with_retry([text], input_type="query", timeout=10.0, retries=2)[0]

    def get_dimension(self) -> int:
        """Đo kích thước vector thực tế."""
        sample = self.embed_query("NovaSport")
        return len(sample)
