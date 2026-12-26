# Tìm kiếm có cấu trúc và đồ thị nghiên cứu

## Tổng hợp và so sánh nhiều bài

Trong **Nghiên cứu**, chọn **Thêm vào nhóm** ở 2–4 bài từ kết quả tìm bài, tìm nội dung, tìm quan hệ, trang chi tiết hoặc danh sách bài dưới đồ thị. Có thể tìm nhiều lần để chọn đủ bài. Mở **Nhóm đã chọn** để bỏ bớt bài, sau đó bấm **Hỏi nhóm đã chọn**.

Ví dụ, hãy hỏi “Hai nghiên cứu giải quyết vấn đề gì, dùng phương pháp nào và đánh giá trên dữ liệu nào? Dẫn nguồn cho từng bài.” Khi đọc kết quả, kiểm tra số bài được trích dẫn dưới câu trả lời và mở từng đoạn nguồn. Số bài được dẫn chỉ phản ánh phạm vi trích dẫn. Muốn so sánh điểm số, cần đối chiếu tập dữ liệu, cách chia tập và chỉ số đo.

Hội thoại gắn với nhóm bài tại thời điểm mở. Sau khi thay đổi danh sách, bấm **Hỏi nhóm đã chọn** để chuyển sang nhóm mới. Chọn lại cùng các bài theo thứ tự khác vẫn dùng chung lịch sử. Dùng **Hỏi trên toàn kho** để bỏ giới hạn truy vấn.

## Sử dụng trên máy đã lập chỉ mục

Mở Docker Desktop và Ollama. Chạy `.\start.cmd --structured`. Với môi trường Python đã cài đủ thư viện, có thể dùng trực tiếp các lệnh dưới đây tại thư mục dự án.

```powershell
$p = ".venv-sanity311\Scripts\python.exe"
docker compose up -d --wait
$env:RETRIEVAL_MODE = "structured"
& $p -X utf8 -m streamlit run app.py --server.address 127.0.0.1
```

Trong tab **Nghiên cứu**, tìm tên tác giả hoặc tiêu đề bài, mở mục lục rồi chọn hỏi theo bài hoặc theo mục. **Tìm nội dung** lọc theo năm, mã ngành arXiv, mã bài, loại mục và loại đoạn. Thử tìm `intersection` với mã bài `arxiv:1401.6399`, chọn loại ALGORITHM. Trong **Đồ thị**, thử `Word2Vec`, chọn độ sâu một hoặc hai bước rồi mở dòng quan hệ để xem trích đoạn. **Hỏi đáp** dùng lịch sử riêng từng phạm vi. Nút hỏi toàn kho bỏ giới hạn bài và mục.

**Hỏi PDF** và **Kho tài liệu** giữ nguyên đường truy xuất trước đây. PDF cá nhân chỉ được đưa vào kho nghiên cứu khi người dùng chủ động thêm tại **Nghiên cứu → Tìm bài**. Để quay lại giao diện cũ, đặt `RETRIEVAL_MODE=legacy`, bỏ cờ `--structured` và khởi động lại. Biến môi trường của tiến trình được ưu tiên hơn tệp `.env`.

## Tìm quan hệ nghiên cứu

Trong **Nghiên cứu → Tìm quan hệ**, nhập `Which papers use BERT AND are evaluated on SQuAD?` hoặc chọn từng thực thể, vị từ và phép kết hợp AND/OR. Với tên viết tắt có nhiều nghĩa, chọn đúng thực thể trong danh sách. Kết quả có bằng chứng được tách khỏi các bài gần nghĩa hoặc trùng từ khóa. Chọn **Mở mục gốc** để kiểm tra. Trong **Đồ thị**, dùng bộ lọc năm, chủ đề và loại quan hệ để giới hạn một hoặc hai bước.

Gửi POST tới `/api/graph/search` với nội dung sau để xem hai nhóm kết quả.

```json
{"query":"Which papers are evaluated on KITTI?", "filters":{"year_from":2018}}
```

