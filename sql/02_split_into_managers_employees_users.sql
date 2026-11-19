-- ==============================================================================
-- Migration: 02_split_into_managers_employees_users.sql
-- Database: RAG_Chatbot
-- Mục đích: Tách bảng users đơn nhất thành 3 bảng chuyên biệt theo yêu cầu:
-- 1. managers: Lưu trữ Quản trị viên / Quản lý cấp cao
-- 2. employees: Lưu trữ Đội ngũ Nhân viên Tư vấn CSKH
-- 3. users: Lưu trữ Khách hàng (End-Users)
-- ==============================================================================

-- 1. BẢNG MANAGERS (QUẢN TRỊ VIÊN)
CREATE TABLE IF NOT EXISTS managers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(100),
    phone_number VARCHAR(20),
    department VARCHAR(100) DEFAULT 'Ban Quản Trị Hệ Thống',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    avatar_url TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_managers_email ON managers(email);
CREATE INDEX IF NOT EXISTS idx_managers_is_active ON managers(is_active);

-- 2. BẢNG EMPLOYEES (NHÂN VIÊN TƯ VẤN)
CREATE TABLE IF NOT EXISTS employees (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(100),
    phone_number VARCHAR(20),
    assigned_team VARCHAR(100) DEFAULT 'CSKH Trực Tuyến NovaSport',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_online BOOLEAN NOT NULL DEFAULT FALSE,
    avatar_url TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_employees_email ON employees(email);
CREATE INDEX IF NOT EXISTS idx_employees_is_active ON employees(is_active);

-- 3. DI CHUYỂN DỮ LIỆU TỪ BẢNG USERS CŨ SANG MANAGERS (ROLE = 'admin')
INSERT INTO managers (id, email, hashed_password, full_name, phone_number, is_active, avatar_url, created_at, updated_at)
SELECT id, email, hashed_password, full_name, phone_number, is_active, avatar_url, created_at, updated_at
FROM users
WHERE role::text = 'admin'
ON CONFLICT (email) DO NOTHING;

-- 4. DI CHUYỂN DỮ LIỆU TỪ BẢNG USERS CŨ SANG EMPLOYEES (ROLE = 'agent')
INSERT INTO employees (id, email, hashed_password, full_name, phone_number, is_active, avatar_url, created_at, updated_at)
SELECT id, email, hashed_password, full_name, phone_number, is_active, avatar_url, created_at, updated_at
FROM users
WHERE role::text = 'agent'
ON CONFLICT (email) DO NOTHING;

-- 5. XÓA CÁC TÀI KHOẢN ADMIN VÀ AGENT KHỎI BẢNG USERS (CHỈ GIỮ LẠI KHÁCH HÀNG)
DELETE FROM users WHERE role::text IN ('admin', 'agent');

-- 6. TÙY CHỌN: XÓA CỘT ROLE KHỎI BẢNG USERS VÌ GIỜ USERS CHỈ LÀ KHÁCH HÀNG
ALTER TABLE users DROP COLUMN IF EXISTS role;
