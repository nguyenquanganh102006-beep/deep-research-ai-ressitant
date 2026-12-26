# Hoàn thiện tìm kiếm quan hệ trong DeepResearch

## Kết quả kiểm tra ngày 26/12/2026

Kho tìm kiếm có 2.000 bài. Qwen đã hoàn tất trích xuất bổ sung cho 1.557 bài và dừng theo phạm vi đã chọn. Đồ thị có 1.988 bài ở trạng thái sẵn sàng và 12 bài chỉ có một phần kết quả. Khi truy vấn, hệ thống đối chiếu bằng chứng với phiên bản tài liệu đang dùng.

Sau khi chuẩn hóa cách viết tên thực thể, cả 122.123 quan hệ đều qua kiểm tra nguồn tự động. Đồ thị có đủ 39 liên kết trích dẫn đã xác định được bài đích. Các kiểm tra này chưa đánh giá độ chính xác ngữ nghĩa của từng quan hệ.

Đã kiểm tra cả chín tổ hợp tìm kiếm theo bài, mục và đoạn với từ khóa, vector và tìm kiếm kết hợp. Sau khi sửa lỗi nhận nhầm từ trong câu hỏi thành tên thực thể, truy vấn tiếng Việt và tiếng Anh về KITTI đều tìm thấy Pseudo-LiDAR++ ở trang 7. Truy vấn về việc sử dụng BERT trả về năm bài trong cả hai ngôn ngữ.

## Mốc đối chiếu trước đó

Kiểm kê ngày 24/12/2026 trên nhánh `feature/structured-search-kg`. Mốc đối chiếu là commit `27837f1`. [Số liệu và các ca truy vấn](structured_results.json) lấy từ PostgreSQL, Neo4j, Qdrant và kết quả chạy kiểm thử. Các số đếm phản ánh phạm vi xử lý dữ liệu. Chưa đo độ chính xác của mô hình hoặc của toàn bộ đồ thị.

## Vấn đề và cách xử lý

Trước đây, bộ trích xuất xem phần văn bản trước một tên riêng nên có thể gán lời trích dẫn của người khác cho tác giả, hoặc bỏ qua cụm chỉ tương lai phía sau. Mỗi loại mục chỉ đóng góp đoạn đầu cho Qwen. Khi người đọc yêu cầu nhiều điều kiện, việc gộp danh sách ứng viên có thể trả về một bài chỉ đáp ứng một phần.

Quy trình hiện tại giữ nguyên các đoạn và vector đã lưu. Từ metadata và nội dung theo mục, hệ thống trích thực thể theo quy tắc, có thể bổ sung bằng Qwen cục bộ. Bộ kiểm tra tách trạng thái khớp nguồn khỏi trạng thái phát biểu. Nó kiểm tra câu chứa thực thể trong đoạn gốc, loại mục, vai trò, chủ thể và bằng chứng trước khi lập quan hệ. Ví dụ, lời trích “We use BERT” trong mô tả nghiên cứu trước chỉ được coi là đề cập. Một lời dẫn tác giả ngay sau tên dataset trong câu tác giả tự mô tả thực nghiệm vẫn có thể được chấp nhận.

Qwen nhận các câu có tín hiệu liên quan từ nhiều đoạn theo mục. Mỗi lô được giới hạn theo ngân sách ngữ cảnh và có thể trả tối đa sáu phát biểu. Hệ thống ánh xạ số thứ tự câu sang nguyên văn cùng mã bài, phiên bản, mục và đoạn. Tên chưa có trong từ điển được chấp nhận khi có bằng chứng. Tên viết tắt ngoài danh sách tin cậy cần xuất hiện cùng tên đầy đủ. Trường hợp tên mơ hồ cần chọn thủ công trong giao diện. Các quan hệ trực tiếp giữa hai thực thể cần động từ rõ nghĩa và đúng loại ở cả hai đầu.

Khi tìm theo quan hệ, từng điều kiện được đối chiếu độc lập trước khi lấy giao hoặc hợp theo mã bài. Các đoạn tìm bằng E5 và từ khóa vẫn được giữ ở nhóm liên quan. Phần diễn giải của V7 chỉ nhận bằng chứng đã xác nhận cho câu hỏi đồ thị. Hỏi văn bản, toán và mã trên PDF tiếp tục dùng luồng cũ.

