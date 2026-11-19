import logging
import sys
from backend.app.services.chunking_service import ChunkingService
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.milvus_service import MilvusService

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

    # 4. Trích xuất Vectors cho từng Chunk
    texts = [c["content"] for c in chunks]
    logger.info(f"-> Đang tính toán Vector nhúng cho {len(texts)} chunks qua NVIDIA API...")
    vectors = embedder.embed_documents(texts)
    logger.info(f"-> Hoàn tất trích xuất {len(vectors)} vectors.")

    # 5. Nạp vào Milvus Collection
    inserted = milvus.insert_chunks(chunks, vectors)
    logger.info(f"-> Đã lưu thành công {inserted} bản ghi vào collection '{milvus.collection_name}'!")

    # 6. Kiểm tra lại kết quả
    stats = milvus.get_stats()
    logger.info(f"-> Thống kê Collection: {stats}")

    # 7. Thử nghiệm tìm kiếm tương đồng 1 câu hỏi mẫu
    test_query = "Chính sách đổi hàng của shop trong mấy ngày và phí ai trả?"
    logger.info(f"\n[KIỂM THỬ TRUY VẤN MẪU]: '{test_query}'")
    q_vec = embedder.embed_query(test_query)
    results = milvus.search_similar_chunks(q_vec, top_k=2)

    for i, r in enumerate(results):
        logger.info(f"\nTop {i+1} (Score: {r['score']:.4f}) - Nguồn: {r['source_file']} - Tiêu đề: {r['title']}")
        logger.info(f"Trích xuất: {r['content'][:180]}...")

    logger.info("\n=== HOÀN TẤT INGESTION THÀNH CÔNG 100%! ===")

if __name__ == "__main__":
    run_ingestion()
