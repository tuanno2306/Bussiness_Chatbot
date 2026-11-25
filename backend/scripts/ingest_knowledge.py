import logging
import sys
from backend.app.core.config import settings
from backend.app.services.chunking_service import ChunkingService
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.milvus_service import MilvusService
from backend.app.services.sparse_service import SparseService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ingest")

def run_ingestion():
    logger.info("=== BẮT ĐẦU QUY TRÌNH NẠP DỮ LIỆU TRI THỨC VÀO MILVUS DOCKER ===")

    # 1. Khởi tạo Chunking Service
    chunker = ChunkingService()
    chunks = chunker.load_and_chunk_all()
    logger.info(f"-> Đã phân đoạn thành công {len(chunks)} chunks từ các file Markdown.")

    if not chunks:
        logger.error("Không tìm thấy dữ liệu trong backend/knowledge_base/")
        sys.exit(1)

    # 2. Khởi tạo Embedding Service
    embedder = EmbeddingService()
    dim = embedder.get_dimension()
    logger.info(f"-> Kích thước Vector từ mô hình Nemotron Embed: {dim} dimensions.")

    # 3. Khởi tạo Milvus Service & Collection
    milvus = MilvusService()
    milvus.init_collection(dimension=dim, drop_existing=True)

    # 4. Trích xuất Dense Vectors & BM25 Sparse Vectors cho từng Chunk
    texts = [c["content"] for c in chunks]
    logger.info(f"-> Đang tính toán Dense Vector nhúng cho {len(texts)} chunks qua NVIDIA API...")
    vectors = embedder.embed_documents(texts)
    logger.info(f"-> Hoàn tất trích xuất {len(vectors)} dense vectors.")

    sparse = SparseService().fit(texts)
    sparse.save(settings.BM25_VOCAB_PATH)
    sparse_vectors = sparse.encode_documents(texts)
    logger.info(f"-> Hoàn tất trích xuất {len(sparse_vectors)} BM25 sparse vectors.")

    # 5. Nạp vào Milvus Collection
    inserted = milvus.insert_chunks(chunks, vectors, sparse_vectors=sparse_vectors)
    logger.info(f"-> Đã lưu thành công {inserted} bản ghi vào collection '{milvus.collection_name}'!")

    # 6. Kiểm tra lại kết quả
    stats = milvus.get_stats()
    logger.info(f"-> Thống kê Collection: {stats}")

    # 7. Thử nghiệm tìm kiếm Hybrid (Dense + Sparse) với câu hỏi mẫu
    test_query = "Chính sách đổi hàng của shop trong mấy ngày và phí ai trả?"
    logger.info(f"\n[KIỂM THỬ HYBRID SEARCH]: '{test_query}'")
    q_vec = embedder.embed_query(test_query)
    q_sparse = sparse.encode_query(test_query)
    results = milvus.hybrid_search(
        q_vec,
        q_sparse,
        top_k=2,
        candidate_k=settings.HYBRID_CANDIDATE_K,
        rrf_k=settings.HYBRID_RRF_K
    )

    for i, r in enumerate(results):
        logger.info(f"\nTop {i+1} (Score: {r['score']:.4f}) - Nguồn: {r['source_file']} - Tiêu đề: {r['title']}")
        logger.info(f"Trích xuất: {r['content'][:180]}...")

    logger.info("\n=== HOÀN TẤT INGESTION THÀNH CÔNG 100%! ===")

if __name__ == "__main__":
    run_ingestion()
