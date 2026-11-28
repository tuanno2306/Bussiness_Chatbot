from fastapi import APIRouter
from backend.app.api.v1.auth import router as auth_router
from backend.app.api.v1.admin import router as admin_router
from backend.app.api.v1.analytics import router as analytics_router
from backend.app.api.v1.chat import router as chat_router
from backend.app.api.v1.policies import router as policies_router
from backend.app.api.v1.transactions import router as transactions_router
from backend.app.api.v1.conversations import customer_router as conversations_router
from backend.app.api.v1.conversations import admin_router as admin_conversations_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(admin_router)
api_router.include_router(analytics_router)
api_router.include_router(chat_router)
api_router.include_router(policies_router)
api_router.include_router(transactions_router)
api_router.include_router(conversations_router)
api_router.include_router(admin_conversations_router)
