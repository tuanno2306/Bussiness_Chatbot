from datetime import datetime, timezone
from typing import Dict, List

from fastapi import APIRouter, Depends, Query
from sqlalchemy import exists, or_
from sqlalchemy.orm import Session

from backend.app.core.auth_deps import PrincipalType, require_roles
from backend.app.core.database import get_db
from backend.app.models.db import ChatMessage, Conversation, Employee, Transaction, User
from backend.app.services.knowledge_sync_service import KnowledgeSyncService

router = APIRouter(
    prefix="/admin",
    tags=["Admin Dashboard Analytics & Search"],
    dependencies=[Depends(require_roles("admin", "agent"))],
)


@router.get("/analytics/overview", summary="Thống kê KPI thực tế cho Dashboard quản trị")
def get_analytics_overview(db: Session = Depends(get_db)) -> Dict:
    """Tổng hợp số liệu hội thoại, tỷ lệ AI tự xử lý, CSAT và nhân sự trực tiếp từ PostgreSQL."""
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    total_conversations = db.query(Conversation).count()
    conversations_today = (
        db.query(Conversation)
        .filter(
            or_(
                Conversation.updated_at >= today_start,
                Conversation.created_at >= today_start,
            )
        )
        .count()
    )

    human_msg_exists = exists().where(
        ChatMessage.conversation_id == Conversation.id,
        ChatMessage.sender.in_(["agent", "manager"]),
    )
    ai_resolved_count = (
        db.query(Conversation)
        .filter(
            Conversation.status.in_(["bot_handling", "resolved"]),
            Conversation.escalation_target.is_(None),
            ~human_msg_exists,
        )
        .count()
    )
    ai_resolved_rate = round((ai_resolved_count / total_conversations) * 100, 1) if total_conversations > 0 else 0.0

    helpful_count = (
        db.query(ChatMessage)
        .filter(ChatMessage.sender == "bot", ChatMessage.feedback == "helpful")
        .count()
    )
    unhelpful_count = (
        db.query(ChatMessage)
        .filter(ChatMessage.sender == "bot", ChatMessage.feedback == "unhelpful")
        .count()
    )
    feedback_count = helpful_count + unhelpful_count
    satisfaction_rate = round((helpful_count / feedback_count) * 100, 1) if feedback_count > 0 else None

    active_staff_count = db.query(Employee).filter(Employee.is_active.is_(True)).count()
    total_staff_count = db.query(Employee).count()
    pending_escalations = (
        db.query(Conversation)
        .filter(Conversation.status.in_(["escalated_staff", "escalated_manager"]))
        .count()
    )

    return {
        "conversations_today": conversations_today,
        "total_conversations": total_conversations,
        "ai_resolved_count": ai_resolved_count,
        "ai_resolved_rate": ai_resolved_rate,
        "helpful_count": helpful_count,
        "unhelpful_count": unhelpful_count,
        "feedback_count": feedback_count,
        "satisfaction_rate": satisfaction_rate,
        "active_staff_count": active_staff_count,
        "total_staff_count": total_staff_count,
        "pending_escalations": pending_escalations,
    }


@router.get("/search", summary="Tìm kiếm nhanh tổng hợp (Ctrl+K) cho Dashboard")
def global_dashboard_search(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
    principal: PrincipalType = Depends(require_roles("admin", "agent")),
) -> Dict:
    """Tìm kiếm nhanh khách hàng/nhân sự, đơn hàng, file policy và phiên hội thoại theo phân quyền."""
    clean_q = q.strip()
    pattern = f"%{clean_q}%"
    code_pattern = f"%{clean_q.lstrip('#')}%"
    lowered = clean_q.lower()

    # 1. Hội thoại (Admin chỉ tìm trong các ca được chuyển lên cho mình)
    conv_query = db.query(Conversation).filter(
        or_(
            Conversation.title.ilike(pattern),
            Conversation.customer_name.ilike(pattern),
            Conversation.customer_email.ilike(pattern),
            Conversation.escalation_reason.ilike(pattern),
        )
    )
    if principal.role == "admin":
        clean_mgr = principal.email.strip().lower()
        conv_query = conv_query.filter(
            or_(
                Conversation.escalation_target == "manager",
                Conversation.status == "escalated_manager",
            )
        ).filter(
            or_(
                Conversation.target_manager_email == clean_mgr,
                Conversation.target_manager_email.is_(None),
            )
        )
    convs = conv_query.order_by(Conversation.updated_at.desc()).limit(limit).all()

    # 2. Khách hàng / Nhân viên
    people: List[Dict] = []
    users = (
        db.query(User)
        .filter(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.phone_number.ilike(pattern),
            )
        )
        .limit(limit)
        .all()
    )
    for u in users:
        people.append({
            "id": str(u.id),
            "name": u.full_name or u.email,
            "email": u.email,
            "role": "customer",
        })

    if principal.role == "admin":
        employees = (
            db.query(Employee)
            .filter(
                or_(
                    Employee.full_name.ilike(pattern),
                    Employee.email.ilike(pattern),
                    Employee.phone_number.ilike(pattern),
                )
            )
            .limit(limit)
            .all()
        )
        for emp in employees:
            people.append({
                "id": str(emp.id),
                "name": emp.full_name or emp.email,
                "email": emp.email,
                "role": "agent",
            })

    # 3. Đơn hàng / Giao dịch (chỉ Admin có quyền xem danh sách giao dịch toàn hệ thống)
    transactions: List[Dict] = []
    if principal.role == "admin":
        tx_rows = (
            db.query(Transaction)
            .filter(
                or_(
                    Transaction.order_code.ilike(code_pattern),
                    Transaction.customer_name.ilike(pattern),
                    Transaction.customer_email.ilike(pattern),
                    Transaction.product_name.ilike(pattern),
                    Transaction.product_sku.ilike(pattern),
                )
            )
            .order_by(Transaction.created_at.desc())
            .limit(limit)
            .all()
        )
        transactions = [
            {
                "id": str(tx.id),
                "order_code": tx.order_code,
                "customer_name": tx.customer_name,
                "product_name": tx.product_name,
                "total_amount": float(tx.total_amount),
                "status": tx.status,
            }
            for tx in tx_rows
        ]

    # 4. File Policy / Tri thức
    policies: List[Dict] = []
    if principal.role == "admin":
        all_policies = KnowledgeSyncService().list_policies()
        for pol in all_policies:
            if (
                lowered in pol["filename"].lower()
                or lowered in pol["title"].lower()
                or lowered in pol["category"].lower()
            ):
                policies.append({
                    "filename": pol["filename"],
                    "title": pol["title"],
                    "category": pol["category"],
                    "chunk_count": pol["chunk_count"],
                })
                if len(policies) >= limit:
                    break

    return {
        "query": clean_q,
        "conversations": [
            {
                "id": str(c.id),
                "customer_name": c.customer_name,
                "customer_email": c.customer_email,
                "title": c.title,
                "status": c.status,
            }
            for c in convs
        ],
        "people": people[:limit],
        "transactions": transactions,
        "policies": policies,
    }