Có thể truyền `conditions` gồm các cặp `predicate`, `entity_id` từ `/api/graph/entities` và `operator` là AND hoặc OR. Khi đó `query` dùng tìm các đoạn liên quan. Một truy vấn tự nhiên chỉ dùng một phép kết hợp. Để hỏi trực tiếp, POST tới `/api/chat` với `mode` là `graph`. Xem [quy trình sao lưu, triển khai và phục hồi](STRUCTURED_SEARCH_KG_IMPROVEMENT_REPORT.md).

## Đối chiếu với V7 trước khi chuyển đổi

| Nguồn và chức năng ban đầu | Thành phần bổ sung |
|---|---|
| `data/corpus/index/v1/papers.jsonl` có 2.000 mã arXiv và 2.000 SHA-256 riêng, sáu chủ đề | `src/structured/ingest.py` chọn phiên bản mới nhất theo mã arXiv, kiểm tra băm PDF và cache trang, tạo `data/structured/manifest.jsonl` |
| PDF trong corpus và Markdown từng trang từ PyMuPDF4LLM, không cần LaTeX gốc | `parser.py` giữ nội dung mục, đường dẫn tiêu đề, số trang và offset trong Markdown. Không gán tọa độ PDF nếu thiếu. Mục không xác định nhận nhãn OTHER |
| `src/chunker.py` phân loại khối, cấu hình cũ 340 từ và chồng lấn 60 từ | Cửa sổ theo mục và trang, tối đa danh định 440 token nội dung, chồng lấn mục tiêu 56 token, ưu tiên biên đoạn và khối kỹ thuật |
| 96.922 đoạn cũ trong Parquet, embeddings.npy và search.sqlite | `schema.sql`, `db.py` lưu bản chuẩn trong PostgreSQL. Ba bộ vector Qdrant dùng UUID tất định. Đầu vào và cách chia đoạn thay đổi nên cần mã hóa lại |
| intfloat/multilingual-e5-small, revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 | 384 chiều, chuẩn hóa L2, cosine, 512 token, tiền tố `query: ` và `passage: `. Vector bài dùng tiêu đề và tóm tắt. Tóm tắt dài bị giới hạn ở encoder, văn bản gốc vẫn đầy đủ trong PostgreSQL. Mục dài dùng trung bình chuẩn hóa các vector đoạn |
| `src/corpus/index.py`, `src/adaptive_qa.py`, BM25 và E5, mặc định lấy 4 đoạn và tối đa 6 ngữ cảnh ở luồng PDF cũ | `search.py` kết hợp FTS PostgreSQL và Qdrant theo RRF, mặc định k=60. Truy vấn chi tiết tìm toàn cục trong phạm vi người dùng chọn. Bộ lọc vẫn áp dụng khi một nhánh lỗi |
| `src/intent_router.py`, `src/answer_synthesis.py`, `src/llm.py`, `general_qa/` | `retrieval.py` định tuyến truy xuất riêng với phân loại cách trả lời. Giữ Ollama và Qwen 3.5 4B, ngữ cảnh 4.096 token. Tra cứu một PDF dùng V7 và trang thật. Nhiều nguồn hoặc một mục dùng mã S1, S2 gắn với đoạn và phiên bản cụ thể |
| Streamlit `app.py`, hội thoại SQLite, không có HTTP API cho tìm kiếm cấu trúc | `ui.py` và `api.py` gọi cùng dịch vụ trong tiến trình. Neo4j là chỉ mục dẫn xuất qua `graph.py` và `graph_extract.py` |

## Cài mới và kiểm tra tập nhỏ

Dùng Python 3.11, Docker Compose và dữ liệu Corpus C được khôi phục theo [hướng dẫn chung](RUNBOOK.md). Đảm bảo cache E5 đã có đúng phiên bản. Lần đầu cài trên máy mới có thể chạy `.\start.cmd --check` rồi dùng `.venv-demo` thay cho môi trường nghiên cứu.

