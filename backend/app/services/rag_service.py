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
            temperature=0.0,
            max_completion_tokens=2048,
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

    def retrieve_chunks(self, query: str, top_k: int = 4) -> tuple[List[str], List[str], float]:
        """Truy vấn danh sách chunk riêng lẻ từ Milvus (Hybrid Dense + BM25 Sparse hoặc fallback an toàn)."""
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
            return [], [], 0.0

        if not hits:
            return [], [], 0.0

        context_parts: List[str] = []
        sources: List[str] = []

        for h in hits:
            content = h.get("content", "")
            if content:
                context_parts.append(content)
            src = h.get("source_file")
            if src and src not in sources:
                sources.append(src)

        return context_parts, sources, best_score

    def retrieve_context(self, query: str, top_k: int = 4) -> tuple[str, List[str], float]:
        """Truy vấn ngữ cảnh ghép chuỗi từ Milvus (tái sử dụng retrieve_chunks)."""
        context_parts, sources, best_score = self.retrieve_chunks(query, top_k=top_k)
        if not context_parts:
            return "", [], 0.0
        return "\n\n---\n\n".join(context_parts), sources, best_score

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

        # 1. Thu hồi tri thức từ Milvus + dữ liệu khách hàng & đơn hàng đã xác thực (chỉ đọc)
        context, sources, best_score = self.retrieve_context(message, top_k=4)
        db_context = self.ai_db_service.lookup_context_for_query(message, customer_email=customer_email)
        if db_context and "transactions_db" not in sources:
            sources.append("transactions_db")

        # 2. Xây dựng System Prompt với mục Thông tin khách hàng ưu tiên & Guardrails
        system_prompt = get_system_prompt(retrieved_context=context, customer_context=db_context)

        messages = [SystemMessage(content=system_prompt)]

        # 3. Chèn lịch sử hội thoại gần nhất (Sliding Window 6 tin gần nhất, tránh lặp tin nhắn hiện tại)
        if history:
            recent_history = list(history[-6:])
            if recent_history:
                last_item = recent_history[-1]
                last_role = last_item.get("sender") or last_item.get("role")
                last_text = (last_item.get("text") or last_item.get("content") or "").strip()
                if last_role == "user" and last_text == message.strip():
                    recent_history.pop()
            for h in recent_history:
                role = h.get("sender") or h.get("role")
                text = h.get("text") or h.get("content") or ""
                if not text:
                    continue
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
            "sources": sources if (context or db_context) else ["NovaSport CSKH"],
            "confidence": round(float(best_score), 4) if best_score else 0.0
        }, ensure_ascii=False)
