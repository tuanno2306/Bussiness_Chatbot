# Nova AI Assistant – Hệ Thống Chatbot CSKH & Điều Phối HITL Doanh Nghiệp (NovaSport)

Hệ thống trợ lý ảo CSKH doanh nghiệp kết hợp **RAG Hybrid Search (Dense Vector + BM25 Sparse RRF trên Milvus)**, **Security Guardrails**, **phân quyền JWT RBAC 3 cấp (Khách hàng / Nhân viên CSKH / Quản lý)**, **giao tiếp HITL Realtime qua WebSocket**, **Dashboard phân tích dữ liệu thực tế** và **bộ đánh giá chất lượng RAG tự động**.

---

## 1. Kiến Trúc Hệ Thống

```mermaid
flowchart LR
    subgraph Client [React + TypeScript + Tailwind]
        Cust["Cổng Khách Hàng (SSE Chat + Feedback + WS)"]
        Staff["Bảng Điều Khiển CSKH & Quản Lý (HITL + Analytics + Ctrl+K)"]
    end

    subgraph API [FastAPI Backend]
        Auth["JWT Auth & RBAC + Rate Limiter"]
        RAG["RAGService + SecurityGuardrail"]
        WSHub["WebSocket ConnectionManager"]
        Sync["KnowledgeSyncService (Rollback-safe)"]
        Analytics["Analytics & Global Search"]
    end

    subgraph Data [Hạ Tầng Lưu Trữ & AI]
        PG[("PostgreSQL 16\nUsers / Staff / Managers / Orders / Chats")]
        Milvus[("Milvus v2.4.15\nDense HNSW + BM25 Sparse")]
        NIM["NVIDIA NIM\nNemotron LLM & Embedding"]
    end

    Cust <-->|"HTTPS SSE / REST & WSS"| Auth
    Staff <-->|"HTTPS REST & WSS"| Auth
    Auth --> RAG
    Auth --> WSHub
    Auth --> Sync
    Auth --> Analytics
    RAG --> Milvus
    RAG --> NIM
    RAG --> PG
    Sync --> Milvus
    Analytics --> PG
```

---

## 2. Tính Năng Chính

- **RAG Hybrid Search & Anti-Hallucination:** Kết hợp Dense Embedding (`nvidia/nemotron-3.5-embed-1b`) và BM25 Sparse (`RRFRanker`) trên Milvus, kết hợp `SecurityGuardrail` chặn prompt injection, SQL injection và truy vấn dữ liệu nhạy cảm nội bộ (bảng lương, nhân sự).
- **Bảo mật & Phân quyền chuẩn JWT (`HS256`):**
  - Xác thực qua `Authorization: Bearer <token>` (REST) và `?token=<JWT>` (WebSocket).
  - Tách biệt quyền `customer`, `agent` (Nhân viên CSKH) và `admin` (Quản lý); Quản lý chỉ nhìn thấy các ca hội thoại do nhân viên chuyển cấp lên cho đúng mình.
  - Rate limiting dạng sliding-window cho `/api/v1/chat/stream` và `/api/v1/auth/send-otp`.
- **Realtime HITL (Human-in-the-Loop):**
  - Khách hàng, Nhân viên và Quản lý đồng bộ tin nhắn & thông báo chuyển ca tức thì qua WebSocket (`/ws/conversations/{id}` và `/ws/admin/triage`), có tự động reconnect và fallback polling chậm `30s`.
  - Hỗ trợ tra cứu & cập nhật trạng thái đơn hàng của khách ngay trong khung xử lý ca.
- **Dashboard Dữ Liệu Thật & Tra Cứu Nhanh (`Ctrl+K`):**
  - KPI thời gian thực (tổng hội thoại, tỷ lệ hài lòng CSAT, số phiên chờ xử lý, trạng thái kết nối Milvus) và tìm kiếm đa thực thể (Policy, Đơn hàng, Hội thoại, Nhân sự).
