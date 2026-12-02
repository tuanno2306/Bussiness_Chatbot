import logging
import threading
from typing import Any, Callable, Dict, List, Optional, TypeVar

from pymilvus import AnnSearchRequest, DataType, MilvusClient, MilvusException, RRFRanker

from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

_OUTPUT_FIELDS = ["content", "title", "source_file", "category", "doc_id"]
_DEFAULT_VARCHAR_LIMITS: Dict[str, int] = {
    "content": 65535,
    "title": 255,
    "source_file": 100,
    "category": 50,
    "doc_id": 255,
}
_T = TypeVar("_T")


class MilvusService:
    """
    Dịch vụ thao tác với Milvus Vector Database theo cơ chế kết nối lười (lazy connect),
    tự động thử kết nối lại 1 lần khi mất kết nối tạm thời và cắt an toàn chuỗi UTF-8 theo schema.
    """

    def __init__(self, timeout: Optional[float] = None):
        configured_uri = (settings.MILVUS_URI or "").strip()
        if configured_uri:
            self.uri = configured_uri
            self.token = (settings.MILVUS_TOKEN or "").strip()
            self.timeout = 15.0 if timeout is None else timeout
        else:
            self.uri = f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}"
            self.token = (settings.MILVUS_TOKEN or "").strip()
            self.timeout = 5.0 if timeout is None else timeout
        self.collection_name = settings.MILVUS_COLLECTION_NAME
        self._client: Optional[MilvusClient] = None
        self._lock = threading.Lock()
        self._varchar_limits: Optional[Dict[str, int]] = None

    @property
    def client(self) -> MilvusClient:
        return self._get_client()

    def _get_client(self) -> MilvusClient:
        with self._lock:
            if self._client is None:
                kwargs: Dict[str, Any] = {"uri": self.uri, "timeout": self.timeout}
                if self.token:
                    kwargs["token"] = self.token
                self._client = MilvusClient(**kwargs)
            return self._client

    def _reset_client(self) -> None:
        with self._lock:
            client = self._client
            self._client = None
            self._varchar_limits = None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    def _run_with_retry(self, fn: Callable[[MilvusClient], _T]) -> _T:
        """Thực thi thao tác Milvus và tự reset + thử lại 1 lần nếu gặp lỗi kết nối/RPC."""
        last_exc: Optional[Exception] = None
        for attempt in range(2):
            client = self._get_client()
            try:
                return fn(client)
            except (MilvusException, ConnectionError, TimeoutError, OSError) as exc:
                last_exc = exc
                logger.warning(
                    f"[Milvus] Lỗi kết nối lần {attempt + 1} tới {self.uri}: {exc}"
                )
                self._reset_client()
                if attempt == 1:
                    raise
        raise last_exc  # pragma: no cover

    def _ensure_loaded(self, client: MilvusClient) -> None:
        """Đảm bảo collection đã được nạp lên RAM trước khi truy vấn."""
        try:
            state_info = client.get_load_state(collection_name=self.collection_name)
            state_str = str(
                state_info.get("state", "") if isinstance(state_info, dict) else state_info
            )
            if "Loaded" not in state_str:
                client.load_collection(collection_name=self.collection_name)
        except Exception as exc:
            logger.debug(f"[Milvus] Không thể kiểm tra/load collection '{self.collection_name}': {exc}")

    @staticmethod
    def _truncate_utf8(text: Any, max_bytes: int) -> str:
        """Cắt chuỗi theo giới hạn byte UTF-8 mà không làm vỡ ký tự đa byte (tiếng Việt)."""
        raw = "" if text is None else str(text)
        if max_bytes <= 0:
            return ""
        encoded = raw.encode("utf-8")
        if len(encoded) <= max_bytes:
            return raw
        return encoded[:max_bytes].decode("utf-8", errors="ignore")

    def _get_varchar_limits(self, client: MilvusClient) -> Dict[str, int]:
        """Đọc giới hạn max_length của các trường VARCHAR từ schema Milvus hiện tại."""
        if self._varchar_limits is not None:
            return self._varchar_limits

        limits = dict(_DEFAULT_VARCHAR_LIMITS)
        try:
            info = client.describe_collection(self.collection_name)
            fields = info.get("fields", []) if isinstance(info, dict) else []
            for field in fields:
                name = field.get("name")
                params = field.get("params") or {}
                max_len = params.get("max_length")
                if name in limits and max_len is not None:
                    limits[name] = int(max_len)
        except Exception as exc:
            logger.debug(f"[Milvus] Dùng giới hạn VARCHAR mặc định do không đọc được schema: {exc}")

        self._varchar_limits = limits
        return limits

    def init_collection(self, dimension: int = 2048, drop_existing: bool = False):
        """Khởi tạo collection và index HNSW + SPARSE_INVERTED_INDEX cho Milvus."""
        def _op(client: MilvusClient) -> None:
            if client.has_collection(self.collection_name):
                if drop_existing:
                    logger.info(f"Xóa collection cũ '{self.collection_name}' để tạo mới...")
                    client.drop_collection(self.collection_name)
                    self._varchar_limits = None
                else:
                    logger.info(f"Collection '{self.collection_name}' đã tồn tại, tiếp tục sử dụng.")
                    return

            schema = client.create_schema(
                auto_id=True,
                enable_dynamic_field=True,
                description="Kho tri thức RAG NovaSport CSKH",
            )
            schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
            schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=dimension)
            schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)
            schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=65535)
            schema.add_field(field_name="title", datatype=DataType.VARCHAR, max_length=255)
            schema.add_field(field_name="source_file", datatype=DataType.VARCHAR, max_length=100)
            schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=50)
            schema.add_field(field_name="doc_id", datatype=DataType.VARCHAR, max_length=255)

            index_params = client.prepare_index_params()
            index_params.add_index(
                field_name="vector",
                index_type="HNSW",
                metric_type="COSINE",
                params={"M": 16, "efConstruction": 200},
            )
            index_params.add_index(
                field_name="sparse_vector",
                index_type="SPARSE_INVERTED_INDEX",
                metric_type="IP",
                params={"drop_ratio_build": 0.2},
            )

            client.create_collection(
                collection_name=self.collection_name,
                schema=schema,
                index_params=index_params,
            )
            self._varchar_limits = dict(_DEFAULT_VARCHAR_LIMITS)
            logger.info(
                f"Đã tạo thành công collection '{self.collection_name}' với dimension {dimension}!"
            )

        self._run_with_retry(_op)

    def insert_chunks(
        self,
        chunks: List[Dict],
        vectors: List[List[float]],
        sparse_vectors: Optional[List[Dict[int, float]]] = None,
    ) -> int:
        """Nạp các đoạn văn bản kèm dense vector và sparse vector tương ứng vào Milvus."""
        if not chunks or not vectors or len(chunks) != len(vectors):
            raise ValueError("Số lượng chunks và vectors không khớp nhau.")
        if sparse_vectors is not None and len(sparse_vectors) != len(chunks):
            raise ValueError("Số lượng chunks và sparse_vectors không khớp nhau.")

        def _op(client: MilvusClient) -> int:
            limits = self._get_varchar_limits(client)
            data: List[Dict[str, Any]] = []
            for idx, (c, v) in enumerate(zip(chunks, vectors)):
                row: Dict[str, Any] = {
                    "vector": v,
                    "content": self._truncate_utf8(c.get("content", ""), limits["content"]),
                    "title": self._truncate_utf8(c.get("title", ""), limits["title"]),
                    "source_file": self._truncate_utf8(
                        c.get("source_file", ""), limits["source_file"]
                    ),
                    "category": self._truncate_utf8(
                        c.get("category", "general"), limits["category"]
                    ),
                    "doc_id": self._truncate_utf8(c.get("doc_id", ""), limits["doc_id"]),
                }
                if sparse_vectors is not None:
                    row["sparse_vector"] = sparse_vectors[idx]
                data.append(row)

            client.insert(collection_name=self.collection_name, data=data)
            logger.info(f"Đã nạp {len(data)} bản ghi vào collection '{self.collection_name}'.")
            return len(data)

        return self._run_with_retry(_op)

    @staticmethod
    def _format_hits(results: List[List[Dict]]) -> List[Dict]:
        """Chuẩn hóa kết quả trả về từ Milvus search / hybrid_search."""
        matched_chunks: List[Dict] = []
        if results and len(results) > 0:
            for hit in results[0]:
                entity = hit.get("entity", {})
                matched_chunks.append(
                    {
                        "id": hit.get("id"),
                        "score": hit.get("distance"),
                        "content": entity.get("content", ""),
                        "title": entity.get("title", ""),
                        "source_file": entity.get("source_file", ""),
                        "category": entity.get("category", ""),
                        "doc_id": entity.get("doc_id", ""),
                    }
                )
        return matched_chunks

    def search_similar_chunks(self, query_vector: List[float], top_k: int = 4) -> List[Dict]:
        """Tìm kiếm Dense Vector đơn thuần theo độ tương đồng Cosine."""
        def _op(client: MilvusClient) -> List[Dict]:
            self._ensure_loaded(client)
            search_params = {"metric_type": "COSINE", "params": {"ef": 64}}
            results = client.search(
                collection_name=self.collection_name,
                data=[query_vector],
                anns_field="vector",
                limit=top_k,
                search_params=search_params,
                output_fields=_OUTPUT_FIELDS,
            )
            return self._format_hits(results)

        return self._run_with_retry(_op)

    def hybrid_search(
        self,
        dense_vector: List[float],
        sparse_vector: Dict[int, float],
        top_k: int = 4,
        candidate_k: int = 20,
        rrf_k: int = 60,
    ) -> List[Dict]:
        """Tìm kiếm Hybrid kết hợp Dense (COSINE) và BM25 Sparse (IP) bằng RRFRanker."""
        if not sparse_vector:
            return self.search_similar_chunks(dense_vector, top_k=top_k)

        def _op(client: MilvusClient) -> List[Dict]:
            self._ensure_loaded(client)
            dense_req = AnnSearchRequest(
                data=[dense_vector],
                anns_field="vector",
                param={"metric_type": "COSINE", "params": {"ef": 64}},
                limit=candidate_k,
            )
            sparse_req = AnnSearchRequest(
                data=[sparse_vector],
                anns_field="sparse_vector",
                param={"metric_type": "IP", "params": {"drop_ratio_search": 0.2}},
                limit=candidate_k,
            )
            results = client.hybrid_search(
                collection_name=self.collection_name,
                reqs=[dense_req, sparse_req],
                ranker=RRFRanker(k=rrf_k),
                limit=top_k,
                output_fields=_OUTPUT_FIELDS,
            )
            return self._format_hits(results)

        return self._run_with_retry(_op)

    def delete_by_source_file(self, source_file: str) -> None:
        """Xóa toàn bộ chunks thuộc một file tri thức cụ thể khỏi Milvus."""
        safe_name = source_file.replace('"', '\\"')

        def _op(client: MilvusClient) -> None:
            if not client.has_collection(self.collection_name):
                return
            client.delete(
                collection_name=self.collection_name,
                filter=f'source_file == "{safe_name}"',
            )
            logger.info(
                f"Đã xóa các bản ghi của '{source_file}' khỏi '{self.collection_name}'."
            )

        self._run_with_retry(_op)

    def fetch_existing_dense_vectors(self) -> Dict[str, List[float]]:
        """Lấy map doc_id -> dense vector hiện có để tránh gọi lại Embedding API cho file không đổi."""
        try:
            def _op(client: MilvusClient) -> Dict[str, List[float]]:
                if not client.has_collection(self.collection_name):
                    return {}
                self._ensure_loaded(client)
                rows = client.query(
                    collection_name=self.collection_name,
                    filter="",
                    output_fields=["doc_id", "vector"],
                    limit=10000,
                )
                return {
                    r["doc_id"]: r["vector"]
                    for r in rows
                    if r.get("doc_id") and r.get("vector")
                }

            return self._run_with_retry(_op)
        except Exception as e:
            logger.warning(
                f"Không thể đọc vector hiện có từ Milvus, sẽ embed lại toàn bộ: {e}"
            )
            return {}

    def get_stats(self) -> Dict[str, Any]:
        """Lấy trạng thái kết nối và số lượng vectors trong collection mà không làm crash API."""
        try:
            def _op(client: MilvusClient) -> Dict[str, Any]:
                if not client.has_collection(self.collection_name):
                    return {
                        "exists": False,
                        "count": 0,
                        "name": self.collection_name,
                        "connected": True,
                    }
                self._ensure_loaded(client)
                count_res = client.query(
                    collection_name=self.collection_name,
                    filter="",
                    output_fields=["count(*)"],
                )
                total = count_res[0].get("count(*)", 0) if count_res else 0
                return {
                    "exists": True,
                    "count": total,
                    "name": self.collection_name,
                    "connected": True,
                }

            return self._run_with_retry(_op)
        except Exception as exc:
            logger.warning(f"[Milvus] Không thể lấy thống kê từ {self.uri}: {exc}")
            return {
                "exists": False,
                "count": 0,
                "name": self.collection_name,
                "connected": False,
                "error": str(exc),
            }
