import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pymilvus import MilvusException

from backend.app.core.config import settings
from backend.app.services.knowledge_sync_service import KnowledgeSyncService
from backend.app.services.milvus_service import MilvusService
from backend.app.services.rag_service import RAGService


class TestMilvusResilience(unittest.TestCase):
    """Kiểm thử khả năng khởi tạo lazy, xử lý lỗi kết nối và rollback đồng bộ Milvus."""

    def test_milvus_service_init_does_not_connect_eagerly(self):
        """Khởi tạo MilvusService khi cổng Milvus không khả dụng không được crash ngay."""
        with patch.object(settings, "MILVUS_HOST", "127.0.0.1"), patch.object(
            settings, "MILVUS_PORT", 19599
        ):
            service = MilvusService()
            stats = service.get_stats()
            self.assertFalse(stats["exists"])
            self.assertEqual(stats["count"], 0)
            self.assertFalse(stats.get("connected", True))

    def test_rag_service_init_and_retrieve_when_milvus_down(self):
        """RAGService khởi tạo và retrieve_context fallback an toàn khi Milvus offline."""
        with patch.object(settings, "MILVUS_HOST", "127.0.0.1"), patch.object(
            settings, "MILVUS_PORT", 19599
        ):
            rag = RAGService()
            with patch.object(rag.embedding_service, "embed_query", return_value=[0.1, 0.2]):
                ctx, srcs, score = rag.retrieve_context("chính sách đổi hàng", top_k=2)
            self.assertEqual(ctx, "")
            self.assertEqual(srcs, [])
            self.assertEqual(score, 0.0)

    def test_truncate_utf8_respects_multibyte_boundaries(self):
        """Cắt chuỗi tiếng Việt theo giới hạn byte UTF-8 không làm vỡ ký tự."""
        text = "Chính sách bảo hành sản phẩm thể thao NovaSport Việt Nam"
        truncated = MilvusService._truncate_utf8(text, 20)
        self.assertLessEqual(len(truncated.encode("utf-8")), 20)
        self.assertTrue(text.startswith(truncated))

    def test_knowledge_sync_rolls_back_file_when_milvus_fails(self):
        """Nếu đồng bộ Milvus thất bại, file policy tạo mới trên đĩa phải được hoàn tác."""
        with tempfile.TemporaryDirectory() as tmpdir:
            sync = KnowledgeSyncService(kb_dir=tmpdir)
            target = Path(tmpdir) / "07_test_rollback.md"
            with patch.object(sync, "_sync_all_to_milvus", side_effect=RuntimeError("Milvus down")):
                with self.assertRaises(RuntimeError):
                    sync.save_and_sync_policy(
                        "07_test_rollback.md",
                        "# 07. Test\n\n## Mục 1\nNội dung kiểm thử rollback.",
                        create_only=True,
                    )
            self.assertFalse(target.exists())

    def test_knowledge_sync_rolls_back_update_and_delete_when_milvus_fails(self):
        """Nếu cập nhật hoặc xóa policy mà Milvus lỗi, nội dung file cũ phải được khôi phục."""
        with tempfile.TemporaryDirectory() as tmpdir:
            sync = KnowledgeSyncService(kb_dir=tmpdir)
            target = Path(tmpdir) / "07_test_policy.md"
            original = "# 07. Original\n\n## Mục 1\nNội dung gốc."
            target.write_text(original, encoding="utf-8")

            with patch.object(sync, "_sync_all_to_milvus", side_effect=RuntimeError("Milvus down")):
                with self.assertRaises(RuntimeError):
                    sync.save_and_sync_policy(
                        "07_test_policy.md",
                        "# 07. Updated\n\n## Mục 1\nNội dung mới.",
                        create_only=False,
                    )
                self.assertEqual(target.read_text(encoding="utf-8"), original)

                with self.assertRaises(RuntimeError):
                    sync.delete_and_sync_policy("07_test_policy.md")
                self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_milvus_service_retries_once_after_recoverable_error(self):
        """Nếu lần gọi đầu gặp MilvusException kết nối, service phải reset client và thử lại."""
        failing_client = MagicMock()
        failing_client.has_collection.side_effect = MilvusException(code=2, message="server unavailable")

        healthy_client = MagicMock()
        healthy_client.has_collection.return_value = True
        healthy_client.get_load_state.return_value = {"state": "Loaded"}
        healthy_client.query.return_value = [{"count(*)": 37}]

        service = MilvusService()
        with patch("backend.app.services.milvus_service.MilvusClient", side_effect=[failing_client, healthy_client]):
            stats = service.get_stats()

        self.assertTrue(stats["exists"])
        self.assertTrue(stats["connected"])
        self.assertEqual(stats["count"], 37)
        failing_client.close.assert_called_once()

    def test_insert_chunks_truncates_oversized_varchar_fields(self):
        """insert_chunks phải cắt an toàn các trường VARCHAR theo giới hạn byte UTF-8 của schema."""
        mock_client = MagicMock()
        mock_client.describe_collection.return_value = {
            "fields": [
                {"name": "content", "params": {"max_length": 65535}},
                {"name": "title", "params": {"max_length": 30}},
                {"name": "source_file", "params": {"max_length": 20}},
                {"name": "category", "params": {"max_length": 10}},
                {"name": "doc_id", "params": {"max_length": 30}},
            ]
        }

        service = MilvusService()
        service._client = mock_client
        chunks = [
            {
                "content": "Nội dung chính sách mẫu",
                "title": "Tiêu đề tiếng Việt rất dài vượt quá ba mươi bytes",
                "source_file": "07_ten_file_chinh_sach_rat_dai.md",
                "category": "category_rat_dai",
                "doc_id": "07_ten_file.md#Tiêu đề tiếng Việt dài",
            }
        ]
        inserted = service.insert_chunks(chunks, [[0.1, 0.2]], sparse_vectors=[{1: 0.5}])

        self.assertEqual(inserted, 1)
        row = mock_client.insert.call_args.kwargs["data"][0]
        self.assertLessEqual(len(row["title"].encode("utf-8")), 30)
        self.assertLessEqual(len(row["source_file"].encode("utf-8")), 20)
        self.assertLessEqual(len(row["category"].encode("utf-8")), 10)
        self.assertLessEqual(len(row["doc_id"].encode("utf-8")), 30)

    def test_milvus_service_supports_zilliz_cloud_uri_and_token(self):
        """Khi cấu hình MILVUS_URI + MILVUS_TOKEN (Zilliz Cloud), MilvusClient phải nhận đủ uri, token và timeout 15s."""
        mock_client = MagicMock()
        mock_client.has_collection.return_value = True
        mock_client.get_load_state.return_value = {"state": "Loaded"}
        mock_client.query.return_value = [{"count(*)": 37}]

        cloud_uri = "https://in03-demo.serverless.gcp-us-west1.cloud.zilliz.com"
        with patch.object(settings, "MILVUS_URI", cloud_uri), patch.object(
            settings, "MILVUS_TOKEN", "zilliz-secret-token"
        ), patch("backend.app.services.milvus_service.MilvusClient", return_value=mock_client) as mock_cls:
            service = MilvusService()
            stats = service.get_stats()

        self.assertEqual(service.uri, cloud_uri)
        self.assertEqual(service.timeout, 15.0)
        self.assertTrue(stats["connected"])
        mock_cls.assert_called_once_with(uri=cloud_uri, token="zilliz-secret-token", timeout=15.0)

    def test_normalize_database_url_for_supabase_and_cloud_postgres(self):
        """Chuẩn hóa postgres:// -> postgresql+psycopg2:// và tự gắn sslmode=require cho Supabase."""
        from backend.app.core.config import normalize_database_url

        supa_raw = "postgres://postgres.abc:pass123@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
        self.assertEqual(
            normalize_database_url(supa_raw),
            "postgresql+psycopg2://postgres.abc:pass123@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require",
        )

        supa_with_param = "postgresql://postgres.abc:pass123@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?connect_timeout=10"
        self.assertEqual(
            normalize_database_url(supa_with_param),
            "postgresql+psycopg2://postgres.abc:pass123@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?connect_timeout=10&sslmode=require",
        )

        local_raw = "postgresql://finance_app:secret@localhost:5433/RAG_Chatbot"
        self.assertEqual(
            normalize_database_url(local_raw),
            "postgresql+psycopg2://finance_app:secret@localhost:5433/RAG_Chatbot",
        )


if __name__ == "__main__":
    unittest.main()

