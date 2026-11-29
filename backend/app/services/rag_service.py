import json
import logging
from typing import AsyncGenerator, Dict, Any, List, Optional
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from backend.app.core.config import settings
from backend.app.core.agent_prompt import get_system_prompt, HOTLINE
from backend.app.services.ai_db_service import AIDataAccessService
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.milvus_service import MilvusService
from backend.app.services.security_guardrail import SecurityGuardrail
from backend.app.services.sparse_service import SparseService

logger = logging.getLogger("uvicorn.error")

class RAGService:
    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.milvus_service = MilvusService()
        self.sparse_service = SparseService()
        self.ai_db_service = AIDataAccessService()
        if settings.HYBRID_SEARCH_ENABLED:
            self.sparse_service.load(settings.BM25_VOCAB_PATH)
        self.llm = ChatNVIDIA(
            model=settings.NVIDIA_MODEL,
            api_key=settings.NVIDIA_API_KEY,
            temperature=0.2,
            max_completion_tokens=4096,
            model_kwargs={"chat_template_kwargs": {"enable_thinking": False}},
        )

    def reload_sparse_vocab(self) -> bool:
        """Nạp lại BM25 vocab mới nhất vào bộ nhớ mà không cần restart server"""
        if not settings.HYBRID_SEARCH_ENABLED:
            return False
        new_sparse = SparseService()
        loaded = new_sparse.load(settings.BM25_VOCAB_PATH)
        if loaded:
            self.sparse_service = new_sparse
        return loaded

    def retrieve_context(self, query: str, top_k: int = 4) -> tuple[str, List[str], float]:
        """Truy vấn ngữ cảnh từ Milvus (Hybrid Dense + BM25 Sparse hoặc fallback an toàn khi Milvus offline)"""
        try:
            q_vec = self.embedding_service.embed_query(query)
            use_hybrid = settings.HYBRID_SEARCH_ENABLED and self.sparse_service.is_ready
            q_sparse = self.sparse_service.encode_query(query) if use_hybrid else {}

            if use_hybrid and q_sparse:
                hits = self.milvus_service.hybrid_search(
                    dense_vector=q_vec,
                    sparse_vector=q_sparse,
                    top_k=top_k,
                    candidate_k=settings.HYBRID_CANDIDATE_K,
                    rrf_k=settings.HYBRID_RRF_K
                )
                max_rrf = 2.0 / (settings.HYBRID_RRF_K + 1)
                raw_score = hits[0]["score"] if hits else 0.0
                best_score = min(1.0, raw_score / max_rrf) if raw_score else 0.0
            else:
                hits = self.milvus_service.search_similar_chunks(q_vec, top_k=top_k)
                best_score = hits[0]["score"] if hits else 0.0
        except Exception as exc:
            logger.warning(f"[RAG] Không thể truy xuất ngữ cảnh từ Milvus/Embedding, fallback rỗng: {exc}")
            return "", [], 0.0

        if not hits:
            return "", [], 0.0

        context_parts = []
        sources = []

        for h in hits:
            context_parts.append(h["content"])
            if h["source_file"] and h["source_file"] not in sources:
                sources.append(h["source_file"])

        full_context = "\n\n---\n\n".join(context_parts)
        return full_context, sources, best_score

    async def stream_chat(
        self, 
        message: str, 
        history: List[Dict[str, str]] = None,
        customer_email: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        """
        Xử lý hội thoại RAG và stream từng token về Frontend qua Server-Sent Events (SSE).
        Có lớp kiểm soát bảo mật đầu vào (Anti-Prompt Injection & chặn truy vấn lương/nội bộ).
        """
        # 0. Kiểm tra bảo mật đầu vào trước khi gọi RAG/LLM
        is_blocked, refusal_msg = SecurityGuardrail.check_input(message)
        if is_blocked and refusal_msg:
            logger.warning("[Guardrail] Đã chặn câu hỏi vi phạm bảo mật/phân quyền.")
            yield json.dumps({"type": "token", "content": refusal_msg}, ensure_ascii=False)
            yield json.dumps({
                "type": "done",
                "sources": ["NovaSport Security Guardrail"],
                "confidence": 1.0
            }, ensure_ascii=False)
            return

        # 1. Thu hồi tri thức từ Milvus + dữ liệu đơn hàng chỉ đọc (users & transactions)
        context, sources, best_score = self.retrieve_context(message, top_k=4)
        db_context = self.ai_db_service.lookup_context_for_query(message, customer_email=customer_email)
        if db_context:
            context = f"{context}\n\n---\n\n[THÔNG TIN ĐƠN HÀNG TỪ HỆ THỐNG (CHỈ ĐỌC)]\n{db_context}".strip()
            if "transactions_db" not in sources:
                sources.append("transactions_db")

        # 2. Xây dựng System Prompt với Guardrails
        system_prompt = get_system_prompt(retrieved_context=context)

        messages = [SystemMessage(content=system_prompt)]

        # 3. Chèn lịch sử hội thoại gần nhất (Sliding Window 6 tin gần nhất)
        if history:
            for h in history[-6:]:
                role = h.get("sender") or h.get("role")
                text = h.get("text") or h.get("content") or ""
                if role == "user":
                    messages.append(HumanMessage(content=text))
                elif role in ("bot", "assistant"):
                    messages.append(AIMessage(content=text))

        messages.append(HumanMessage(content=message))

        # 4. Stream phản hồi từ mô hình Mistral Large 4 (NVIDIA NIM)
        full_reply = ""
        try:
            # LangChain ChatNVIDIA hỗ trợ astream
            async for chunk in self.llm.astream(messages):
                token = chunk.content
                if isinstance(token, str) and token:
                    full_reply += token
                    yield json.dumps({"type": "token", "content": token}, ensure_ascii=False)
                elif isinstance(token, list):
                    # Một số response có thể ở dạng list parts
                    for part in token:
                        if isinstance(part, dict) and "text" in part:
                            full_reply += part["text"]
                            yield json.dumps({"type": "token", "content": part["text"]}, ensure_ascii=False)

        except Exception as e:
            logger.error(f"Lỗi khi gọi Mistral Large 4: {str(e)}")
            fallback_text = (
                f"\nDạ xin lỗi Quý khách, hệ thống AI đang bảo trì kết nối. "
                f"Quý khách vui lòng liên hệ Hotline {HOTLINE} để được chuyên viên hỗ trợ ngay ạ."
            )
            yield json.dumps({"type": "token", "content": fallback_text}, ensure_ascii=False)

        # 5. Gửi sự kiện hoàn tất kèm nguồn trích dẫn
        yield json.dumps({
            "type": "done",
            "sources": sources if context else ["NovaSport CSKH"],
            "confidence": round(float(best_score), 4) if best_score else 0.0
        }, ensure_ascii=False)
