# DeepResearch Lite

Ứng dụng hỏi đáp tài liệu nghiên cứu bằng tiếng Việt, chạy cục bộ với Streamlit và Qwen 3.5 4B qua Ollama. Người dùng có thể tải PDF riêng, chọn bài trong thư viện hoặc giới hạn nguồn theo một trong sáu chủ đề.

## Chạy trên Windows

Cài Python 3.11 x64 và Ollama, sau đó mở PowerShell ở thư mục dự án.

```powershell
.\start.cmd
```

Mở [localhost trên cổng 8501](http://localhost:8501). Lần đầu cần mạng để tải thư viện và mô hình. Dùng `.\start.cmd --check` để kiểm tra môi trường. Xem [hướng dẫn cài đặt, khôi phục dữ liệu và tái lập phép đo](docs/RUNBOOK.md).

## Dùng thử

**Tìm kiếm có cấu trúc và đồ thị nghiên cứu** · Sau khi [cấu hình và lập chỉ mục Corpus C](docs/STRUCTURED_SEARCH.md), chạy `.\start.cmd --structured`. Tab **Nghiên cứu** cho phép tìm bài, tìm đoạn theo loại nội dung, xem quan hệ có dẫn nguồn và hỏi riêng một mục. Chế độ cũ vẫn dùng được độc lập.

- **Hỏi PDF** · Tìm bài theo tên, từ khóa, mã arXiv hoặc DOI. Chọn **Hỏi riêng bài này trong kho** để dùng ngay chỉ mục có sẵn hoặc **Tải PDF và hỏi** để lấy bản toàn văn từ arXiv và lưu cục bộ. Cách khác là kéo thả tài liệu, xử lý rồi hỏi “Phương pháp đề xuất khác baseline ở bước nào? Dẫn trang và nêu số liệu nếu có.” Mở trích dẫn để đối chiếu với PDF gốc.
- **Kho tài liệu** · Tìm theo tên bài, mã arXiv hoặc DOI. Bộ lọc chủ đề giới hạn nguồn trả lời. Ô tìm bài vẫn tra toàn danh mục.
- **Catalog B** · Duyệt danh mục arXiv theo ngành và năm, đọc tóm tắt, mở bản gốc hoặc chuyển sang hỏi trên bài đã chọn.
- **Corpus C** · Duyệt PDF có sẵn theo sáu chủ đề và năm, hỏi riêng một bài hoặc tải bản PDF.
- **Lịch sử** · Chọn lại cuộc trò chuyện theo phạm vi. Xóa cuộc trò chuyện sẽ giữ nguyên tài liệu.

Bản dữ liệu trên máy nghiên cứu có 100.884 bản ghi arXiv và 2.000 PDF đã lập chỉ mục. Git không chứa dữ liệu, chỉ mục, mô hình hay lịch sử chat. Hỏi PDF riêng hoạt động độc lập với kho chung.

## Kiến trúc

| Thành phần | Vai trò |
|---|---|
| `app.py`, `interface.css` | Giao diện, chọn nguồn và quản lý hội thoại |
| `config.py`, `.streamlit/` | Cấu hình xử lý, mô hình và máy chủ |
| `src/catalog/`, `src/corpus/` | Tra metadata, quản lý PDF và tìm kiếm nhiều bài |
| `src/` | Đọc PDF, chia đoạn, tìm kiếm BM25 và E5, phân loại yêu cầu, tổng hợp và trích dẫn |
| `general_qa/`, `general_qa_v5/` | Xử lý bằng chứng và nhánh tương thích của bộ trả lời từng PDF |
| `src/benchmark/`, `configs/benchmark/` | Chuẩn hóa dữ liệu và cấu hình đánh giá |
| `scripts/` | Khởi chạy, xác minh dữ liệu và đo kết quả |
| `tests/` | Kiểm thử tự động |
| `docs/data/` | Mô tả dữ liệu phục vụ báo cáo |

## Báo cáo và kiểm thử

**[Hồ sơ viết báo cáo](docs/report/README.md)** tập hợp tiến độ, kế hoạch, kết quả và bảng điểm từng câu. Đọc mục này trước khi tổng hợp số liệu.

- [So sánh B0 và bản cuối](docs/FINAL_BENCHMARK.md) đánh giá từng PDF với lịch sử trống. Điểm này không đại diện cho tìm kiếm toàn kho.
- [Bộ đánh giá](docs/data/BENCHMARK_DATASET_SUMMARY.md) · [Danh mục](docs/data/CATALOG_V1.md) · [Kho PDF](docs/data/CORPUS_V1.md)

Sau bước cài đặt, chạy kiểm thử bằng PowerShell.

```powershell
.\.venv-demo\Scripts\python.exe -X utf8 -m unittest discover -s tests
```

Các câu trả lời có thể bỏ sót ngữ cảnh, ký hiệu hoặc hàng trong bảng. Cần kiểm tra lại trang gốc khi dùng số liệu trong báo cáo.
