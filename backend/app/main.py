from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from backend.app.core.config import settings
from backend.app.core.database import Base, engine
from backend.app.api.router import api_router
from backend.app.api.v1.ws import ws_router
import backend.app.models.db  # noqa: F401 - ensure all ORM models are registered before create_all

Base.metadata.create_all(bind=engine)
with engine.begin() as conn:
    conn.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS target_manager_email VARCHAR(255);"))
    conn.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS target_manager_name VARCHAR(100);"))
    conn.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS escalated_by_name VARCHAR(100);"))
    conn.execute(text("ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS feedback VARCHAR(20);"))

app = FastAPI(
    title="Nova AI Assistant Enterprise API",
    description="Backend API cho Hệ thống CSKH AI & RAG Doanh Nghiệp NovaSport",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Cấu hình CORS để frontend React có thể gọi API không bị chặn
origins = [origin.strip() for origin in settings.ALLOWED_ORIGINS.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Đăng ký các router
app.include_router(api_router)
app.include_router(ws_router)

@app.get("/", tags=["Health Check"])
def root():
    return {
        "status": "online",
        "service": "Nova AI Assistant Backend API",
        "brand": "NovaSport",
        "version": "1.0.0",
        "docs": "/docs"
    }

@app.get("/health", tags=["Health Check"])
def health_check():
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    from backend.app.api.v1.chat import rag_service

    milvus_stats = rag_service.milvus_service.get_stats()
    milvus_ok = bool(milvus_stats.get("connected", False))
    overall = "healthy" if (db_ok and milvus_ok) else "degraded"
    return {
        "status": overall,
        "database": {"connected": db_ok},
        "milvus": {
            "connected": milvus_ok,
            "exists": bool(milvus_stats.get("exists", False)),
            "count": int(milvus_stats.get("count", 0) or 0),
        },
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=settings.APP_PORT, reload=True)
