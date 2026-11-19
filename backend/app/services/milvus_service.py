import logging
from typing import List, Dict, Any
from pymilvus import MilvusClient, DataType
from backend.app.core.config import settings

logger = logging.getLogger("uvicorn.error")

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
        schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="title", datatype=DataType.VARCHAR, max_length=255)
        schema.add_field(field_name="source_file", datatype=DataType.VARCHAR, max_length=100)
        schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=50)
        schema.add_field(field_name="doc_id", datatype=DataType.VARCHAR, max_length=255)

        # Cấu hình Index HNSW với Metric COSINE
        index_params = self.client.prepare_index_params()
        index_params.add_index(
            field_name="vector",
            index_type="HNSW",
            metric_type="COSINE",
            params={"M": 16, "efConstruction": 200}
        )

        self.client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
            index_params=index_params
        )
        logger.info(f"Đã tạo thành công collection '{self.collection_name}' với dimension {dimension}!")

    def insert_chunks(self, chunks: List[Dict], vectors: List[List[float]]) -> int:
        """Nạp các đoạn văn bản kèm vector tương ứng vào Milvus"""
        if not chunks or not vectors or len(chunks) != len(vectors):
            raise ValueError("Số lượng chunks và vectors không khớp nhau.")

        data: List[Dict[str, Any]] = []
        for c, v in zip(chunks, vectors):
            data.append({
                "vector": v,
                "content": c["content"],
                "title": c.get("title", ""),
                "source_file": c.get("source_file", ""),
                "category": c.get("category", "general"),
                "doc_id": c.get("doc_id", "")
            })

        res = self.client.insert(collection_name=self.collection_name, data=data)
        logger.info(f"Đã nạp {len(data)} bản ghi vào collection '{self.collection_name}'.")
        return len(data)

    def search_similar_chunks(self, query_vector: List[float], top_k: int = 4) -> List[Dict]:
        """Tìm kiếm các đoạn văn bản có độ tương đồng Cosine cao nhất"""
        search_params = {"metric_type": "COSINE", "params": {"ef": 64}}
        results = self.client.search(
            collection_name=self.collection_name,
            data=[query_vector],
            limit=top_k,
            search_params=search_params,
            output_fields=["content", "title", "source_file", "category", "doc_id"]
        )

        matched_chunks: List[Dict] = []
        if results and len(results) > 0:
            for hit in results[0]:
                entity = hit.get("entity", {})
                matched_chunks.append({
                    "id": hit.get("id"),
                    "score": hit.get("distance"),  # Với COSINE, distance là điểm tương đồng (từ 0 đến 1)
                    "content": entity.get("content", ""),
                    "title": entity.get("title", ""),
                    "source_file": entity.get("source_file", ""),
                    "category": entity.get("category", "")
                })

        return matched_chunks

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
