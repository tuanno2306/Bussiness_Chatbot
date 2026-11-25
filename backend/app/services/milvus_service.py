import logging
from typing import List, Dict, Any, Optional
from pymilvus import MilvusClient, DataType, AnnSearchRequest, RRFRanker
from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

_OUTPUT_FIELDS = ["content", "title", "source_file", "category", "doc_id"]

class MilvusService:
    def __init__(self):
        self.uri = f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}"
        self.collection_name = settings.MILVUS_COLLECTION_NAME
        self.client = MilvusClient(uri=self.uri)

    def init_collection(self, dimension: int = 2048, drop_existing: bool = False):
        """Khởi tạo collection và index HNSW cho Milvus"""
        if self.client.has_collection(self.collection_name):
            if drop_existing:
                logger.info(f"Xóa collection cũ '{self.collection_name}' để tạo mới...")
                self.client.drop_collection(self.collection_name)
            else:
                logger.info(f"Collection '{self.collection_name}' đã tồn tại, tiếp tục sử dụng.")
                return

        # Khởi tạo Schema Milvus
        schema = self.client.create_schema(
            auto_id=True,
            enable_dynamic_field=True,
            description="Kho tri thức RAG NovaSport CSKH"
        )
        schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
        schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=dimension)
        schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)
        schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="title", datatype=DataType.VARCHAR, max_length=255)
        schema.add_field(field_name="source_file", datatype=DataType.VARCHAR, max_length=100)
        schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=50)
        schema.add_field(field_name="doc_id", datatype=DataType.VARCHAR, max_length=255)

        # Cấu hình Index HNSW cho Dense Vector và SPARSE_INVERTED_INDEX cho Sparse Vector
        index_params = self.client.prepare_index_params()
        index_params.add_index(
            field_name="vector",
            index_type="HNSW",
            metric_type="COSINE",
            params={"M": 16, "efConstruction": 200}
        )
        index_params.add_index(
            field_name="sparse_vector",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="IP",
            params={"drop_ratio_build": 0.2}
        )

        self.client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
            index_params=index_params
        )
        logger.info(f"Đã tạo thành công collection '{self.collection_name}' với dimension {dimension}!")

    def insert_chunks(
        self,
        chunks: List[Dict],
        vectors: List[List[float]],
        sparse_vectors: Optional[List[Dict[int, float]]] = None
    ) -> int:
        """Nạp các đoạn văn bản kèm dense vector và sparse vector tương ứng vào Milvus"""
        if not chunks or not vectors or len(chunks) != len(vectors):
            raise ValueError("Số lượng chunks và vectors không khớp nhau.")
        if sparse_vectors is not None and len(sparse_vectors) != len(chunks):
            raise ValueError("Số lượng chunks và sparse_vectors không khớp nhau.")

        data: List[Dict[str, Any]] = []
        for idx, (c, v) in enumerate(zip(chunks, vectors)):
            row: Dict[str, Any] = {
                "vector": v,
                "content": c["content"],
                "title": c.get("title", ""),
                "source_file": c.get("source_file", ""),
                "category": c.get("category", "general"),
                "doc_id": c.get("doc_id", "")
            }
            if sparse_vectors is not None:
                row["sparse_vector"] = sparse_vectors[idx]
            data.append(row)

        self.client.insert(collection_name=self.collection_name, data=data)
        logger.info(f"Đã nạp {len(data)} bản ghi vào collection '{self.collection_name}'.")
        return len(data)

    @staticmethod
    def _format_hits(results: List[List[Dict]]) -> List[Dict]:
        """Chuẩn hóa kết quả trả về từ Milvus search / hybrid_search"""
        matched_chunks: List[Dict] = []
        if results and len(results) > 0:
            for hit in results[0]:
                entity = hit.get("entity", {})
                matched_chunks.append({
                    "id": hit.get("id"),
                    "score": hit.get("distance"),
                    "content": entity.get("content", ""),
                    "title": entity.get("title", ""),
                    "source_file": entity.get("source_file", ""),
                    "category": entity.get("category", ""),
                    "doc_id": entity.get("doc_id", "")
                })
        return matched_chunks

    def search_similar_chunks(self, query_vector: List[float], top_k: int = 4) -> List[Dict]:
        """Tìm kiếm Dense Vector đơn thuần theo độ tương đồng Cosine"""
        search_params = {"metric_type": "COSINE", "params": {"ef": 64}}
        results = self.client.search(
            collection_name=self.collection_name,
            data=[query_vector],
            anns_field="vector",
            limit=top_k,
            search_params=search_params,
            output_fields=_OUTPUT_FIELDS
        )
        return self._format_hits(results)

    def hybrid_search(
        self,
        dense_vector: List[float],
        sparse_vector: Dict[int, float],
        top_k: int = 4,
        candidate_k: int = 20,
        rrf_k: int = 60
    ) -> List[Dict]:
        """Tìm kiếm Hybrid kết hợp Dense (COSINE) và BM25 Sparse (IP) bằng RRFRanker"""
        if not sparse_vector:
            return self.search_similar_chunks(dense_vector, top_k=top_k)

        dense_req = AnnSearchRequest(
            data=[dense_vector],
            anns_field="vector",
            param={"metric_type": "COSINE", "params": {"ef": 64}},
            limit=candidate_k
        )
        sparse_req = AnnSearchRequest(
            data=[sparse_vector],
            anns_field="sparse_vector",
            param={"metric_type": "IP", "params": {"drop_ratio_search": 0.2}},
            limit=candidate_k
        )
        results = self.client.hybrid_search(
            collection_name=self.collection_name,
            reqs=[dense_req, sparse_req],
            ranker=RRFRanker(k=rrf_k),
            limit=top_k,
            output_fields=_OUTPUT_FIELDS
        )
        return self._format_hits(results)

    def delete_by_source_file(self, source_file: str) -> None:
        """Xóa toàn bộ chunks thuộc một file tri thức cụ thể khỏi Milvus"""
        if not self.client.has_collection(self.collection_name):
            return
        safe_name = source_file.replace('"', '\\"')
        self.client.delete(
            collection_name=self.collection_name,
            filter=f'source_file == "{safe_name}"'
        )
        logger.info(f"Đã xóa các bản ghi của '{source_file}' khỏi '{self.collection_name}'.")

    def fetch_existing_dense_vectors(self) -> Dict[str, List[float]]:
        """Lấy map doc_id -> dense vector hiện có để tránh gọi lại Embedding API cho file không đổi"""
        if not self.client.has_collection(self.collection_name):
            return {}
        try:
            rows = self.client.query(
                collection_name=self.collection_name,
                filter="",
                output_fields=["doc_id", "vector"],
                limit=10000
            )
            return {
                r["doc_id"]: r["vector"]
                for r in rows
                if r.get("doc_id") and r.get("vector")
            }
        except Exception as e:
            logger.warning(f"Không thể đọc vector hiện có từ Milvus, sẽ embed lại toàn bộ: {e}")
            return {}

    def get_stats(self) -> Dict:
        """Lấy số lượng vectors trong collection"""
        if not self.client.has_collection(self.collection_name):
            return {"exists": False, "count": 0}
        
        info = self.client.describe_collection(self.collection_name)
        count_res = self.client.query(
            collection_name=self.collection_name,
            filter="",
            output_fields=["count(*)"]
        )
        total = count_res[0].get("count(*)", 0) if count_res else 0
        return {"exists": True, "count": total, "name": self.collection_name}
