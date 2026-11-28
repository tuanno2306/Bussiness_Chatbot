import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.app.core.auth_deps import require_roles
from backend.app.core.database import get_db
from backend.app.models.db import Employee, Transaction, User
from backend.app.models.schemas import TransactionCreateRequest, TransactionResponse

router = APIRouter(
    prefix="/admin/transactions",
    tags=["Admin Sales & Demo Transactions"],
    dependencies=[Depends(require_roles("admin"))],
)

_DEMO_PRODUCTS = [
    ("Áo Đấu NovaPro DryFit 2026", "NV-AO-DRY-01", 349000, ["S", "M", "L", "XL"]),
    ("Quần Short Chạy Bộ AeroLite", "NV-QN-AERO-02", 259000, ["M", "L", "XL"]),
    ("Giày Chạy Bộ NovaStride Carbon", "NV-GY-STRD-03", 1490000, ["39", "40", "41", "42", "43"]),
    ("Bộ Đồ Tập Gym Compression Pro", "NV-BO-COMP-04", 520000, ["M", "L", "XL"]),
    ("Áo Khoác Gió Chống Nước NovaWind", "NV-AK-WIND-05", 690000, ["M", "L", "XL"]),
    ("Tất Thể Thao Kháng Khuẩn (Set 3 đôi)", "NV-PK-SOCK-06", 129000, ["FreeSize"]),
]

_DEMO_CUSTOMERS = [
    ("Nguyễn Văn An", "nguyenvanan@gmail.com"),
    ("Trần Thị Minh Thư", "minhthu.tran@gmail.com"),
    ("Lê Hoàng Nam", "hoangnam.le@gmail.com"),
    ("Phạm Gia Bảo", "giabao.pham@gmail.com"),
    ("Vũ Khánh Linh", "khanhlinh.vu@gmail.com"),
]

_PAYMENT_METHODS = ["VNPay", "MoMo", "Chuyển khoản", "COD"]
_STATUSES = ["completed", "completed", "completed", "shipping", "paid", "returned", "cancelled"]


def generate_demo_transactions(db: Session, count: int = 10) -> List[Transaction]:
    """Sinh N giao dịch mua bán ảo (demo) gắn với khách hàng và nhân viên hiện có."""
    users = db.query(User).all()
    employees = db.query(Employee).all()
    created: List[Transaction] = []

    for _ in range(count):
        product_name, sku, unit_price, sizes = random.choice(_DEMO_PRODUCTS)
        qty = random.randint(1, 3)
        total_amount = unit_price * qty

        if users and random.random() < 0.7:
            u = random.choice(users)
            user_id = u.id
            cust_name = u.full_name or u.email.split("@")[0]
            cust_email = u.email
        else:
            cust_name, cust_email = random.choice(_DEMO_CUSTOMERS)
            user_id = None

        emp = random.choice(employees) if employees else None
        order_code = f"DH-{random.randint(100000, 999999)}"
        while db.query(Transaction).filter(Transaction.order_code == order_code).first():
            order_code = f"DH-{random.randint(100000, 999999)}"

        tx = Transaction(
            order_code=order_code,
            user_id=user_id,
            customer_name=cust_name,
            customer_email=cust_email,
            product_name=product_name,
            product_sku=sku,
            size=random.choice(sizes),
            quantity=qty,
            unit_price=unit_price,
            total_amount=total_amount,
            payment_method=random.choice(_PAYMENT_METHODS),
            status=random.choice(_STATUSES),
            handled_by_id=emp.id if emp else None,
            created_at=datetime.now(timezone.utc) - timedelta(hours=random.randint(1, 360)),
        )
        db.add(tx)
        created.append(tx)

    db.commit()
    for tx in created:
        db.refresh(tx)
    return created


@router.get("", summary="Danh sách giao dịch mua bán và thống kê doanh thu")
def list_transactions(
    status_filter: Optional[str] = Query(None, alias="status"),
    q: Optional[str] = Query(None, description="Tìm kiếm theo mã đơn, tên/email khách hàng, sản phẩm hoặc thanh toán"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(Transaction)
    if status_filter and status_filter != "all":
        query = query.filter(Transaction.status == status_filter)
    if q and q.strip():
        clean_q = q.strip()
        code_q = clean_q.lstrip("#")
        pattern = f"%{clean_q}%"
        code_pattern = f"%{code_q}%"
        query = query.filter(
            or_(
                Transaction.order_code.ilike(code_pattern),
                Transaction.customer_name.ilike(pattern),
                Transaction.customer_email.ilike(pattern),
                Transaction.product_name.ilike(pattern),
                Transaction.product_sku.ilike(pattern),
                Transaction.payment_method.ilike(pattern),
                Transaction.status.ilike(pattern),
            )
        )

    items = query.order_by(Transaction.created_at.desc()).limit(limit).all()
    all_txs = db.query(Transaction).all()

    total_revenue = sum(
        float(t.total_amount) for t in all_txs if t.status in ("completed", "paid", "shipping")
    )
    completed_count = sum(1 for t in all_txs if t.status == "completed")
    returned_count = sum(1 for t in all_txs if t.status == "returned")

    return {
        "summary": {
            "total_orders": len(all_txs),
            "completed_orders": completed_count,
            "returned_orders": returned_count,
            "total_revenue": total_revenue,
        },
        "transactions": [TransactionResponse.model_validate(t) for t in items],
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Tạo một giao dịch mua bán mới")
def create_transaction(request: TransactionCreateRequest, db: Session = Depends(get_db)):
    order_code = f"DH-{random.randint(100000, 999999)}"
    tx = Transaction(
        order_code=order_code,
        customer_name=request.customer_name.strip(),
        customer_email=request.customer_email.strip() if request.customer_email else None,
        product_name=request.product_name.strip(),
        product_sku=request.product_sku,
        size=request.size,
        quantity=request.quantity,
        unit_price=request.unit_price,
        total_amount=request.unit_price * request.quantity,
        payment_method=request.payment_method,
        status=request.status,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return {"success": True, "transaction": TransactionResponse.model_validate(tx)}


@router.post("/seed-demo", summary="Sinh nhanh giao dịch mua bán ảo (Demo)")
def seed_demo_transactions(count: int = Query(5, ge=1, le=50), db: Session = Depends(get_db)):
    created = generate_demo_transactions(db, count=count)
    return {
        "success": True,
        "message": f"Đã tạo thêm {len(created)} giao dịch mua bán ảo phục vụ demo!",
        "created_count": len(created),
    }
