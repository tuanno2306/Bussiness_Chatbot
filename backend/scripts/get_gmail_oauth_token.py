#!/usr/bin/env python3
"""
Tiện ích lấy GMAIL_REFRESH_TOKEN cho Gmail API (scope tối thiểu: gmail.send).

Cách dùng:
    .venv/bin/python backend/scripts/get_gmail_oauth_token.py

Trước khi chạy:
1. Vào Google Cloud Console -> bật Gmail API.
2. Trong OAuth consent screen: chọn External, thêm email Gmail của bạn (hoặc bấm Publish App -> In production để refresh token không hết hạn sau 7 ngày).
3. Trong Credentials -> Create OAuth client ID (Web application), thêm Authorized redirect URI:
       http://localhost:8765/callback
4. Chạy script này và nhập Client ID & Client Secret để nhận GMAIL_REFRESH_TOKEN dán vào Render.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

import requests

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"


def _extract_code_from_input(raw_value: str) -> str:
    value = raw_value.strip()
    if value.startswith("http://") or value.startswith("https://"):
        parsed = urllib.parse.urlparse(value)
        params = urllib.parse.parse_qs(parsed.query)
        codes = params.get("code")
        if codes and codes[0]:
            return codes[0].strip()
        raise ValueError("Không tìm thấy tham số ?code= trong URL bạn vừa dán.")
    return value


def _wait_for_callback(port: int, expected_state: str) -> str:
    result: dict[str, Optional[str]] = {"code": None, "error": None}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return

            params = urllib.parse.parse_qs(parsed.query)
            returned_state = (params.get("state") or [""])[0]
            if returned_state != expected_state:
                result["error"] = "Tham số state không khớp (nghi ngờ CSRF)."
            elif "error" in params:
                result["error"] = params["error"][0]
            elif "code" in params:
                result["code"] = params["code"][0]
            else:
                result["error"] = "Thiếu mã authorization code trong callback."

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if result["code"]:
                body = (
                    "<h2>Ủy quyền Gmail API thành công!</h2>"
                    "<p>Bạn có thể đóng tab này và quay lại cửa sổ terminal để lấy GMAIL_REFRESH_TOKEN.</p>"
                )
            else:
                body = (
                    f"<h2>Ủy quyền thất bại</h2>"
                    f"<p>Lỗi: {result['error']}</p>"
                )
            self.wfile.write(body.encode("utf-8"))

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", port), CallbackHandler)
    try:
        server.handle_request()
    finally:
        server.server_close()

    if result["error"]:
        raise RuntimeError(f"Google OAuth callback báo lỗi: {result['error']}")
    if not result["code"]:
        raise RuntimeError("Không nhận được authorization code từ Google.")
    return result["code"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lấy GMAIL_REFRESH_TOKEN cho Gmail API (scope gmail.send)."
    )
    parser.add_argument("--client-id", default=os.getenv("GMAIL_CLIENT_ID", ""), help="Google OAuth Client ID")
    parser.add_argument(
        "--client-secret", default=os.getenv("GMAIL_CLIENT_SECRET", ""), help="Google OAuth Client Secret"
    )
    parser.add_argument("--port", type=int, default=8765, help="Cổng localhost callback (mặc định: 8765)")
    parser.add_argument(
        "--manual",
        action="store_true",
        help="Không mở local server; tự copy URL/code sau khi đăng nhập Google.",
    )
    args = parser.parse_args()

    client_id = args.client_id.strip() or input("Nhập GMAIL_CLIENT_ID: ").strip()
    client_secret = args.client_secret.strip() or input("Nhập GMAIL_CLIENT_SECRET: ").strip()
    if not client_id or not client_secret:
        print("Lỗi: GMAIL_CLIENT_ID và GMAIL_CLIENT_SECRET không được để trống.", file=sys.stderr)
        return 1

    redirect_uri = f"http://localhost:{args.port}/callback"
    state = secrets.token_urlsafe(24)

    auth_params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GMAIL_SEND_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    auth_url = f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(auth_params)}"

    print("\n=== BƯỚC 1: MỞ LINK ĐĂNG NHẬP GOOGLE & CẤP QUYỀN GỬI EMAIL ===")
    print(f"Redirect URI đang dùng: {redirect_uri}")
    print(f"\nURL ủy quyền:\n{auth_url}\n")

    if args.manual:
        raw_input = input("Sau khi đồng ý, dán toàn bộ URL trên thanh địa chỉ (hoặc chỉ phần code): ")
        code = _extract_code_from_input(raw_input)
    else:
        opened = webbrowser.open(auth_url)
        if not opened:
            print("Không tự mở được trình duyệt. Hãy copy URL ở trên và mở thủ công trong trình duyệt.")
        print(f"Đang lắng nghe callback tại {redirect_uri} ...")
        code = _wait_for_callback(port=args.port, expected_state=state)

    print("\n=== BƯỚC 2: ĐỔI AUTHORIZATION CODE LẤY REFRESH TOKEN ===")
    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=20,
    )
    if resp.status_code != 200:
        print(f"Lỗi đổi token (HTTP {resp.status_code}): {resp.text}", file=sys.stderr)
        return 1

    token_data = resp.json()
    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        print(
            "Google không trả về refresh_token (thường do tài khoản đã cấp quyền trước đó).\n"
            "Hãy vào https://myaccount.google.com/permissions, gỡ quyền ứng dụng này rồi chạy lại script.",
            file=sys.stderr,
        )
        return 1

    print("\nTHÀNH CÔNG! Hãy thêm các biến sau vào Render Dashboard (Environment):")
    print("----------------------------------------------------------------------")
    print("APP_ENV=production")
    print(f"GMAIL_CLIENT_ID={client_id}")
    print(f"GMAIL_CLIENT_SECRET={client_secret}")
    print(f"GMAIL_REFRESH_TOKEN={refresh_token}")
    print("GMAIL_SENDER_EMAIL=<email-gmail-cua-ban@gmail.com>")
    print("----------------------------------------------------------------------")
    print("Lưu ý bảo mật: KHÔNG commit GMAIL_CLIENT_SECRET hoặc GMAIL_REFRESH_TOKEN lên Git.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