```powershell
$p = ".venv-demo\Scripts\python.exe"
& $p -m pip install -r requirements-structured.txt -c constraints-demo.txt
& $p -m scripts.configure_structured
& $p -c "from huggingface_hub import hf_hub_download; hf_hub_download('Qwen/Qwen3.5-4B','tokenizer.json')"
docker compose up -d --wait
& $p -m src.structured.ingest scan
& $p -m src.structured.ingest init
& $p -m src.structured.ingest run --limit 12
& $p -m scripts.build_knowledge_graph --pending-only --limit 12
& $p -m scripts.check_structured
& $p -m src.structured.ingest audit
& $p -m scripts.audit_knowledge_graph
```

Lệnh cấu hình chỉ tạo `.env` khi chưa có. Nếu có sẵn, đối chiếu `.env.example` và giữ thông tin kết nối tương ứng với volume. Không đưa mật khẩu lên Git. Dịch vụ chỉ lắng nghe trên loopback. PostgreSQL dùng cổng 15432, Qdrant 16333 và Neo4j Bolt 17687.

## Nhập toàn kho, cập nhật và phục hồi

```powershell
& $p -X utf8 -u -m src.structured.ingest run --resume
& $p -X utf8 -u -m scripts.build_knowledge_graph --pending-only --resume --refresh-citations
& $p -m src.structured.ingest status
& $p -m src.structured.ingest audit
& $p -m scripts.audit_knowledge_graph
& $p -m scripts.structured_progress
```

- Thêm `--watch 45` vào lệnh cuối để ghi `data/structured/PROGRESS.md` mỗi 45 giây. Dừng bằng Ctrl+C. Các lỗi có tên bước, số lần thử và mã lỗi trong `ingest_jobs`.
- Có thể chạy riêng từng bước bằng `run --through structure`, `run --through vector`, sau đó `run --ready-only`. Mỗi lệnh nhận `--manifest`, `--paper-id` và `--limit`. Bản đã xuất bản vẫn phục vụ khi cập nhật thất bại. Chỉ đổi phiên bản hoạt động sau khi đã đọc lại đủ ID vector.
- Với môi trường có PyTorch CUDA, đặt `EMBEDDING_DEVICE=cuda` và `EMBEDDING_BATCH_SIZE=32` riêng cho tiến trình nhập. Khi thiếu VRAM, kích thước lô giảm dần. Dùng CPU cho E5 khi hỏi đáp trên máy ít VRAM. Không cần nạp Qwen trong bước lập chỉ mục.
- Tệp JSONL cập nhật dùng cùng mã bài, đường dẫn tương đối trong data, hash SHA-256 và metadata mới. Nếu PDF thay đổi, bỏ đường dẫn cache cũ hoặc cung cấp cache khớp hash. Với PDF ngoài corpus, dùng `src.structured.ingest.upload(pdf_bytes, title, paper_id="upload:...")` để giữ mã ổn định qua các lần sửa.
- `inactivate --paper-id ID` ngừng phục vụ và dọn vector, cạnh liên quan, giữ PDF. `run --reactivate --paper-id ID` bật lại bài có trong manifest. Chạy lại lệnh đồ thị kèm `--refresh-citations` khi danh mục thay đổi.
- `reindex` dựng lại Qdrant từ PostgreSQL. Khi đổi cấu hình embedding, dùng ba tên collection mới trong tiến trình dựng, kiểm tra tính toàn vẹn rồi chuyển cấu hình ứng dụng. `python -m scripts.build_knowledge_graph --rebuild` dựng lại Neo4j. Giữ bản sao dữ liệu cũ cho tới khi kiểm tra xong.
- Đồ thị mặc định dùng metadata, tham chiếu và quy tắc có bằng chứng. Tên tác giả chỉ có chuỗi được giữ theo bài và thứ tự, tránh gộp người trùng tên. Tên viết tắt chỉ được hợp nhất theo alias đã biết. Với tài liệu chưa có quy tắc phù hợp, chạy thêm `python -m scripts.build_knowledge_graph --llm --paper-id ID` để Qwen cục bộ trích JSON từ các mục ưu tiên. Cache lưu tại `data/structured/graph_cache`. Lỗi trích xuất có trạng thái PARTIAL hoặc FAILED. Không coi quan hệ MENTIONS là bằng chứng sử dụng một phương pháp. Đối chiếu trích đoạn khi cần xác minh kết luận.
- Trước khi thay đổi schema đã có dữ liệu, sao lưu nguồn PDF, cache từng trang, manifest, cấu hình, thư mục chỉ mục V7 và cache trích xuất. Dùng `docker compose exec -T postgres pg_dump -U deepresearch -Fc -f /tmp/dr.dump deepresearch` rồi `docker compose cp postgres:/tmp/dr.dump ./data/structured/dr.dump`. Phục hồi bằng pg_restore vào cơ sở dữ liệu trống riêng, kiểm tra rồi đổi DATABASE_URL. Sao lưu các volume sau khi dừng dịch vụ nếu cần tránh dựng lại chỉ mục. `docker compose stop` và `docker compose up -d --wait` giữ nguyên volume.

