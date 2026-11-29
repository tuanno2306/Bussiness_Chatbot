import logging
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from backend.app.core.config import settings
from backend.app.services.chunking_service import ChunkingService
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.milvus_service import MilvusService
from backend.app.services.sparse_service import SparseService

logger = logging.getLogger("uvicorn.error")

_FILENAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*\.md$")


class KnowledgeSyncService:
    """
    Dịch vụ quản lý các file Policy Markdown và đồng bộ tự động vào Milvus (Dense + BM25 Sparse).
    """

    _sync_lock = threading.Lock()

    def __init__(self, kb_dir: str = "backend/knowledge_base"):
        self.kb_dir = Path(kb_dir)
        self.chunker = ChunkingService(kb_dir=kb_dir)

    def _resolve_policy_path(self, filename: str) -> Path:
        """Kiểm tra tên file hợp lệ và chống path traversal."""
        clean_name = filename.strip()
        if not _FILENAME_PATTERN.match(clean_name) or clean_name.upper() == "README.MD":
            raise ValueError("Tên file policy không hợp lệ (chỉ chấp nhận chữ, số, '_', '-' và đuôi .md).")
        target = (self.kb_dir / clean_name).resolve()
        if target.parent != self.kb_dir.resolve():
            raise ValueError("Đường dẫn file không hợp lệ.")
        return target

    @staticmethod
    def _extract_title(content: str, fallback: str) -> str:
        match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        return match.group(1).strip() if match else fallback

    def list_policies(self) -> List[Dict]:
        """Liệt kê tất cả file policy .md kèm metadata và số lượng chunks."""
        if not self.kb_dir.exists():
            return []

        items: List[Dict] = []
        for filepath in sorted(self.kb_dir.glob("*.md")):
            if filepath.name == "README.md":
                continue
            content = filepath.read_text(encoding="utf-8")
            stat = filepath.stat()
            chunks = self.chunker.chunk_content(filepath.name, content)
            category = chunks[0]["category"] if chunks else "general"
            items.append({
                "filename": filepath.name,
                "title": self._extract_title(content, filepath.name),
                "category": category,
                "size_bytes": stat.st_size,
                "chunk_count": len(chunks),
                "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            })
        return items

    def get_policy(self, filename: str) -> Dict:
        """Đọc nội dung Markdown và danh sách chunks hiện tại của một policy."""
        filepath = self._resolve_policy_path(filename)
        if not filepath.exists():
            raise FileNotFoundError(f"Không tìm thấy policy '{filename}'.")

        content = filepath.read_text(encoding="utf-8")
        stat = filepath.stat()
        chunks = self.chunker.chunk_content(filepath.name, content)
        return {
            "filename": filepath.name,
            "title": self._extract_title(content, filepath.name),
            "category": chunks[0]["category"] if chunks else "general",
            "content": content,
            "chunk_count": len(chunks),
            "chunks": chunks,
            "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        }

    def preview_chunks(self, filename: str, content: str) -> List[Dict]:
        """Xem trước các chunks sẽ được tạo từ nội dung Markdown trước khi lưu."""
        self._resolve_policy_path(filename)
        if not content.strip():
            return []
        return self.chunker.chunk_content(filename.strip(), content)

    def _sync_all_to_milvus(self, changed_filename: Optional[str] = None) -> Dict:
        """
        Đồng bộ toàn bộ knowledge base vào Milvus (Dense + Sparse) và cập nhật bm25_vocab.json.
        Tái sử dụng dense vector của các file không đổi để tiết kiệm chi phí & thời gian API.
        """
        start_time = time.time()
        all_chunks = self.chunker.load_and_chunk_all()
        if not all_chunks:
            raise ValueError("Knowledge base không có chunk nào để đồng bộ.")

        milvus = MilvusService()
        embedder = EmbeddingService()

        existing_vectors = milvus.fetch_existing_dense_vectors()
        dense_vectors: List[Optional[List[float]]] = [None] * len(all_chunks)
        indices_to_embed: List[int] = []

        for idx, chunk in enumerate(all_chunks):
            doc_id = chunk.get("doc_id", "")
            is_changed_file = changed_filename and chunk.get("source_file") == changed_filename
            if not is_changed_file and doc_id in existing_vectors:
                dense_vectors[idx] = existing_vectors[doc_id]
            else:
                indices_to_embed.append(idx)

        if indices_to_embed:
            texts_to_embed = [all_chunks[i]["content"] for i in indices_to_embed]
            new_vectors = embedder.embed_documents(texts_to_embed)
            for idx, vec in zip(indices_to_embed, new_vectors):
                dense_vectors[idx] = vec

        dim = len(dense_vectors[0]) if dense_vectors and dense_vectors[0] else embedder.get_dimension()

        all_texts = [c["content"] for c in all_chunks]
        sparse = SparseService().fit(all_texts)
        sparse.save(settings.BM25_VOCAB_PATH)
        sparse_vectors = sparse.encode_documents(all_texts)

        milvus.init_collection(dimension=dim, drop_existing=True)
        inserted = milvus.insert_chunks(all_chunks, dense_vectors, sparse_vectors=sparse_vectors)

        elapsed = round(time.time() - start_time, 2)
        logger.info(
            f"[KnowledgeSync] Đồng bộ {inserted} chunks (re-embed {len(indices_to_embed)} chunks) trong {elapsed}s."
        )
        return {
            "total_chunks": inserted,
            "re_embedded_chunks": len(indices_to_embed),
            "vocab_size": len(sparse.vocab),
            "elapsed_seconds": elapsed,
        }

    def save_and_sync_policy(self, filename: str, content: str, create_only: bool = False) -> Dict:
        """Lưu nội dung policy mới/cập nhật và đồng bộ vào Milvus (tự rollback file nếu Milvus lỗi)."""
        if not content or not content.strip():
            raise ValueError("Nội dung policy không được để trống.")

        filepath = self._resolve_policy_path(filename)
        with self._sync_lock:
            existed_before = filepath.exists()
            if create_only and existed_before:
                raise FileExistsError(f"Policy '{filepath.name}' đã tồn tại.")

            previous_content = filepath.read_text(encoding="utf-8") if existed_before else None
            filepath.write_text(content, encoding="utf-8")
            try:
                sync_info = self._sync_all_to_milvus(changed_filename=filepath.name)
            except Exception:
                # Hoàn tác file trên đĩa để tránh lệch trạng thái giữa filesystem và Vector DB
                if existed_before and previous_content is not None:
                    filepath.write_text(previous_content, encoding="utf-8")
                elif filepath.exists():
                    filepath.unlink()
                raise

        return {
            "filename": filepath.name,
            "title": self._extract_title(content, filepath.name),
            **sync_info,
        }

    def delete_and_sync_policy(self, filename: str) -> Dict:
        """Xóa file policy và đồng bộ lại Milvus + BM25 vocab (tự khôi phục file nếu Milvus lỗi)."""
        filepath = self._resolve_policy_path(filename)
        with self._sync_lock:
            if not filepath.exists():
                raise FileNotFoundError(f"Không tìm thấy policy '{filename}'.")
            previous_content = filepath.read_text(encoding="utf-8")
            filepath.unlink()
            try:
                sync_info = self._sync_all_to_milvus(changed_filename=None)
            except Exception:
                filepath.write_text(previous_content, encoding="utf-8")
                raise

        return {
            "deleted_filename": filepath.name,
            **sync_info,
        }
