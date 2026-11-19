import json
from backend.app.services.chunking_service import ChunkingService

def main():
    chunker = ChunkingService()
    chunks = chunker.load_and_chunk_all()

    print("=" * 90)
    print("           BÁO CÁO PHÂN ĐOẠN TRI THỨC (SEMANTIC CHUNKING REPORT) - NOVASPORT")
    print("=" * 90)
    print(f"Tổng số tệp tri thức: 6 files")
    print(f"Tổng số Chunks đã tạo & nạp vào Milvus: {len(chunks)} chunks\n")

    # Thống kê theo tệp nguồn
    file_stats = {}
    for c in chunks:
        fn = c["source_file"]
        cat = c["category"]
        if fn not in file_stats:
            file_stats[fn] = {"category": cat, "count": 0, "total_len": 0}
        file_stats[fn]["count"] += 1
        file_stats[fn]["total_len"] += len(c["content"])

    print("-" * 90)
    print(f"{'STT':<4} | {'Tên Tệp Nguồn (.md)':<38} | {'Category':<10} | {'Số Chunks':<10} | {'Độ Dài TB':<10}")
    print("-" * 90)
    for idx, (fn, data) in enumerate(file_stats.items(), 1):
        avg_len = data["total_len"] // data["count"]
        print(f"{idx:<4} | {fn:<38} | {data['category']:<10} | {data['count']:<10} | {avg_len} chars")
    print("-" * 90)

    print("\n" + "=" * 90)
    print(f"           DANH SÁCH CHI TIẾT 37 CHUNKS TRONG KHO TRI THỨC")
    print("=" * 90)
    print(f"{'ID':<4} | {'File Nguồn':<30} | {'Tiêu Đề Đoạn (Title)':<35} | {'Ký tự'}")
    print("-" * 90)
    for idx, c in enumerate(chunks, 1):
        title = c["title"][:33]
        fn = c["source_file"][:28]
        print(f"{idx:<4} | {fn:<30} | {title:<35} | {len(c['content'])} chars")

    print("=" * 90)
    print("\n[VÍ DỤ CHI TIẾT 1 CHUNK MẪU ĐƯỢC ĐƯA VÀO VECTOR DATABASE]:")
    sample = chunks[3]
    print(f"- Doc ID: {sample['doc_id']}")
    print(f"- Source: {sample['source_file']}")
    print(f"- Tiêu đề: {sample['title']}")
    print(f"- Nội dung chunk:\n{'-'*50}\n{sample['content']}\n{'-'*50}")

if __name__ == "__main__":
    main()
