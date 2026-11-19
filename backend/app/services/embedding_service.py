import time
import logging
import requests
from typing import List
from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

class EmbeddingService:
    """
    Dịch vụ trích xuất Vector nhúng sử dụng mô hình Nemotron Embed của NVIDIA NIM.
    Hỗ trợ tự động fallback linh hoạt với cơ chế Circuit Breaker thông minh.
    Kích thước vector chuẩn: 2048 dimensions.
    """
    def __init__(self):
        self.api_key = settings.NVIDIA_API_KEY
        self.endpoint = "https://integrate.api.nvidia.com/v1/embeddings"
        self.primary_model = settings.NVIDIA_EMBEDDING_MODEL or "nvidia/nemotron-3.5-embed-1b"
        self.fallback_model = "nvidia/nemotron-3-embed-1b"
        self._prefer_fallback = False
        self._last_primary_fail_time = 0
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

    def _call_api(self, model: str, texts: List[str], input_type: str, timeout: int = 15) -> List[List[float]]:
        payload = {
            "model": model,
            "input": texts,
            "encoding_format": "float",
            "input_type": input_type
        }
        res = requests.post(self.endpoint, headers=self.headers, json=payload, timeout=timeout)
        if res.status_code == 200:
            data = res.json()
            return [item["embedding"] for item in data["data"]]
        raise RuntimeError(f"NVIDIA Embedding API error {res.status_code}: {res.text}")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Nhúng tài liệu (Passages) để lập chỉ mục vào Milvus"""
        if not texts:
            return []
        
        batch_size = 10
        all_embeddings: List[List[float]] = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            try:
                if self._prefer_fallback:
                    vectors = self._call_api(self.fallback_model, batch, input_type="passage", timeout=12)
                else:
                    vectors = self._call_api(self.primary_model, batch, input_type="passage", timeout=5)
                all_embeddings.extend(vectors)
            except Exception as e:
                self._prefer_fallback = True
                self._last_primary_fail_time = time.time()
                logger.warning(f"Chuyển sang fallback model '{self.fallback_model}' do lỗi: {str(e)}")
                vectors = self._call_api(self.fallback_model, batch, input_type="passage", timeout=12)
                all_embeddings.extend(vectors)

        return all_embeddings

    def embed_query(self, text: str) -> List[float]:
        """Nhúng câu hỏi của khách hàng (Query) để tìm kiếm trong Milvus"""
        # Nếu primary model vừa lỗi trong vòng 5 phút, ưu tiên dùng fallback model ngay lập tức để phản hồi nhanh (< 1s)
        current_time = time.time()
        if self._prefer_fallback and (current_time - self._last_primary_fail_time < 300):
            try:
                return self._call_api(self.fallback_model, [text], input_type="query", timeout=10)[0]
            except Exception as e:
                logger.warning(f"Fallback model lỗi, thử lại primary: {str(e)}")

        try:
            # Thử primary với timeout ngắn (2.5s) để người dùng không phải chờ lâu
            return self._call_api(self.primary_model, [text], input_type="query", timeout=2.5)[0]
        except Exception as e:
            self._prefer_fallback = True
            self._last_primary_fail_time = current_time
            logger.info(f"Primary model bận, kích hoạt Circuit Breaker sang '{self.fallback_model}' (0.8s)")
            return self._call_api(self.fallback_model, [text], input_type="query", timeout=10)[0]

    def get_dimension(self) -> int:
        """Đo kích thước vector thực tế"""
        sample = self.embed_query("NovaSport")
        return len(sample)
