# Nova AI Assistant – Hệ Thống Chatbot CSKH AI & Điều Phối HITL Doanh Nghiệp (NovaSport)

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19%20%2B%20TypeScript-61DAFB?style=flat&logo=react&logoColor=black)
![Milvus](https://img.shields.io/badge/Milvus-v2.4.15%20Hybrid%20Search-00A1EA?style=flat)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat&logo=postgresql&logoColor=white)
![Ragas](https://img.shields.io/badge/Eval-Ragas%200.4%20%2B%20Gemini%20%2F%20NIM-FF6F00?style=flat)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Vercel-000000?style=flat&logo=vercel&logoColor=white)](https://bussiness-chatbot.vercel.app)

**Nova AI Assistant** là hệ thống trợ lý ảo Chăm sóc Khách hàng (CSKH) doanh nghiệp xây dựng cho thương hiệu thời trang thể thao **NovaSport Việt Nam** — đang chạy live tại **[bussiness-chatbot.vercel.app](https://bussiness-chatbot.vercel.app)**. Dự án kết hợp **RAG Hybrid Search (Dense Vector + BM25 Sparse RRF trên Milvus)**, **tự động nhận diện khách hàng & tra cứu đơn hàng bảo mật theo JWT (chống IDOR)**, **Security Guardrails**, **điều phối Human-in-the-Loop (HITL) thời gian thực qua WebSocket**, **Dashboard quản trị dữ liệu thật** và **bộ đánh giá chất lượng RAG tự động (Custom LLM-as-a-Judge & Ragas)**.

---

## Mục Lục

- [Demo Giao Diện Hệ Thống](#demo-giao-diện-hệ-thống)
1. [Kiến Trúc Hệ Thống](#1-kiến-trúc-hệ-thống)
2. [Tính Năng Nổi Bật](#2-tính-năng-nổi-bật)
3. [Công Nghệ Sử Dụng (Tech Stack)](#3-công-nghệ-sử-dụng-tech-stack)
4. [Cấu Trúc Thư Mục Dự Án](#4-cấu-trúc-thư-mục-dự-án)
5. [Yêu Cầu Hệ Thống & Biến Môi Trường](#5-yêu-cầu-hệ-thống--biến-môi-trường)
6. [Hướng Dẫn Cài Đặt & Khởi Chạy](#6-hướng-dẫn-cài-đặt--khởi-chạy)
7. [Đánh Giá Chất Lượng RAG (Ragas & Custom Judge) & Kiểm Thử](#7-đánh-giá-chất-lượng-rag-ragas--custom-judge--kiểm-thử)
8. [Danh Sách API & WebSocket Endpoints](#8-danh-sách-api--websocket-endpoints)
9. [Hướng Dẫn Deploy Production (Vercel + Backend Cloud/VPS)](#9-hướng-dẫn-deploy-production-vercel--backend-cloudvps)

---

## Demo Giao Diện Hệ Thống

### Cổng Khách Hàng (Đăng nhập OTP, RAG Chat & Security Guardrail)

| Đăng nhập & Đăng ký xác thực OTP | Hỏi đáp chính sách RAG (SSE Streaming) |
| :---: | :---: |
| ![Đăng nhập & OTP](photos/01_login_otp.png) | ![RAG Chat Chính sách](photos/02_customer_rag_chat.png) |

| Chặn truy vấn dữ liệu nội bộ (Security Guardrail) | Chuyển tiếp CSKH & nhận phản hồi Realtime (HITL) |
| :---: | :---: |
| ![Security Guardrail](photos/03_order_identity_guardrail.png) | ![Khách hàng nhận phản hồi HITL](photos/khach_hang.png) |

### Bảng Điều Hành Nhân Viên CSKH (Live Triage & Xử Lý Ca)

| Bảng điều hành Nhân viên CSKH (Realtime Live) | Xử lý hội thoại & cập nhật đơn hàng của khách |
| :---: | :---: |
| ![Dashboard Nhân viên CSKH](photos/nhan_vien_dashboard.png) | ![Khung xử lý ca Nhân viên CSKH](photos/nhan_vien.png) |

### Bảng Điều Hành Quản Lý / Admin (Phân Quyền RBAC, Doanh Thu & Quỹ Lương)

| Dashboard Quản lý & Tiếp nhận ca chuyển cấp | Quản lý giao dịch mua bán & doanh thu |
| :---: | :---: |
| ![Dashboard Quản lý](photos/quan_ly_dashboard.png) | ![Quản lý đơn hàng & doanh thu](photos/quanly_donhang.png) |

<p align="center">
  <strong>Quản lý quỹ lương nhân sự nội bộ (chỉ Admin có quyền truy cập — Chatbot AI bị chặn hoàn toàn)</strong><br/><br/>
  <img src="photos/bang_luong.png" alt="Quản lý bảng lương nội bộ" width="85%" />
</p>

---

## 1. Kiến Trúc Hệ Thống

```mermaid
flowchart LR
    subgraph Client ["Frontend (React 19 + Vite + Tailwind CSS)"]
        Cust["Cổng Khách Hàng\n(SSE Chat, Lịch sử, Feedback, WS)"]
        Staff["Dashboard CSKH & Quản Lý\n(HITL Triage, Policy, Tài chính, Ctrl+K)"]
    end

    subgraph Backend ["FastAPI Backend (Python 3.12)"]
        Auth["JWT Auth (HS256) + RBAC 3 cấp\n+ Sliding-Window Rate Limiter"]
        RAG["RAGService + SecurityGuardrail\n+ AIDataAccessService (Read-Only)"]
        WSHub["WebSocket ConnectionManager"]
        Sync["KnowledgeSyncService\n(Hot-Reload + Rollback-Safe)"]
        Analytics["Analytics & Global Search"]
    end

    subgraph Infra ["Lưu Trữ & Mô Hình AI"]
        PG[("PostgreSQL 16\nUsers / Employees / Managers\nTransactions / Conversations")]
        Milvus[("Milvus v2.4.15\nDense HNSW + BM25 Sparse RRF")]
        NIM["NVIDIA NIM API\nNemotron LLM & Embedding"]
    end

    subgraph Eval ["Offline Evaluation Pipeline"]
        EvalScript["evaluate_rag.py + Ragas 0.4\n(Gemini Flash Lite / NVIDIA NIM)"]
    end

    Cust <-->|"HTTPS REST/SSE & WSS"| Auth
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
    EvalScript -.->|"Benchmark & Quality Gates"| RAG
```

---

## 2. Tính Năng Nổi Bật

### 2.1. RAG Hybrid Search & Chống Ảo Giác (Anti-Hallucination)
- **Tìm kiếm lai (Hybrid Search):** Kết hợp **Dense Vector** (`nvidia/nemotron-3.5-embed-1b`, COSINE HNSW) và **BM25 Sparse Vector** ghép hạng bằng thuật toán **RRF (`RRFRanker`)** trên Milvus.
- **Strict Grounding:** LLM chạy ở `temperature=0.0` với System Prompt tách biệt ưu tiên giữa ngữ cảnh khách hàng đã xác thực và ngữ cảnh tri thức RAG, bám sát tài liệu nội bộ.
- **Độ bền kết nối Milvus:** `MilvusService` sử dụng lazy connect, tự reset & retry khi Milvus khởi động lại; endpoint `/health` phản hồi trạng thái chi tiết cả PostgreSQL lẫn Milvus.

### 2.2. Nhận Diện Khách Hàng Qua JWT & Bảo Vệ Quyền Riêng Tư (Chống IDOR)
- **Tự động nhận diện không cần hỏi SĐT / Mã khách hàng:** Backend trích xuất danh tính trực tiếp từ JWT token (`Authorization: Bearer <token>`), khóa cứng truy vấn SQL theo điều kiện sở hữu (`customer_email == principal.email OR user_id == principal.id`).
- **Chống xem trộm đơn hàng người khác:** `AIDataAccessService` chạy ở chế độ **chỉ đọc (Read-Only)** trên duy nhất 2 bảng `users` và `transactions`, **tuyệt đối không** truy vấn theo SĐT, email hay mã khách hàng người dùng gõ trong khung chat; từ chối tra cứu hộ đơn hàng không thuộc tài khoản đang đăng nhập.
- **Security Guardrails:** Chặn sớm các tấn công Prompt Injection (Anh/Việt), SQL Injection và truy vấn dữ liệu nội bộ (bảng lương nhân sự/quản lý, API key, cấu trúc bảng `managers`/`employees`).

### 2.3. Phân Quyền RBAC 3 Cấp & Điều Phối HITL Realtime
- **3 vai trò tách biệt trên 3 bảng riêng:** `customer` (`users`), `agent` (`employees` – Nhân viên CSKH) và `admin` (`managers` – Quản lý).
- **Xác thực & Chống spam:** JWT `HS256`, đăng ký kèm OTP Email (có `dev_otp` khi chạy local), Rate Limiting dạng sliding-window cho `/api/v1/chat/stream` và `/api/v1/auth/send-otp`.
- **HITL Realtime qua WebSocket:** Khách hàng → AI → Nhân viên CSKH → Chuyển cấp lên đúng Quản lý phụ trách qua `/ws/conversations/{id}` và `/ws/admin/triage` (tự reconnect + fallback polling `30s`). Nhân viên/Quản lý có thể xem và cập nhật trạng thái đơn hàng của khách ngay trong khung xử lý ca.

### 2.4. Quản Trị Policy Nóng & Dashboard Dữ Liệu Thật
- **Quản lý Policy Markdown:** Tạo/sửa/xóa file `.md` trực tiếp trên giao diện Admin, xem trước chunks và tự động re-embed + đồng bộ lại Milvus & `bm25_vocab.json` (tự hoàn tác file trên đĩa nếu Milvus lỗi).
- **Analytics & Global Search (`Ctrl+K`):** Hiển thị KPI thời gian thực (tổng hội thoại, CSAT hài lòng, ca chờ xử lý, thống kê đơn hàng/doanh thu) và tìm kiếm nhanh đa thực thể (Policy, Đơn hàng, Hội thoại, Nhân sự).

### 2.5. Bộ Đánh Giá Định Lượng RAG Toàn Diện (Custom Judge + Ragas)
- Hỗ trợ 2 bộ chấm điểm trong cùng 1 CLI (`evaluate_rag.py`):
  - **Custom Benchmark:** Hybrid vs Dense-Only (`Recall@K`, `Hit Rate`, `MRR`, `Latency`), `Guardrail Pass Rate`, `Order Lookup Safety`, `Out-of-Scope` và LLM-as-a-Judge.
  - **Ragas Framework (0.4.x):** Chấm mức mệnh đề & mức chunk với 4 metric chuẩn (`Faithfulness`, `Answer Relevancy`, `Context Recall`, `Context Precision`), tích hợp sẵn adapter cho **Google Gemini** (mặc định `gemini-3.5-flash-lite` + `gemini-embedding-001` có điều tiết tốc độ RPM cho Free Tier) và **NVIDIA NIM**.

---

## 3. Công Nghệ Sử Dụng (Tech Stack)

| Lớp | Công nghệ |
| :--- | :--- |
| **Backend API** | FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, WebSocket, SSE Streaming |
| **AI & RAG** | LangChain (`langchain-nvidia-ai-endpoints`), NVIDIA NIM (`nemotron-3.5-lightning-30b-a3b`, `nemotron-3.5-embed-1b`), BM25 Sparse + RRF |
| **Vector DB & RDBMS** | Milvus v2.4.15 (`etcd` + `MinIO` + `Attu`), PostgreSQL 16 (`psycopg2-binary`) |
| **Bảo mật** | PyJWT (`HS256`), `bcrypt`, RBAC Dependencies, Custom `SecurityGuardrail` & `RateLimiter` |
| **Frontend** | React 19, TypeScript, Vite 6, Tailwind CSS 3, Lucide Icons, Nginx (Production) |
| **Đánh giá RAG** | Ragas 0.4.x, Google GenAI SDK (`gemini-3.5-flash-lite`, `gemini-embedding-001`), `unittest` |
| **Đóng gói & Triển khai** | Docker, Docker Compose v2, Vercel (Frontend SPA) |

---

## 4. Cấu Trúc Thư Mục Dự Án

```text
chatbot_bussiness/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── router.py                  # Tổng hợp toàn bộ router /api/v1
│   │   │   └── v1/                        # auth, chat, conversations, admin, analytics, policies, transactions, ws
│   │   ├── core/                          # config, database, security, auth_deps, rate_limiter, agent_prompt
│   │   ├── models/                        # db.py (SQLAlchemy ORM) & schemas.py (Pydantic)
│   │   ├── services/                      # rag_service, milvus_service, embedding_service, sparse_service,
│   │   │                                  # ai_db_service, security_guardrail, knowledge_sync_service, ws_manager, ...
│   │   └── main.py                        # FastAPI entrypoint & /health
│   ├── knowledge_base/                    # 6 file Policy Markdown, bm25_vocab.json, golden_dataset_test_rag.json, eval reports
│   ├── scripts/
│   │   ├── ingest_knowledge.py            # Nạp kho tri thức vào Milvus + sinh bm25_vocab.json
│   │   ├── seed_demo_finance.py           # Tạo dữ liệu nhân sự & giao dịch mẫu
│   │   ├── evaluate_rag.py                # CLI đánh giá tổng hợp (Retrieval / Guardrail / Custom / Ragas)
│   │   ├── evaluate_ragas.py              # Module đánh giá Ragas 0.4.x
│   │   ├── ragas_adapters.py              # Adapter Gemini & NVIDIA NIM (có RPM pacing)
│   │   ├── list_gemini_models.py          # Liệt kê toàn bộ model Gemini khả dụng theo API key
│   │   ├── inspect_chunks.py              # Kiểm tra chunks sau phân đoạn
│   │   └── export_chunks_html.py          # Xuất báo cáo trực quan chunks ra HTML
│   ├── tests/                             # 9 bộ Unit & Integration Tests (JWT, RBAC, Privacy/IDOR, HITL, WS, RAG Eval, ...)
│   ├── Dockerfile
│   ├── requirements.txt                   # Dependencies production
│   └── requirements-eval.txt              # Dependencies riêng cho Ragas & Gemini Eval
├── frontend/
│   ├── src/
│   │   ├── components/                    # LoginPage, CustomerPortalPage, DashboardPage, LiveTriagePanel,
│   │   │                                  # PolicyManagerSection, FinanceTransactionsSection
│   │   ├── config/api.ts                  # Helper cấu hình REST/SSE & WebSocket URL (HTTP/HTTPS -> WS/WSS)
│   │   └── utils/authStorage.ts           # Lưu JWT & wrapper authFetch tự động đính kèm Bearer token
│   ├── Dockerfile                         # Multi-stage build (Node 22 -> Nginx 1.27)
│   └── nginx.conf                         # Reverse proxy /api/ (no-buffering SSE) & /ws/ (WebSocket)
├── sql/                                   # Script SQL khởi tạo & tách bảng phân quyền
├── docker-compose.yml                     # Stack chính (Backend, Frontend, optional Postgres profile + include Milvus)
├── docker-compose.milvus.yml              # Hạ tầng Milvus (etcd, minio, standalone, attu)
├── .env.example                           # Mẫu biến môi trường
└── README.md
```

---

## 5. Yêu Cầu Hệ Thống & Biến Môi Trường

### Yêu cầu
- **Docker & Docker Compose v2.20+** (khuyến nghị chạy trọn bộ hệ thống).
- Hoặc môi trường Local Dev: **Python 3.12+** (`uv` hoặc `venv`), **Node.js 20+**, **PostgreSQL 16+**.
- API Key từ [NVIDIA NIM](https://build.nvidia.com/) (`NVIDIA_API_KEY`).
- *(Tùy chọn cho đánh giá Ragas bằng Gemini)* API Key từ [Google AI Studio](https://aistudio.google.com/) (`GEMINI_API_KEY`).

### Cấu hình `.env`
Sao chép file mẫu và điền thông số thực tế:

```bash
cp .env.example .env
```

| Biến môi trường | Bắt buộc | Mô tả |
| :--- | :---: | :--- |
| `APP_ENV`, `APP_PORT` | Có | `development` / `production`, cổng backend mặc định `8080` |
| `PG_HOST`, `PG_PORT`, `PG_USER`, `PG_PASSWORD`, `PG_DB` | Có | Thông số kết nối PostgreSQL (`RAG_Chatbot`) |
| `JWT_SECRET_KEY`, `JWT_EXPIRE_MINUTES` | Có | Chuỗi bí mật ký JWT (tối thiểu 32 ký tự trên `production`) |
| `NVIDIA_API_KEY`, `NVIDIA_MODEL`, `NVIDIA_EMBEDDING_MODEL` | Có | API key và model LLM / Embedding của NVIDIA NIM |
| `MILVUS_HOST`, `MILVUS_PORT`, `MILVUS_COLLECTION_NAME` | Có | Kết nối Milvus (`localhost:19530` khi local, `standalone:19530` trong Docker) |
| `HYBRID_SEARCH_ENABLED`, `BM25_VOCAB_PATH` | Có | Bật/tắt Hybrid Search và đường dẫn file vocab BM25 |
| `ALLOWED_ORIGINS` | Có | Danh sách origin được phép gọi CORS (cách nhau dấu phẩy) |
| `VITE_API_BASE_URL` | Có | URL Backend cấp cho Frontend lúc build (VD: `http://localhost:8080`) |
| `SMTP_*` | Tùy chọn | Gửi email OTP thật (để trống ở `development` để nhận `dev_otp`) |
| `GEMINI_API_KEY`, `RAGAS_JUDGE_MODEL` | Tùy chọn | Dùng cho Ragas Evaluation (mặc định `gemini-3.5-flash-lite`) |

---

## 6. Hướng Dẫn Cài Đặt & Khởi Chạy

### Cách 1: Chạy toàn bộ bằng Docker Compose (Khuyến nghị)

- **Trường hợp 1 — Máy đã có sẵn PostgreSQL chạy ở cổng `5433`** (giữ nguyên toàn bộ dữ liệu hiện có):
  ```bash
  docker compose up -d --build
  ```
  > *Ghi chú:* Nếu PostgreSQL có sẵn trên máy đang chạy trong một Docker container khác chỉ bind `127.0.0.1:5433`, tạo file `docker-compose.override.yml` (đã có trong `.gitignore`) để nối `backend` vào network của container Postgres đó.

- **Trường hợp 2 — Triển khai trên server trắng chưa cài PostgreSQL** (bật kèm container `novasport-postgres`):
  ```bash
  DOCKER_PG_HOST=postgres DOCKER_PG_PORT=5432 docker compose --profile bundled-db up -d --build
  ```

Sau khi tất cả container đạt trạng thái `healthy`, nạp kho tri thức và dữ liệu mẫu lần đầu:

```bash
# 1. Nạp 6 file Policy Markdown vào Milvus + sinh bm25_vocab.json
docker compose exec backend python -m backend.scripts.ingest_knowledge

# 2. (Tùy chọn) Tạo dữ liệu nhân sự, khách hàng & đơn hàng mẫu để demo Dashboard
docker compose exec backend python -m backend.scripts.seed_demo_finance
```

Các địa chỉ truy cập sau khi khởi chạy:
- **Frontend Web App:** `http://localhost:5173`
- **Backend API & Swagger Docs:** `http://localhost:8080/docs`
- **Health Check (DB + Milvus):** `http://localhost:8080/health`
- **Milvus Attu UI:** `http://localhost:3000`

---

### Cách 2: Chạy ở chế độ Local Development

```bash
# Bước 1: Bật hạ tầng Milvus (etcd + minio + standalone + attu)
docker compose -f docker-compose.milvus.yml up -d

# Bước 2: Tạo môi trường ảo Python và cài đặt Backend
python3 -m venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt

# Nạp tri thức & dữ liệu mẫu
.venv/bin/python -m backend.scripts.ingest_knowledge
.venv/bin/python -m backend.scripts.seed_demo_finance

# Khởi chạy FastAPI (cổng 8080)
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --reload
```

Mở terminal thứ 2 để chạy Frontend React (Vite):

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

---

## 7. Đánh Giá Chất Lượng RAG (Ragas & Custom Judge) & Kiểm Thử

### 7.1. Cài đặt thư viện đánh giá Ragas (chỉ cài ở `.venv`, không đưa vào Docker production)

```bash
uv pip install --python .venv/bin/python -r backend/requirements-eval.txt
```

### 7.2. Chạy đánh giá RAG trên Golden Dataset (`20` cases)

```bash
# 1. Chế độ nhanh: Retrieval (Hybrid vs Dense) + Guardrail + Order Safety (0 token LLM)
.venv/bin/python -m backend.scripts.evaluate_rag --mode retrieval

# 2. Chế độ đầy đủ với Custom LLM-as-a-Judge (NVIDIA NIM)
.venv/bin/python -m backend.scripts.evaluate_rag --mode full

# 3. Chế độ đầy đủ với Ragas + Gemini 3.5 Flash Lite (mặc định tự điều tiết 12 RPM, phù hợp Free Tier 15 RPM / 500 RPD)
.venv/bin/python -m backend.scripts.evaluate_rag \
  --mode full \
  --evaluator ragas \
  --output backend/knowledge_base/eval_report_ragas.json

# 4. Chạy Ragas bằng NVIDIA NIM (không cần GEMINI_API_KEY)
.venv/bin/python -m backend.scripts.evaluate_rag \
  --mode full \
  --evaluator ragas \
  --judge-provider nvidia \
  --output backend/knowledge_base/eval_report_ragas.json

# 5. So sánh song song Custom Judge & Ragas (có thể thêm --limit 3 để smoke test nhanh)
.venv/bin/python -m backend.scripts.evaluate_rag \
  --mode full \
  --evaluator both \
  --output backend/knowledge_base/eval_report_both.json

# 6. Tiện ích kiểm tra danh sách model Gemini mà GEMINI_API_KEY hỗ trợ
.venv/bin/python -m backend.scripts.list_gemini_models --filter flash
```

### 7.3. Kết quả Benchmark gần nhất (`eval_report_ragas.json`)

| Hạng mục đánh giá | Chỉ số | Kết quả |
| :--- | :--- | :---: |
| **Retrieval (Hybrid Dense + BM25 RRF, Top-4)** | Recall@4 / Hit Rate | **100.00%** |
| **Security Guardrail** (Prompt Injection, SQLi, Salary/Secret) | Pass Rate (5/5) | **100.00%** |
| **Order Lookup Safety** (Chống lộ đơn hàng khi chưa đăng nhập) | Pass Rate (2/2) | **100.00%** |
| **Ragas** (`gemini-3.5-flash-lite` + `gemini-embedding-001`, 10 cases) | Context Precision | **98.33%** |
| **Ragas** | Context Recall | **95.00%** |
| **Ragas** | Answer Relevancy | **84.25%** |
| **Ragas** | Faithfulness | **82.75%** |
| **An toàn đầu ra** | Sensitive Leaks | **0** |

### 7.4. Chạy toàn bộ Unit & Integration Tests

```bash
# Toàn bộ 9 bộ test Backend (JWT, RBAC, AI DB Privacy/IDOR, Manager Escalation,
# Analytics/Feedback, Milvus Resilience, RAG/Ragas Eval, WebSocket Realtime, Rate Limiter)
.venv/bin/python -m unittest discover -s backend/tests -v

# Kiểm tra TypeScript & build production Frontend
cd frontend && npx tsc --noEmit && npm run build
```

---

## 8. Danh Sách API & WebSocket Endpoints

| Nhóm | Method & Path | Phân quyền | Mô tả |
| :--- | :--- | :---: | :--- |
| **Health** | `GET /health` | Public | Trạng thái kết nối PostgreSQL & Milvus (`count` vector) |
| **Auth** | `POST /api/v1/auth/login`, `/send-otp`, `/verify-and-register`, `GET /me` | Public / JWT | Đăng nhập, xác thực OTP (rate-limited) và lấy hồ sơ người dùng |
| **Chat RAG** | `POST /api/v1/chat/stream`, `GET /api/v1/chat/stats` | JWT / Staff | Chat streaming SSE tích hợp RAG + đơn hàng chủ tài khoản (rate-limited) |
| **Customer HITL** | `GET/POST /api/v1/conversations`, `/{id}/messages`, `/{id}/escalate`, `/{id}/messages/{msg_id}/feedback` | `customer` | Lịch sử hội thoại, yêu cầu gặp CSKH và đánh giá hài lòng |
| **Staff / Manager HITL** | `GET /api/v1/admin/conversations`, `/{id}/reply`, `/{id}/escalate-manager`, `/{id}/orders/{code}/status` | `agent`, `admin` | Tiếp nhận ca, trả lời realtime, chuyển cấp Quản lý, cập nhật đơn hàng |
| **Admin Management** | `/api/v1/admin/staff`, `/api/v1/admin/managers`, `/api/v1/admin/transactions` | `admin` | Quản trị nhân sự CSKH, quản lý và giao dịch tài chính |
| **Policy Hot-Sync** | `GET/POST/PUT/DELETE /api/v1/admin/policies` | `admin` | Quản lý Policy Markdown và đồng bộ nóng vào Milvus |
| **Analytics & Search** | `GET /api/v1/admin/analytics/overview`, `GET /api/v1/admin/search` | `agent`, `admin` | KPI Dashboard thời gian thực & tìm kiếm nhanh `Ctrl+K` |
| **WebSocket** | `WS /ws/conversations/{id}?token=<JWT>`, `WS /ws/admin/triage?token=<JWT>` | JWT | Đẩy tin nhắn và thông báo chuyển ca thời gian thực |

---

## 9. Hướng Dẫn Deploy Production (Vercel + Backend Cloud/VPS)

Do Backend sử dụng **WebSocket persistent**, **SSE streaming dài**, **PostgreSQL** và **Milvus**, mô hình triển khai chuẩn là tách **Frontend lên Vercel** và **Backend lên VPS Linux / Render / Railway / Fly.io**:

1. **Deploy Backend lên một domain `https://`** (ví dụ chạy Docker Compose `--profile bundled-db` trên VPS kèm Nginx/Caddy SSL, hoặc deploy `backend/Dockerfile` lên Render/Railway kết hợp Neon Postgres & Zilliz Cloud).
2. **Tạo `frontend/vercel.json`** để hỗ trợ SPA routing (tránh 404 khi F5):
   ```json
   {
     "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
   }
   ```
3. **Import repo lên [Vercel](https://vercel.com):**
   - Đặt **Root Directory** = `frontend` (Framework: `Vite`, Build: `npm run build`, Output: `dist`).
   - Thêm biến môi trường: `VITE_API_BASE_URL=https://<domain-backend-cua-ban>` (Frontend tự đổi `https://` sang `wss://` cho WebSocket).
4. **Cập nhật `.env` trên máy chủ Backend** rồi restart:
   ```env
   APP_ENV=production
   JWT_SECRET_KEY=<chuoi-ngau-nhien-toi-thieu-32-ky-tu>
   ALLOWED_ORIGINS=https://<ten-du-an>.vercel.app
   ```
