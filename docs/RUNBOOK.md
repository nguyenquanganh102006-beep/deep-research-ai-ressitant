# Cài đặt và tái lập DeepResearch Lite

## 1. Mở bản demo

Dùng Windows x64, Python 3.11 x64 (có Python Launcher), Ollama và trình điều khiển GPU. Kiểm tra bằng `py -3.11 --version`, `ollama --version` và `nvidia-smi`. Mở PowerShell ở thư mục chứa app.py. Lệnh mặc định là `.\start.cmd`. Lần đầu cần mạng, đủ chỗ cho môi trường Python, Qwen 3.5 4B và E5. Giữ cửa sổ PowerShell mở khi dùng ứng dụng. Dừng bằng Ctrl+C.

```powershell
.\start.cmd --check
.\start.cmd
```

Mở http://localhost:8501. Nếu đã chạy phiên khác, dừng phiên cũ trong cửa sổ đã khởi động hoặc dùng `.\start.cmd --port 8510`. Các lệnh sau giả định đã chạy bước chuẩn bị. Dùng `$env:DR_PYTHON` để chỉ định đường dẫn python.exe trong một môi trường ảo 3.11 chuyên cho demo nếu cần. Lệnh khởi động có thể cài lại thư viện trong môi trường được chỉ định.

Môi trường demo ghim phiên bản trong constraints-demo.txt. Nếu dùng môi trường riêng trên máy có sẵn Python, thứ tự cài thủ công như sau.

```powershell
py -3.11 -m venv .venv-demo
$python = ".\.venv-demo\Scripts\python.exe"
& $python -m pip install torch==2.15.0+cpu --index-url https://download.pytorch.org/whl/cpu
& $python -m pip install -r requirements.txt -c constraints-demo.txt
& $python -m pip check
ollama pull qwen3.5:4b
& $python -m unittest discover -s tests
```

## 2. Khôi phục dữ liệu

Mã nguồn không kèm PDF, chỉ mục hoặc lịch sử. Khi chỉ dùng Hỏi PDF, có thể bắt đầu với tệp riêng. Để dùng kho chung, sao chép từ bản sao lưu tin cậy vào thư mục dự án mới, giữ nguyên các đường dẫn bên dưới. Không trộn hai phiên bản chỉ mục và không chép đè dữ liệu cá nhân.

| Đường dẫn từ gốc dự án | Nội dung |
|---|---|
| data/catalog/v1/ | Danh mục 100.884 bản ghi, gồm catalog.sqlite và manifest.json |
| data/corpus/index/v1/ | Chỉ mục 2.000 PDF, gồm search.sqlite, embeddings.npy, papers.jsonl, quality_report.json và manifest.json |
| data/corpus/raw/ | Các PDF đúng phiên bản và cấu trúc thư mục theo local_pdf_path |
| data/benchmark/ | Bản sao cục bộ cho thực nghiệm, chỉ cần khi tái lập benchmark |

Có thể kiểm tra trực tiếp bản sao lưu bằng cách chỉ định thư mục chứa data. Lệnh không sửa dữ liệu.

```powershell
.\.venv-demo\Scripts\python.exe scripts/check_snapshot.py .
```

Công cụ đối chiếu SHA-256 các tệp dùng khi chạy, số chunk và PDF với manifest. Không cần lập chỉ mục lại khi khôi phục đúng snapshot. Không cần chép data/papers và data/conversations của máy cũ. Đây là dữ liệu cá nhân. Không tải PDF và bộ dữ liệu lên Git.

### Nếu không có bản sao lưu

Để thu thập lại từ nguồn công khai, đọc [Catalog](CATALOG_V1.md) và [Corpus](CORPUS_V1.md), dùng thư mục mới và tuân thủ điều khoản của nguồn. Đây là quy trình xây kho mới, danh sách tài liệu và bản PDF có thể khác snapshot thí nghiệm. Kiểm tra số bài đủ và trạng thái hoàn tất sau từng lệnh. Dừng nếu chưa đủ quota hoặc audit lỗi.

