"""
Script liệt kê tất cả các model Google Gemini mà `GEMINI_API_KEY` trong file `.env` có thể sử dụng.

Cách chạy:
    .venv/bin/python -m backend.scripts.list_gemini_models
    .venv/bin/python -m backend.scripts.list_gemini_models --filter flash
    .venv/bin/python -m backend.scripts.list_gemini_models --method generateContent
    .venv/bin/python -m backend.scripts.list_gemini_models --json
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv

GEMINI_MODELS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"


def fetch_all_gemini_models(api_key: str, timeout: float = 20.0) -> List[Dict[str, Any]]:
    """Gọi Gemini Models API (hỗ trợ phân trang) và trả về toàn bộ danh sách model."""
    headers = {"x-goog-api-key": api_key}
    models: List[Dict[str, Any]] = []
    page_token: str | None = None

    while True:
        params: Dict[str, Any] = {"pageSize": 100}
        if page_token:
            params["pageToken"] = page_token

        resp = requests.get(GEMINI_MODELS_ENDPOINT, headers=headers, params=params, timeout=timeout)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini API trả về lỗi HTTP {resp.status_code}: {resp.text[:300]}")

        payload = resp.json()
        models.extend(payload.get("models", []))
        page_token = payload.get("nextPageToken")
        if not page_token:
            break

    return models


def normalize_model_row(raw: Dict[str, Any]) -> Dict[str, Any]:
    full_name = str(raw.get("name", ""))
    model_id = full_name.removeprefix("models/")
    return {
        "id": model_id,
        "display_name": str(raw.get("displayName", "")),
        "input_token_limit": raw.get("inputTokenLimit"),
        "output_token_limit": raw.get("outputTokenLimit"),
        "supported_methods": list(raw.get("supportedGenerationMethods") or []),
    }


def print_table(rows: List[Dict[str, Any]]) -> None:
    if not rows:
        print("Không tìm thấy model nào phù hợp bộ lọc.")
        return

    id_width = max(len("MODEL ID"), max(len(r["id"]) for r in rows))
    name_width = max(len("DISPLAY NAME"), max(len(r["display_name"]) for r in rows))
    tok_width = 19

    header = (
        f"{'MODEL ID':<{id_width}}  "
        f"{'DISPLAY NAME':<{name_width}}  "
        f"{'IN / OUT TOKENS':<{tok_width}}  "
        f"SUPPORTED METHODS"
    )
    print(header)
    print("-" * (len(header) + 20))

    for r in rows:
        in_tok = f"{r['input_token_limit']:,}" if r["input_token_limit"] else "-"
        out_tok = f"{r['output_token_limit']:,}" if r["output_token_limit"] else "-"
        tok_str = f"{in_tok} / {out_tok}"
        methods = ", ".join(r["supported_methods"])
        print(f"{r['id']:<{id_width}}  {r['display_name']:<{name_width}}  {tok_str:<{tok_width}}  {methods}")

    print(f"\nTổng cộng: {len(rows)} model(s).")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Liệt kê tất cả các model Gemini mà GEMINI_API_KEY có thể sử dụng."
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Đường dẫn file .env chứa GEMINI_API_KEY (mặc định: .env).",
    )
    parser.add_argument(
        "--filter",
        type=str,
        default="",
        help="Lọc theo từ khóa trong Model ID hoặc Display Name (VD: flash, pro, embedding).",
    )
    parser.add_argument(
        "--method",
        type=str,
        default="",
        help="Chỉ hiện model hỗ trợ method cụ thể (VD: generateContent, embedContent).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Xuất kết quả dạng JSON.",
    )
    args = parser.parse_args()

    load_dotenv(args.env_file)
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        print("Lỗi: Chưa tìm thấy GEMINI_API_KEY trong môi trường hoặc file .env.", file=sys.stderr)
        sys.exit(1)

    try:
        raw_models = fetch_all_gemini_models(api_key)
    except Exception as exc:
        print(f"Lỗi khi gọi Gemini API: {exc}", file=sys.stderr)
        sys.exit(1)

    rows = [normalize_model_row(m) for m in raw_models]

    if args.filter:
        kw = args.filter.strip().lower()
        rows = [r for r in rows if kw in r["id"].lower() or kw in r["display_name"].lower()]

    if args.method:
        target_method = args.method.strip().lower()
        rows = [
            r
            for r in rows
            if any(m.lower() == target_method for m in r["supported_methods"])
        ]

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print_table(rows)


if __name__ == "__main__":
    main()
