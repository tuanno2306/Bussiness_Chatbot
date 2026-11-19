import json
import logging
from typing import AsyncGenerator, Dict, Any, List
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from backend.app.core.config import settings
from backend.app.core.agent_prompt import get_system_prompt, HOTLINE
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.milvus_service import MilvusService

logger = logging.getLogger("uvicorn.error")

class RAGService:
    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.milvus_service = MilvusService()
        self.llm = ChatNVIDIA(
            model=settings.NVIDIA_MODEL,
            api_key=settings.NVIDIA_API_KEY,
            temperature=0.2,
            max_completion_tokens=4096,
            model_kwargs={"reasoning_effort": "low"},
        )

    def retrieve_context(self, query: str, top_k: int = 4) -> tuple[str, List[str], float]:
        """Truy vấn các đoạn văn bản tương đồng từ Milvus Docker"""
        q_vec = self.embedding_service.embed_query(query)
        hits = self.milvus_service.search_similar_chunks(q_vec, top_k=top_k)

        if not hits:
            return "", [], 0.0

        best_score = hits[0]["score"]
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
        history: List[Dict[str, str]] = None
    ) -> AsyncGenerator[str, None]:
        """
        Xử lý hội thoại RAG và stream từng token về Frontend qua Server-Sent Events (SSE).
        Định dạng sự kiện:
        - data: {"type": "token", "content": "..."}
        - data: {"type": "done", "sources": ["..."], "confidence": 0.85}
        """
        # 1. Thu hồi tri thức từ Milvus
        context, sources, best_score = self.retrieve_context(message, top_k=4)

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
