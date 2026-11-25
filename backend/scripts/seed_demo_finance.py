import logging
from sqlalchemy import text

from backend.app.core.database import Base, SessionLocal, engine
from backend.app.core.security import hash_password
from backend.app.models.db import Employee, Manager, Transaction
from backend.app.api.v1.transactions import generate_demo_transactions

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("seed_finance")


def run_migration_and_seed():
    logger.info("=== CẬP NHẬT SCHEMA LƯƠNG & TẠO DỮ LIỆU GIAO DỊCH DEMO ===")

    # 1. Migration an toàn thêm cột salary cho managers & employees
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE managers ADD COLUMN IF NOT EXISTS salary NUMERIC(14, 0) NOT NULL DEFAULT 0;"))
        conn.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS salary NUMERIC(14, 0) NOT NULL DEFAULT 0;"))
    logger.info("-> Đã đảm bảo cột 'salary' tồn tại trên bảng managers & employees.")

    # 2. Tạo bảng transactions nếu chưa có
    Base.metadata.create_all(bind=engine)
    logger.info("-> Đã đảm bảo bảng 'transactions' tồn tại.")

    db = SessionLocal()
    try:
        # 3. Cập nhật lương mẫu cho Manager
        managers = db.query(Manager).all()
        for m in managers:
            if not m.salary or float(m.salary) == 0:
                m.salary = 40000000
        db.commit()
        logger.info(f"-> Đã cập nhật lương cho {len(managers)} Manager(s).")

        # 4. Tạo nhân viên demo nếu chưa có, và gán lương mẫu
        employees = db.query(Employee).all()
        if not employees:
            demo_staff = [
                ("tuvan1@novasport.vn", "Nguyễn Minh Quân", "0901234561", 15000000),
                ("tuvan2@novasport.vn", "Lê Thảo Vy", "0901234562", 14000000),
            ]
            for email, name, phone, sal in demo_staff:
                db.add(Employee(
                    email=email,
                    hashed_password=hash_password("123456"),
                    full_name=name,
                    phone_number=phone,
                    salary=sal,
                    is_active=True,
                ))
            db.commit()
            employees = db.query(Employee).all()
            logger.info("-> Đã tạo 2 nhân viên tư vấn demo kèm mức lương.")
        else:
            for idx, e in enumerate(employees):
                if not e.salary or float(e.salary) == 0:
                    e.salary = 14000000 + (idx * 1500000)
            db.commit()
            logger.info(f"-> Đã cập nhật lương cho {len(employees)} Employee(s).")

        # 5. Sinh 15 giao dịch mua bán ảo nếu bảng transactions đang ít dữ liệu
        existing_tx = db.query(Transaction).count()
        if existing_tx < 5:
            created = generate_demo_transactions(db, count=15)
            logger.info(f"-> Đã sinh {len(created)} giao dịch mua bán ảo vào bảng 'transactions'.")
        else:
            logger.info(f"-> Bảng 'transactions' đã có {existing_tx} giao dịch, bỏ qua seed thêm.")
    finally:
        db.close()

    logger.info("=== HOÀN TẤT MIGRATION & SEED DỮ LIỆU DEMO! ===")


if __name__ == "__main__":
    run_migration_and_seed()