## API cục bộ và kiểm thử

```powershell
$env:RETRIEVAL_MODE="structured"
& $p -m uvicorn src.structured.api:app --host 127.0.0.1 --port 8510
```

Mở [tài liệu API](http://127.0.0.1:8510/api/docs). Streamlit không cần khởi động Uvicorn riêng. Các route đọc gồm `/api/health`, `/api/papers/{paper_id}`, `/api/sections/{section_id}`, `/api/papers/{paper_id}/related`, `/api/papers/{paper_id}/citations`, `/api/graph/entities` và `/api/graph/neighbors`. Gửi POST tới `/api/search` hoặc `/api/chat`.

```json
{"query":"intersection","level":"chunk","mode":"hybrid","filters":{"paper_ids":["arxiv:1401.6399"],"content_types":["ALGORITHM"]},"limit":5}
```

```json
{"question":"Algorithm 2 nhận đầu vào nào?","filters":{"paper_ids":["arxiv:1401.6399"]}}
```

Trong tìm kiếm, `mode` nhận hybrid, keyword hoặc dense. Trong chat, `mode` nhận auto, paper, section, detail, related hoặc graph. Khi Neo4j hoặc Qdrant mất kết nối, xem `degraded_components`. Nếu PostgreSQL lỗi, ứng dụng dừng trả lời từ chỉ mục này để tránh trích dẫn sai phiên bản.

Chạy `python -m unittest discover -s tests`. Đặt `STRUCTURED_TEST_POSTGRES=1` và `DR_GRAPH_INTEGRATION=1` để kiểm tra trên schema riêng và giao dịch Neo4j có rollback. Đặt thêm `DR_TEST_LIFECYCLE=1` sau khi dịch vụ sẵn sàng để kiểm tra tải PDF, cập nhật, ngừng phục vụ trên schema và collection tạm. Các kiểm tra này cần có sẵn E5, PDF và các thư viện trên.

## Mốc nghiệm thu ban đầu trên Corpus C ngày 24/12/2026

Mốc ban đầu có 350 kiểm thử. Xem [báo cáo cải tiến](STRUCTURED_SEARCH_KG_IMPROVEMENT_REPORT.md) và [kết quả hiện tại](structured_results.json) để đối chiếu hai lần kiểm kê.

| Giai đoạn | Kiểm tra chức năng | Kết quả |
|---|---|---|
| 0. Chuẩn bị | Đối chiếu chỉ mục V7, manifest và cấu hình E5 | Đã sao lưu chỉ mục cũ trên máy. Thử 13 bài trước khi nhập toàn kho |
| 1. Cấu trúc, F01–F04 | Kiểm tra mục không có tiêu đề, mục con, khối công thức, mã và vị trí | 2.000 bài READY, 37.239 mục, 169.616 đoạn. Đối chiếu nội dung từng đoạn với khoảng ký tự trên trang Markdown gốc không phát hiện sai lệch |
| 2. Truy xuất, F05–F09 và F22 | Tìm tiêu đề, phương pháp, lọc cứng và trả kết quả rỗng. Thử cả ba chế độ ở ba cấp | Đủ 2.000 vector bài, 34.345 vector mục có đoạn và 169.616 vector đoạn. Mục chỉ có tiêu đề không tạo vector. Không thiếu, thừa hoặc sai ID khi kiểm tra sau khởi động lại |
| 3. Đồ thị, F10–F14 và F24 | Bí danh, JSON sai, thiếu bằng chứng, tham chiếu ngoài kho, truy vấn theo quan hệ, giới hạn hai bước | 2.000 bài có nút. Kiểm tra được USES với Binary search và EVALUATED_ON với KITTI. BERT ở giới hạn ba cạnh có thông báo cắt bớt |
| 4. Hỏi đáp, F15–F17, F23 và F25 | Chạy Qwen cục bộ với một và hai bài. Kiểm tra riêng ranh giới giữa chỉ dẫn và nội dung nguồn | Các ví dụ Word2Vec, quan hệ giữa gradient và vi phân, đầu vào Algorithm 2 lần lượt dẫn trang 4, 3 và 14. Khi dừng cả Qdrant và Neo4j, tìm từ khóa và hỏi đáp vẫn hoạt động, có báo suy giảm. Đổi về legacy cũng trả đúng trang 4 |
| 5. Vận hành, F18–F21 và F26 | Tải PDF thật, cập nhật metadata, lỗi giữa lô, chạy lại, ngừng phục vụ, khởi động lại dịch vụ | Dùng schema và collection tạm cho thử nghiệm thay đổi dữ liệu. Mô phỏng lỗi khi dọn vector và kiểm tra chạy lại. Lệnh nhập lại toàn kho bỏ qua 2.000 bài đã hoàn thành. Streamlit AppTest mở được tìm bài, đồ thị, chi tiết và hỏi theo mục |

Neo4j có 10.584 nút và 16.756 cạnh. Trong 72.030 tham chiếu được tách, 32 tham chiếu khớp bài trong kho, 10.134 có định danh ngoài kho và 61.864 chưa xác định đích. Có thể có nhiều tham chiếu giữa hai bài. Mỗi tham chiếu có mã riêng. Kiểm tra không phát hiện cạnh sai nguồn hoặc tham chiếu đã khớp bị thiếu cạnh.

Quy tắc trích xuất chạy trên toàn kho. Một bài được chạy thêm với Qwen, chỉ nhận câu dẫn có thể đối chiếu với đoạn gốc. Trạng thái READY cho biết đã xử lý xong theo cấu hình. Độ đầy đủ của các quan hệ phụ thuộc cách trình bày PDF và từ điển thực thể. Các phép kiểm tra nguồn xác nhận vị trí và nội dung, chưa đánh giá độ chính xác ngữ nghĩa trên toàn kho.

Nếu việc dọn chỉ mục bị gián đoạn, khôi phục dịch vụ rồi chạy `python -m src.structured.ingest retry-cleanup` và kiểm tra lại bằng `status`, `audit`. Lệnh chỉ thử lại tác vụ dọn bị lỗi và kiểm tra phiên bản đang phục vụ trước khi thực hiện.

Để chạy cả các ca tích hợp, đặt `STRUCTURED_TEST_POSTGRES=1`, `DR_GRAPH_INTEGRATION=1`, `DR_TEST_LIFECYCLE=1`, `DR_TEST_OLLAMA=1`, `RETRIEVAL_MODE=structured` rồi chạy `python -X utf8 -m unittest discover -s tests`. Cần có corpus đã nhập, Qwen và ba dịch vụ Docker.