- **Độ bền Milvus & Đồng bộ Policy an toàn:**
  - `MilvusService` kết nối lười (lazy connect), tự reset & retry khi mất kết nối tạm thời; `KnowledgeSyncService` tự hoàn tác file `.md` nếu đồng bộ Vector DB lỗi; `/health` luôn phản hồi trạng thái chi tiết DB & Milvus.
- **Đánh giá định lượng RAG tự động:**
  - Bộ `golden_dataset_test_rag.json` (`20` test case gồm RAG QA, Guardrail, Order Lookup, Out-of-Scope) và script `evaluate_rag.py` chấm `Recall@4`, `Hit Rate`, `MRR`, `Guardrail Pass Rate`, `Faithfulness` và `Answer Correctness`.

---

## 3. Yêu Cầu Hệ Thống

- **Docker & Docker Compose v2.20+** (khuyến nghị để chạy trọn bộ PostgreSQL + Milvus + Backend + Frontend).
- Hoặc môi trường Local Dev:
  - Python `3.12+` (khuyến nghị `uv` hoặc `venv`)
  - Node.js `20+` & `npm`
  - PostgreSQL `16+`
  - Tài khoản & API Key từ [NVIDIA NIM](https://build.nvidia.com/) (`NVIDIA_API_KEY`).

---

## 4. Cấu Hình Biến Môi Trường

Sao chép file mẫu `.env.example` thành `.env` ở thư mục gốc và điền thông tin thực tế:

```bash
cp .env.example .env
```

Các biến quan trọng cần kiểm tra trong `.env`:
- `JWT_SECRET_KEY`: chuỗi bí mật ngẫu nhiên dài ít nhất 32 ký tự.
- `NVIDIA_API_KEY`: API key NVIDIA NIM cho LLM và Embedding.
- `PG_USER`, `PG_PASSWORD`, `PG_DB`, `PG_HOST`, `PG_PORT`: thông số PostgreSQL.
- `SMTP_*`: thông số gửi email OTP (có thể để trống ở môi trường `development` để xem mã `dev_otp`).

---

## 5. Khởi Chạy Bằng Docker Compose (Toàn Hệ Thống)

- **Nếu máy bạn đã có sẵn PostgreSQL chạy ở cổng `5433`** (mặc định — giữ nguyên toàn bộ dữ liệu hiện có):
  ```bash
  docker compose up -d --build
  ```
- **Nếu triển khai trên server trắng chưa cài PostgreSQL** (bật kèm container `novasport-postgres`):
  ```bash
  DOCKER_PG_HOST=postgres DOCKER_PG_PORT=5432 docker compose --profile bundled-db up -d --build
  ```

Sau khi các container ở trạng thái `healthy`, nạp kho tri thức và dữ liệu mẫu lần đầu:

```bash
# 1. Nạp các file Policy Markdown vào Milvus + tạo bm25_vocab.json
docker compose exec backend python -m backend.scripts.ingest_knowledge

# 2. (Tùy chọn) Tạo dữ liệu nhân sự / giao dịch mẫu để demo Dashboard
docker compose exec backend python -m backend.scripts.seed_demo_finance
```

Các địa chỉ truy cập sau khi khởi chạy:
- **Frontend Web App:** http://localhost:5173
- **Backend API & Swagger Docs:** http://localhost:8080/docs
- **Health Check:** http://localhost:8080/health
- **Milvus Attu UI:** http://localhost:3000

---

## 6. Khởi Chạy Ở Chế Độ Local Development

### Bước 1: Bật hạ tầng Milvus
```bash
docker compose -f docker-compose.milvus.yml up -d
```

### Bước 2: Cài đặt & chạy Backend FastAPI
```bash
# Tạo virtualenv và cài dependencies (dùng uv hoặc pip)
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

# Nạp tri thức vào Milvus (chạy lần đầu hoặc khi đổi policy thủ công)
.venv/bin/python -m backend.scripts.ingest_knowledge

# (Tùy chọn) Tạo dữ liệu tài chính/đơn hàng mẫu
.venv/bin/python -m backend.scripts.seed_demo_finance

# Chạy API server (cổng 8080)
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --reload
```

### Bước 3: Cài đặt & chạy Frontend React (Vite)
```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

---

## 7. Đánh Giá RAG & Kiểm Thử Tự Động

### Chạy bộ đánh giá RAG & Guardrails
```bash
# Chế độ nhanh (chỉ chấm Retrieval Hybrid vs Dense, Guardrail & Order Lookup - không tốn token LLM)
.venv/bin/python -m backend.scripts.evaluate_rag --mode retrieval

# Chế độ đầy đủ với Custom LLM-as-a-Judge (NVIDIA NIM)
.venv/bin/python -m backend.scripts.evaluate_rag --mode full

# Đánh giá bằng framework Ragas (cần cài thêm: uv pip install --python .venv/bin/python -r backend/requirements-eval.txt)
# Mặc định dùng Gemini 3.5 Flash Lite (15 RPM / 500 RPD trên Free Tier, tự điều tiết 12 RPM) khi có GEMINI_API_KEY trong .env
.venv/bin/python -m backend.scripts.evaluate_rag --mode full --evaluator ragas --output backend/knowledge_base/eval_report_ragas.json

# Hoặc chạy Ragas toàn bộ tập Golden Dataset bằng NVIDIA NIM (không bị giới hạn 20 RPD)
.venv/bin/python -m backend.scripts.evaluate_rag --mode full --evaluator ragas --judge-provider nvidia --output backend/knowledge_base/eval_report_ragas.json
```
Báo cáo JSON chi tiết được xuất tại `backend/knowledge_base/eval_report.json` (hoặc `eval_report_ragas.json` khi chỉ định `--output`).

### Chạy toàn bộ Unit & Integration Tests
```bash
# Backend tests (JWT, RBAC, Manager Escalation, Analytics/Feedback, Milvus Resilience, RAG Eval, WebSocket, Rate Limit)
.venv/bin/python -m unittest discover -s backend/tests -v

# Frontend TypeScript check & production build
cd frontend && npx tsc --noEmit && npm run build
```

---

## 8. Một Số Endpoint Chính

| Nhóm | Method & Path | Mô tả |
| :--- | :--- | :--- |
| Health | `GET /health` | Trạng thái kết nối Database & Milvus (luôn sống kể cả khi Milvus restart) |
| Auth | `POST /api/v1/auth/login`, `/send-otp`, `/verify-and-register`, `GET /me` | Đăng nhập, OTP (có rate-limit) và xác thực JWT |
| Chat RAG | `POST /api/v1/chat/stream` | Chat SSE streaming kết hợp RAG & tra cứu đơn hàng (có rate-limit) |
| Customer HITL | `GET/POST /api/v1/conversations`, `/{id}/escalate`, `/{id}/messages/{msg_id}/feedback` | Lịch sử chat, gửi yêu cầu CSKH và lưu đánh giá hài lòng |
| Staff/Manager | `GET /api/v1/admin/conversations`, `/{id}/reply`, `/{id}/escalate-manager` | Điều phối HITL, trả lời trực tiếp và chuyển ca vượt cấp lên Quản lý |
| Analytics | `GET /api/v1/admin/analytics/overview`, `GET /api/v1/admin/search` | KPI thực tế cho Dashboard và tìm kiếm nhanh `Ctrl+K` |
| Policy Sync | `GET/POST/PUT/DELETE /api/v1/admin/policies` | Quản lý Policy Markdown và đồng bộ nóng vào Milvus |
| WebSocket | `WS /ws/conversations/{id}?token=...`, `WS /ws/admin/triage?token=...` | Kênh đẩy tin nhắn & thông báo chuyển ca realtime |