## Mã và trách nhiệm

| Tệp | Thay đổi |
|---|---|
| `src/structured/graph_extract.py` | Trích tên, bí danh, vai trò, chia lô, cache, ràng buộc JSON và đối chiếu tài liệu tham khảo |
| `src/structured/relation_validator.py` | Kiểm tra phủ định, lời dẫn, dự định, baseline và quan hệ trực tiếp |
| `src/structured/graph.py` | Ghi theo giao dịch từng bài, đếm cạnh ghi thành công và xác minh lại bằng chứng khi đọc |
| `src/structured/graph_query.py` | Phân tích truy vấn, định danh thực thể, kết hợp điều kiện và trả bằng chứng |
| `src/structured/retrieval.py` | Phân biệt bài gốc khi tìm bài liên quan, giữ nguồn và giới hạn ngữ cảnh gửi tới V7 |
| `src/structured/api.py`, `ui.py` | API tìm quan hệ, bộ lọc, đồ thị màu theo loại nút, mở mục nguồn |
| `scripts/build_knowledge_graph.py`, `audit_knowledge_graph.py` | Trạng thái riêng từng bước, kiểm tra trước khi ghi và kiểm kê sau khi ghi |
| `scripts/graph_snapshot.py` | Sao lưu và phục hồi quan hệ cùng tham chiếu theo phiên bản |
| `tests/test_kg_improvements.py` | Kiểm thử hồi quy, cache khi gián đoạn và hỏi đáp thực tế |
| `docs/STRUCTURED_SEARCH.md`, `structured_results.json` | Hướng dẫn và kết quả kiểm kê |

## Số liệu trước và sau

| Loại nút | Trước | Sau, lưu trong Neo4j | Sau, có cạnh |
|---|---:|---:|---:|
| Paper | 2.000 | 2.000 | 2.000 |
| Author | 7.895 | 7.896 | 7.895 |
| Model | 139 | 267 | 223 |
| Method | 491 | 550 | 478 |
| Dataset | 18 | 39 | 38 |
| Task | 19 | 31 | 31 |
| Concept | 22 | 22 | 22 |
| **Tổng** | **10.584** | **10.805** | **10.687** |

Có 118 nút không còn liên kết. Giao diện tìm thực thể yêu cầu có cạnh hợp lệ. Hệ thống giữ các nút cũ để tránh xóa nhầm thực thể dùng chung. Tên tác giả được định danh theo từng bài và thứ tự, vì vậy số nút Author không đại diện số người riêng biệt.

| Quan hệ | Trước | Sau |
|---|---:|---:|
| WRITTEN_BY | 7.895 | 7.895 |
| MENTIONS | 8.009 | 8.281 |
| PROPOSES | 622 | 532 |
| USES | 186 | 142 |
| EVALUATED_ON | 10 | 25 |
| ADDRESSES | 2 | 2 |
| CITES | 32 | 39 |
| BASELINE | 0 | 4 |
| USES_METHOD | 0 | 2 |
| EXTENDS, SOLVES, USED_FOR | 0 | 0 |
| **Tổng** | **16.756** | **16.922** |

Số quan hệ USES và PROPOSES giảm sau khi siết điều kiện xác nhận. Không suy ra các quan hệ chỉ từ việc hai thực thể xuất hiện cùng nhau. Có hai bằng chứng USES_METHOD về BERT tại `arxiv:1911.05758` và `arxiv:2003.11644`. Không có cạnh thiếu xác minh nguồn trong lần kiểm tra cuối.

## Phạm vi xử lý và trích dẫn