```powershell
$python = ".\.venv-demo\Scripts\python.exe"
& $python -m src.catalog.harvest --target 100000
& $python -m src.catalog.release
& $python -m src.corpus.collect --target 2000
& $python -m src.corpus.process --limit 2000
& $python -m src.corpus.index --target 2000 --name v1
& $python -m src.corpus.audit --target 2000 --index data/corpus/index/v1
```

Bộ câu hỏi riêng có nhãn và điểm chấm lịch sử cần bản sao dữ liệu gốc. Xem [mô tả dữ liệu](BENCHMARK_DATASET_SUMMARY.md). Các lệnh tạo kho chung không khôi phục được bộ câu hỏi này.

## 3. Tái lập so sánh B0 và bản cuối

Dùng checkout đúng bản phát hành và bản sao riêng của data/benchmark. Đối chiếu mã băm với manifest gốc, dùng cùng model digest của Ollama. Không thay đổi mã nguồn khi đang chạy. Chạy trên máy đủ bộ nhớ, tránh chạy demo cùng lúc.

- B0 lấy kết quả đã chấm trong `qwen35_4b_optimization/b0_frozen_20261215/retry200/combined`. Đây là kết quả lịch sử gồm 234 ca ban đầu và 34 ca chạy bù. Mã nguồn B0 được lưu cùng snapshot tại thư mục cha, độc lập với mã ứng dụng hiện hành.
- Bộ đầu vào chỉ có ID, câu hỏi và đường dẫn PDF trong `qwen35_4b_optimization/fixtures_v1/test_frozen.jsonl`. Đáp án để chấm trong `curated_v1/test_frozen.jsonl`.
- Lượt cuối lưu dưới `pipeline_repairs/general_qa/trial_final_test_frozen`. Chạy lại lệnh bên dưới sẽ tiếp tục từ các câu chưa ghi. Muốn đo mới hoàn toàn, dùng bản sao dự án chưa chứa thư mục kết quả này. Giữ lại `pipeline_repairs/general_qa/isolated_index` để dùng lại chỉ mục. Bản thử nghiệm cho phép 200 trang, ứng dụng mặc định 50 trang.
- Khi chạm sàn RAM 1 GiB, runner ghi lượt bị ngắt và trả mã 42. Đợi máy có thêm RAM rồi tiếp tục bằng cùng lệnh. Không coi lượt bị ngắt là câu trả lời.
- Không chạy benchmark trên dữ liệu công khai thay thế rồi so trực tiếp với B0 vì ID hoặc hash có thể khác.

```powershell
$python = ".\.venv-demo\Scripts\python.exe"
& $python -X utf8 scripts/general_qa_trial.py final test_frozen
& $python -X utf8 scripts/report_final.py
```

Bước lập báo cáo cần grades.jsonl cho đúng bộ predictions.jsonl. Mỗi dòng gồm id, score (0, 0.5 hoặc 1) và sha256 của chuỗi answer mã hóa UTF-8. Khi chạy mới, chấm nội dung theo reference_answer và câu hỏi, không chép điểm nếu đáp án thay đổi. Chấm 1 khi đủ ý và không mâu thuẫn, 0.5 khi đúng một phần, 0 khi sai trọng tâm hoặc không trả lời được. Với câu thiếu bằng chứng cần từ chối đúng và nêu giới hạn của tài liệu. Trang trích dẫn được đánh giá riêng. Script kiểm tra độ phủ, hash, tập ID và chỉ xuất báo cáo khi đủ 268 câu.

## 4. Kiểm tra trước khi trình bày

- Mở Trang chủ và kiểm tra số tài liệu. Chọn một PDF riêng, hỏi một số liệu, mở đúng trang dẫn chứng.
- Thử Kho tài liệu với một chủ đề và một bài cụ thể. Kiểm tra phạm vi khi chuyển cuộc trò chuyện.
- Nếu Ollama không phản hồi, kiểm tra `ollama list` và `ollama ps`. Lần nạp đầu tiên có thể chậm.
- Nếu có lỗi chữ ký hàm sau khi cập nhật mã, dừng Streamlit trong đúng cửa sổ đã chạy rồi khởi động bằng `.\start.cmd`. Tải lại trang không phải lúc nào cũng nạp lại module Python.
