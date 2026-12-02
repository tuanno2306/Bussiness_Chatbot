from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(raw_url: str) -> str:
    """Chuẩn hóa chuỗi kết nối PostgreSQL từ Cloud (Supabase/Render/Neon) cho SQLAlchemy + psycopg2."""
    url = (raw_url or "").strip()
    if not url:
        return ""
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]

    lowered = url.lower()
    if ("supabase.co" in lowered or "supabase.com" in lowered) and "sslmode=" not in lowered:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


class Settings(BaseSettings):
    APP_ENV: str = "development"
    APP_PORT: int = 8080
    DEBUG: bool | str = True

    # PostgreSQL Configuration (hỗ trợ trực tiếp DATABASE_URL cho Supabase/Cloud hoặc PG_* cho local/Docker)
    DATABASE_URL_ENV: str = Field(default="", validation_alias="DATABASE_URL")
    PG_HOST: str = "localhost"
    PG_PORT: int = 5433
    PG_USER: str = "finance_app"
    PG_PASSWORD: str = ""
    PG_DB: str = "RAG_Chatbot"
    
    # Email Configuration: ưu tiên Gmail API (OAuth2 qua HTTPS 443) -> Webhook / Brevo / Resend (HTTPS 443)
    # rồi mới fallback về SMTP (cho local / VPS / Render trả phí)
    GMAIL_CLIENT_ID: str = ""
    GMAIL_CLIENT_SECRET: str = ""
    GMAIL_REFRESH_TOKEN: str = ""
    GMAIL_SENDER_EMAIL: str = ""
    EMAIL_WEBHOOK_URL: str = ""
    EMAIL_WEBHOOK_SECRET: str = ""
    BREVO_API_KEY: str = ""
    RESEND_API_KEY: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_FROM_NAME: str = "Nova AI Assistant - NovaSport"
    SMTP_USE_TLS: bool = True
    OTP_EXPIRE_MINUTES: int = 5

    # CORS Origins
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:5173,http://localhost:3001,http://127.0.0.1:3000,http://127.0.0.1:5173"

    # JWT Authentication
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    # NVIDIA NIM LLM & Nemotron Embedding
    NVIDIA_API_KEY: str = ""
    NVIDIA_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    NVIDIA_EMBEDDING_MODEL: str = "nvidia/nemotron-3.5-embed-1b"

    # Google Gemini API (dùng cho Ragas Judge Evaluation)
    GEMINI_API_KEY: str = ""
    RAGAS_JUDGE_MODEL: str = "gemini-3.5-flash-lite"

    # Milvus Vector Database (hỗ trợ Zilliz Cloud qua MILVUS_URI + MILVUS_TOKEN hoặc local qua MILVUS_HOST:MILVUS_PORT)
    MILVUS_URI: str = ""
    MILVUS_TOKEN: str = ""
    MILVUS_HOST: str = "localhost"
    MILVUS_PORT: int = 19530
    MILVUS_COLLECTION_NAME: str = "novasport_knowledge"

    # Hybrid Search (Dense + BM25 Sparse)
    HYBRID_SEARCH_ENABLED: bool = True
    BM25_VOCAB_PATH: str = "backend/knowledge_base/bm25_vocab.json"
    HYBRID_CANDIDATE_K: int = 20
    HYBRID_RRF_K: int = 60

    # Rate Limiting (chống spam NVIDIA NIM & SMTP)
    CHAT_RATE_LIMIT_PER_MINUTE: int = 30
    OTP_RATE_LIMIT_PER_MINUTE: int = 5

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def DATABASE_URL(self) -> str:
        if self.DATABASE_URL_ENV and self.DATABASE_URL_ENV.strip():
            return normalize_database_url(self.DATABASE_URL_ENV)
        return f"postgresql+psycopg2://{self.PG_USER}:{self.PG_PASSWORD}@{self.PG_HOST}:{self.PG_PORT}/{self.PG_DB}"

@lru_cache()
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