- Đã xử lý lại 2.000/2.000 bài bằng quy tắc. PostgreSQL ghi nhận 2.000 bài READY, 37.239 mục và 169.616 đoạn. Kiểm tra lại 205.961 vector không phát hiện thiếu, thừa hoặc sai định danh. Không thực hiện lại việc phân tích PDF hay tạo embedding toàn kho.
- 3 bài LLM_COMPLETED gồm `1912.10787`, `2003.01525` và `2601.07838`. 1.997 bài LLM_PENDING, 0 LLM_PARTIAL, 0 LLM_FAILED. Lượt thử ban đầu gặp lỗi khi Qwen chép lại chuỗi và tên. Sau khi chuyển sang tham chiếu câu theo chỉ số, ba bài thử đã hoàn thành. Có 7 cạnh từ Qwen qua kiểm tra. Đây là phạm vi thử nghiệm của nhánh LLM, chưa thể kết luận về chất lượng trên 1.997 bài còn lại.
- Trong 72.030 tham chiếu, số khớp nội bộ tăng từ 32 lên 39, số bên ngoài từ 10.134 xuống 10.124 và số chưa xác định từ 61.864 lên 61.867. Ưu tiên mã arXiv và DOI, sau đó đối chiếu tiêu đề đã chuẩn hóa. Với tiêu đề gần khớp, yêu cầu khớp năm và họ tác giả, chỉ nhận đích duy nhất. Tham chiếu ngoài kho không cung cấp toàn văn cho hỏi đáp. Không tải PDF bổ sung.

## Kiểm tra chức năng

360/360 kiểm thử qua khi bật cả các kiểm tra tích hợp. Không có ca bị bỏ qua. Streamlit AppTest đã lọc EVALUATED_ON, mở mục nguồn và chuyển sang tìm theo nhiều điều kiện.

| Câu hỏi | Kết quả thực tế |
|---|---|
| Which papers use BERT AND are evaluated on SQuAD? | 0 bài đủ cả hai điều kiện. Các đoạn gần nghĩa được hiển thị riêng |
| Which papers use BERT OR are evaluated on SQuAD? | 5 bài, cả 5 đều có bằng chứng USES BERT |
| Which papers are evaluated on KITTI? | Pseudo-LiDAR++, trang 7. V7 hiển thị EVALUATED_ON KITTI và nguồn S1 |

Không có kết quả xác nhận chỉ có nghĩa là chưa đủ bằng chứng trong đồ thị này. Quan hệ có thể bị bỏ sót do lỗi tách câu, cách diễn đạt, bí danh và phần chưa chạy Qwen. Truy vấn tự nhiên hỗ trợ một phép kết hợp mỗi lần. Chọn điều kiện tường minh khi tên thực thể dễ nhầm.

## Chạy lại và phục hồi

Từ thư mục dự án, dùng môi trường Python trong [hướng dẫn cài đặt](STRUCTURED_SEARCH.md). Sao lưu trước khi thay đổi. Chọn tên sao lưu chưa tồn tại.

```powershell
python -m scripts.graph_snapshot backup data/structured/backup-next.jsonl.gz
python -m scripts.build_knowledge_graph --resume --refresh-citations
python -m scripts.audit_knowledge_graph
python -m src.structured.ingest audit
```

Để bổ sung bằng Qwen, bật Ollama rồi chạy từng lô. Có thể bỏ giới hạn khi sẵn sàng xử lý hàng đợi dài. Đặt tệp tạm dừng theo biến môi trường để dừng giữa hai bài. Đổi tên tệp đó và chạy lại lệnh để tiếp tục. Các lô đã lưu được đối chiếu lại trước khi dùng.

```powershell
$env:KG_PAUSE_FILE = "data/structured/kg.pause"
python -m scripts.build_knowledge_graph --llm --resume --limit 10
python -m scripts.audit_knowledge_graph
```

Dùng `--rebuild` thay cho `--resume` khi cần dựng lại. Chạy lại bằng quy tắc có thể thay thế phần bổ sung bằng LLM của bài được chọn. Mỗi bài được kiểm tra rồi ghi trong giao dịch Neo4j riêng, không có giao dịch chung cho cả ba cơ sở dữ liệu. Trong lúc dựng lại có thể tồn tại nhiều phiên bản bộ trích xuất. Kiểm tra sau cùng cần đối chiếu trạng thái và cạnh lỗi.

Để quay lại dữ liệu đã sao lưu, dừng tiến trình ghi đồ thị, chạy `python -m scripts.graph_snapshot restore data/structured/backup-next.jsonl.gz` rồi kiểm tra lại. Chỉ phục hồi từ bản sao đáng tin cậy, cùng phiên bản corpus. Bản sao cục bộ trước nâng cấp nằm tại `data/structured/before-kg6.jsonl.gz`. Chưa thử ghi đè bằng bản phục hồi trên kho đang phục vụ. Có thể đặt `RETRIEVAL_MODE=legacy` và khởi động lại để dùng luồng V7 cũ.
