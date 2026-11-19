import json
from pathlib import Path
from backend.app.services.chunking_service import ChunkingService

def generate_html():
    chunker = ChunkingService()
    chunks = chunker.load_and_chunk_all()
    
    html_content = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Trực Quan Hóa Chunks RAG NovaSport</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <style>body {{ font-family: 'Plus Jakarta Sans', sans-serif; }}</style>
</head>
<body class="bg-slate-50 text-slate-800 p-6 md:p-10 min-h-screen">
    <div class="max-w-6xl mx-auto space-y-6">
        <!-- Header -->
        <div class="bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
            <div>
                <div class="flex items-center gap-2 mb-1">
                    <span class="w-3 h-3 rounded-full bg-emerald-500 animate-pulse"></span>
                    <h1 class="text-2xl font-black text-slate-900">Báo Cáo Phân Đoạn Tri Thức (Semantic Chunks)</h1>
                </div>
                <p class="text-sm text-slate-500">Toàn bộ 37 chunks tri thức đã được vector hóa (2048 dims) và lưu trong Milvus Docker</p>
            </div>
            <div class="flex gap-3">
                <div class="bg-indigo-50 border border-indigo-200 px-4 py-2 rounded-xl text-center">
                    <span class="text-xs text-indigo-600 font-bold block uppercase">Số File Nguồn</span>
                    <span class="text-xl font-extrabold text-indigo-700">6 Files</span>
                </div>
                <div class="bg-emerald-50 border border-emerald-200 px-4 py-2 rounded-xl text-center">
                    <span class="text-xs text-emerald-600 font-bold block uppercase">Tổng Chunks</span>
                    <span class="text-xl font-extrabold text-emerald-700">37 Chunks</span>
                </div>
            </div>
        </div>

        <!-- Filter bar -->
        <div class="flex flex-wrap items-center justify-between gap-3 bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
            <input type="text" id="searchInput" onkeyup="filterChunks()" placeholder="🔍 Tìm kiếm chunk theo từ khóa, tiêu đề, nội dung..." class="flex-1 min-w-[280px] px-4 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500">
            <div class="flex gap-2 text-xs font-semibold">
                <button onclick="filterCategory('all')" class="cat-btn px-3 py-1.5 rounded-lg bg-indigo-600 text-white shadow-xs">Tất cả ({len(chunks)})</button>
                <button onclick="filterCategory('faq')" class="cat-btn px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700">FAQ (11)</button>
                <button onclick="filterCategory('returns')" class="cat-btn px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700">Đổi trả (6)</button>
                <button onclick="filterCategory('products')" class="cat-btn px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700">Sản phẩm (6)</button>
                <button onclick="filterCategory('shipping')" class="cat-btn px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700">Vận chuyển (5)</button>
                <button onclick="filterCategory('brand')" class="cat-btn px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700">Thương hiệu (5)</button>
                <button onclick="filterCategory('sizing')" class="cat-btn px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700">Tư vấn size (4)</button>
            </div>
        </div>

        <!-- Chunks Grid -->
        <div id="chunksContainer" class="grid grid-cols-1 md:grid-cols-2 gap-4">
"""

    cat_colors = {
        "faq": "bg-purple-50 text-purple-700 border-purple-200",
        "returns": "bg-amber-50 text-amber-700 border-amber-200",
        "products": "bg-blue-50 text-blue-700 border-blue-200",
        "shipping": "bg-emerald-50 text-emerald-700 border-emerald-200",
        "brand": "bg-rose-50 text-rose-700 border-rose-200",
        "sizing": "bg-cyan-50 text-cyan-700 border-cyan-200"
    }

    for idx, c in enumerate(chunks, 1):
        cat = c["category"]
        badge_style = cat_colors.get(cat, "bg-slate-100 text-slate-700 border-slate-200")
        escaped_content = c["content"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        html_content += f"""
            <div class="chunk-card bg-white p-5 rounded-2xl border border-slate-200 shadow-xs flex flex-col justify-between hover:shadow-md transition" data-category="{cat}" data-text="{c['title'].lower()} {c['source_file'].lower()} {c['content'].lower()}">
                <div>
                    <div class="flex items-center justify-between gap-2 mb-2">
                        <span class="text-xs font-bold text-slate-400">#CHUNK {idx:02d}</span>
                        <div class="flex items-center gap-1.5">
                            <span class="text-[11px] font-bold px-2 py-0.5 rounded-md border {badge_style}">{cat.upper()}</span>
                            <span class="text-[11px] text-slate-400 font-mono">{len(c['content'])} chars</span>
                        </div>
                    </div>
                    <h3 class="font-bold text-slate-900 text-sm mb-1 leading-snug">{c['title']}</h3>
                    <div class="text-[11px] text-indigo-600 font-medium mb-3 flex items-center gap-1">
                        📁 {c['source_file']}
                    </div>
                    <div class="bg-slate-50 border border-slate-200/80 rounded-xl p-3 text-xs text-slate-700 font-mono whitespace-pre-wrap max-h-56 overflow-y-auto leading-relaxed select-all">{escaped_content}</div>
                </div>
            </div>
        """

    html_content += """
        </div>
    </div>

    <script>
        function filterChunks() {
            const query = document.getElementById('searchInput').value.toLowerCase();
            const cards = document.querySelectorAll('.chunk-card');
            cards.forEach(card => {
                const text = card.getAttribute('data-text');
                card.style.display = text.includes(query) ? '' : 'none';
            });
        }

        function filterCategory(cat) {
            const cards = document.querySelectorAll('.chunk-card');
            cards.forEach(card => {
                if (cat === 'all' || card.getAttribute('data-category') === cat) {
                    card.style.display = '';
                } else {
                    card.style.display = 'none';
                }
            });
            document.querySelectorAll('.cat-btn').forEach(btn => {
                btn.classList.remove('bg-indigo-600', 'text-white');
                btn.classList.add('bg-slate-100', 'text-slate-700');
            });
            event.target.classList.remove('bg-slate-100', 'text-slate-700');
            event.target.classList.add('bg-indigo-600', 'text-white');
        }
    </script>
</body>
</html>
"""
    output_path = Path("backend/knowledge_base/view_chunks.html")
    output_path.write_text(html_content, encoding="utf-8")
    print(f"Đã tạo giao diện xem chunking tại: {output_path.resolve()}")

if __name__ == "__main__":
    generate_html()
