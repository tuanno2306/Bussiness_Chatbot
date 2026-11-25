import os
import re
from pathlib import Path
from typing import List, Dict

class ChunkingService:
    """
    Dịch vụ phân đoạn tài liệu tri thức Markdown (Semantic Markdown Chunking).
    Tối ưu hóa riêng cho tài liệu NovaSport:
    - Nhận diện tiêu đề cấp #, ##, ###
    - Đóng gói trọn vẹn từng cặp câu hỏi - trả lời Atomic FAQ
    - Bổ sung Context Header vào từng đoạn để không bị đứt gãy ngữ nghĩa
    """
    def __init__(self, kb_dir: str = "backend/knowledge_base"):
        self.kb_dir = Path(kb_dir)

    def load_and_chunk_all(self) -> List[Dict]:
        all_chunks: List[Dict] = []
        md_files = sorted(list(self.kb_dir.glob("*.md")))

        for filepath in md_files:
            if filepath.name == "README.md":
                continue
            chunks = self.chunk_file(filepath)
            all_chunks.extend(chunks)

        return all_chunks

    def chunk_file(self, filepath: Path) -> List[Dict]:
        content = filepath.read_text(encoding="utf-8")
        return self.chunk_content(filepath.name, content)

    def chunk_content(self, filename: str, content: str) -> List[Dict]:

        # Xác định category dựa trên tên file
        category = "general"
        if "thuong_hieu" in filename:
            category = "brand"
        elif "doi_tra" in filename:
            category = "returns"
        elif "van_chuyen" in filename:
            category = "shipping"
        elif "size" in filename:
            category = "sizing"
        elif "san_pham" in filename:
            category = "products"
        elif "faq" in filename:
            category = "faq"

        # Lấy tiêu đề chính của file (# TÊN)
        main_title_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        main_title = main_title_match.group(1).strip() if main_title_match else filename

        chunks: List[Dict] = []

        # Xử lý đặc biệt cho file FAQ
        if category == "faq":
            faq_blocks = re.split(r"(?=###\s+FAQ-)", content)
            for block in faq_blocks:
                block = block.strip()
                if not block.startswith("### FAQ-"):
                    continue
                
                title_line = block.split("\n")[0].replace("###", "").strip()
                chunks.append({
                    "content": f"[{main_title}]\n{block}",
                    "title": title_line,
                    "source_file": filename,
                    "category": category,
                    "doc_id": f"{filename}#{title_line}"
                })
            return chunks

        # Xử lý các file chính sách và danh mục (cắt theo ## hoặc ###)
        sections = re.split(r"(?=\n##\s+)", content)
        for sec in sections:
            sec = sec.strip()
            if not sec:
                continue

            sec_title_match = re.search(r"^##\s+(.+)$", sec, re.MULTILINE)
            sec_title = sec_title_match.group(1).strip() if sec_title_match else main_title

            chunks.append({
                "content": f"[{main_title} > {sec_title}]\n{sec}",
                "title": f"{main_title} - {sec_title}",
                "source_file": filename,
                "category": category,
                "doc_id": f"{filename}#{sec_title}"
            })

        return chunks
