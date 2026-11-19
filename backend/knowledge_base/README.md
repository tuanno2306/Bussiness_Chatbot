# Kho Tri Thức Chuẩn RAG - Doanh Nghiệp Giả Lập NovaSport

Thư mục này chứa toàn bộ dữ liệu mẫu chuẩn hóa theo cấu trúc Enterprise RAG, phục vụ cho quá trình phát triển, indexing vào Vector DB (Qdrant/pgvector) và đánh giá độ chính xác (RAG Evaluation).

## 1. Cấu Trúc Tài Liệu

| File | Tên Tài Liệu | Mục Đích Cho RAG |
| :--- | :--- | :--- |
| `01_gioi_thieu_thuong_hieu.md` | Giới thiệu & Cửa hàng | Trả lời hotline, giờ mở cửa, địa chỉ showroom tại HN & HCM. |
| `02_chinh_sach_doi_tra_hoan_tien.md` | Chính sách Đổi trả & Hoàn tiền | Trả lời điều kiện đổi 60 ngày, hoàn tiền 30 ngày, đổi tận nhà. |
| `03_chinh_sach_van_chuyen_thanh_toan.md` | Vận chuyển & Thanh toán | Trả lời freeship đơn 300k, phí ship 20k/30k, thời gian giao hàng. |
| `04_bang_quy_chuan_size_va_bao_quan.md` | Bảng Size & Bảo quản | Tư vấn kích cỡ theo chiều cao/cân nặng (M, L, XL), cách giặt. |
| `05_danh_muc_san_pham_chu_luc.md` | Danh mục Sản phẩm | Thông số kỹ thuật, chất liệu, mã SKU và tính năng từng sản phẩm. |
| `06_faq_hoi_dap_cskh_toan_dien.md` | Bộ Atomic Q&A CSKH | Cặp câu hỏi - trả lời ngắn gọn, tối ưu tỷ lệ khớp ngữ nghĩa cao nhất. |
| `golden_dataset_test_rag.json` | Bộ Test Case Đánh Giá | 10 câu hỏi chuẩn có đáp án đúng (Ground Truth) để đo Ragas. |

## 2. Tiêu Chuẩn Áp Dụng Cho RAG
- **Chunking Strategy:** Semantic chunking theo cấp đề mục (`##`, `###`), độ dài mỗi đoạn từ 400 - 600 tokens tiếng Việt.
- **Atomic Q&A:** Các câu hỏi FAQ được đóng gói thành từng đơn vị độc lập, không bị đứt gãy ngữ cảnh.
- **Ground Truth Evaluation:** File JSON đính kèm cho phép đo lường ngay chỉ số Faithfulness và Hit Rate / Context Recall sau khi dựng pipeline.
