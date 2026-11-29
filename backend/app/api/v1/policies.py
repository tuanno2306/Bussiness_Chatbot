import logging
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from backend.app.api.v1.chat import rag_service
from backend.app.core.auth_deps import require_roles
from backend.app.services.knowledge_sync_service import KnowledgeSyncService

logger = logging.getLogger("uvicorn.error")
router = APIRouter(
    prefix="/admin/policies",
    tags=["Manager Knowledge & Policy"],
    dependencies=[Depends(require_roles("admin"))],
)

sync_service = KnowledgeSyncService()


class PolicyCreateRequest(BaseModel):
    filename: str = Field(..., min_length=4, max_length=100, description="Tên file .md (VD: 07_chinh_sach_bao_hanh.md)")
    content: str = Field(..., min_length=10, description="Nội dung Markdown của Policy")


class PolicyUpdateRequest(BaseModel):
    content: str = Field(..., min_length=10, description="Nội dung Markdown mới của Policy")


class PolicyPreviewRequest(BaseModel):
    filename: str = Field(..., min_length=4, max_length=100)
    content: str = Field(..., description="Nội dung Markdown cần xem trước chunks")


@router.get("", summary="Danh sách các file Policy và trạng thái Vector DB")
def list_policies():
    policies = sync_service.list_policies()
    stats = rag_service.milvus_service.get_stats()
    return {
        "policies": policies,
        "vector_db": {
            "collection": stats.get("name", "novasport_knowledge"),
            "exists": stats.get("exists", False),
            "connected": stats.get("connected", False),
            "count": stats.get("count", 0),
            "sparse_vocab_size": len(rag_service.sparse_service.vocab),
            "hybrid_ready": rag_service.sparse_service.is_ready,
        },
    }


@router.get("/{filename}", summary="Đọc nội dung chi tiết và các chunks của một Policy")
def get_policy(filename: str):
    try:
        return sync_service.get_policy(filename)
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/preview", summary="Xem trước các chunks sẽ được tạo từ nội dung Markdown")
def preview_policy_chunks(request: PolicyPreviewRequest):
    try:
        chunks = sync_service.preview_chunks(request.filename, request.content)
        return {"chunk_count": len(chunks), "chunks": chunks}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("", status_code=status.HTTP_201_CREATED, summary="Tạo mới Policy và đồng bộ vào Milvus")
def create_policy(request: PolicyCreateRequest):
    try:
        result = sync_service.save_and_sync_policy(request.filename, request.content, create_only=True)
        rag_service.reload_sparse_vocab()
        return {"success": True, "message": f"Đã tạo và đồng bộ '{result['filename']}' vào Vector DB!", **result}
    except FileExistsError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Lỗi tạo policy: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi đồng bộ Vector DB: {e}")


@router.put("/{filename}", summary="Cập nhật Policy và đồng bộ vào Milvus + Hot-reload RAG")
def update_policy(filename: str, request: PolicyUpdateRequest):
    try:
        result = sync_service.save_and_sync_policy(filename, request.content, create_only=False)
        rag_service.reload_sparse_vocab()
        return {"success": True, "message": f"Đã cập nhật và đồng bộ '{result['filename']}' vào Vector DB!", **result}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Lỗi cập nhật policy '{filename}': {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi đồng bộ Vector DB: {e}")


@router.delete("/{filename}", summary="Xóa Policy và đồng bộ lại Vector DB")
def delete_policy(filename: str):
    try:
        result = sync_service.delete_and_sync_policy(filename)
        rag_service.reload_sparse_vocab()
        return {"success": True, "message": f"Đã xóa '{filename}' và đồng bộ lại Vector DB!", **result}
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Lỗi xóa policy '{filename}': {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi đồng bộ Vector DB: {e}")
