-- ==============================================================================
-- Migration: 01_create_users_table.sql
-- Database: RAG_Chatbot
-- Mục đích: Tạo bảng users quản lý tài khoản Admin, Nhân viên CSKH (Agent) và Khách hàng
-- ==============================================================================

-- 1. Kích hoạt extension pgcrypto để sinh UUID ngẫu nhiên (bảo mật hơn ID tự tăng)
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 2. Tạo kiểu dữ liệu ENUM phân quyền (Role)
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'user_role') THEN
        CREATE TYPE user_role AS ENUM ('admin', 'agent', 'customer');
    END IF;
END $$;

-- 3. Tạo bảng users
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(100),
    phone_number VARCHAR(20),
    role user_role NOT NULL DEFAULT 'customer',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    avatar_url TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL
);

-- 4. Đánh chỉ mục (Indexes) để tăng tốc độ truy vấn đăng nhập & lọc theo role
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);
CREATE INDEX IF NOT EXISTS idx_users_is_active ON users(is_active);

-- 5. Trigger tự động cập nhật trường updated_at mỗi khi bản ghi thay đổi
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS trigger_users_updated_at ON users;
CREATE TRIGGER trigger_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ==============================================================================
-- (Tùy chọn) Tạo sẵn 1 tài khoản Admin mẫu ban đầu (Mật khẩu mặc định: Admin@123)
-- Lưu ý: Bạn nên đổi mật khẩu hoặc xóa sau khi hệ thống hoạt động
-- ==============================================================================
-- Hash mẫu bcrypt của "Admin@123"
INSERT INTO users (email, hashed_password, full_name, role, is_active, is_verified)
VALUES (
    'admin@enterprise.com',
    '$2b$12$w46i49gydDyqJMGmsdUiZu7jgbdf7yOFiUV3j3BsY/L5HBVMT9rUO',
    'System Administrator',
    'admin',
    TRUE,
    TRUE
)
ON CONFLICT (email) DO NOTHING;
