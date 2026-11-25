import json
import logging
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.app.services.rag_service import RAGService

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/chat", tags=["RAG Chatbot"])

# Khởi tạo một singleton RAGService để tái sử dụng kết nối Milvus & ChatNVIDIA
rag_service = RAGService()

class ChatStreamRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Nội dung tin nhắn khách hàng")
    history: Optional[List[Dict[str, Any]]] = Field(default=[], description="Lịch sử tin nhắn trước đó")
    customer_email: Optional[str] = Field(default=None, description="Email khách hàng đang đăng nhập (chỉ dùng tra cứu đơn hàng)")

@router.post(
    "/stream",
    summary="Chatbot Streaming SSE (Server-Sent Events) với Mistral Large 4 và Milvus",
    status_code=status.HTTP_200_OK
)
async def chat_stream(request: ChatStreamRequest):
    """
    Endpoint phản hồi hội thoại thời gian thực bằng kỹ thuật SSE:
    - Tìm kiếm ngữ cảnh từ kho tri thức Milvus Docker
    - Sinh câu trả lời qua Mistral Large 4 (NVIDIA NIM)
    - Trả về từng token dưới dạng data: {"type":"token", "content":"..."}\n\n
    """
    async def event_generator():
        try:
            async for chunk in rag_service.stream_chat(
                request.message,
                request.history,
                customer_email=request.customer_email,
            ):
                yield f"data: {chunk}\n\n"
        except Exception as e:
            logger.error(f"Lỗi SSE generator: {str(e)}")
            err_payload = json.dumps({
                "type": "token",
                "content": "\nDạ hệ thống đang có chút gián đoạn kết nối, Quý khách vui lòng thử lại sau giây lát ạ!"
            }, ensure_ascii=False)
            yield f"data: {err_payload}\n\n"
            done_payload = json.dumps({"type": "done", "sources": ["Hệ thống"], "confidence": 0.0})
            yield f"data: {done_payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@router.get("/stats", summary="Thống kê cơ sở dữ liệu Milvus")
def get_kb_stats():
    """Lấy số lượng vectors hiện có trong Milvus"""
    return rag_service.milvus_service.get_stats()
