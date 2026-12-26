# Kiểm tra và cập nhật Knowledge Graph ngày 26/12/2026

Nhánh `feature/structured-search-kg` · mã nguồn `f8e51f8d4e5d85ed26b0aa32aa99e18a9b96a69a` · mốc trước cập nhật `c66478d`.
[Xem số liệu JSON](kg_refinement.json) và [bộ đối chiếu trước đây](KG_REVIEW.md).

## Dữ liệu và phạm vi

Đã đối chiếu dữ liệu đang hoạt động trong PostgreSQL với Neo4j. Có 1.988 bài READY, 12 PARTIAL và 0 FAILED ở cả hai thời điểm. Đọc lại 2.000 bộ nhớ đệm của quy tắc và giữ nguyên 105.154 cạnh từ lần trích xuất bằng mô hình trước đây. Không gọi mô hình, đọc lại PDF, tạo embedding hay thay đổi E5 và V7.

| Thành phần | Trước | Sau |
|---|---:|---:|
| **Nút** | **90140** | **90140** |
| Author | 7896 | 7896 |
| Concept | 20382 | 20382 |
| Method | 31094 | 31094 |
| Paper | 2000 | 2000 |
| Model | 12601 | 12601 |
| Task | 6669 | 6669 |
| Dataset | 9498 | 9498 |
| **Cạnh** | **122141** | **122213** |
| WRITTEN_BY | 7895 | 7895 |
| MENTIONS | 111905 | 111905 |
| USES | 871 | 936 |
| PROPOSES | 1238 | 1238 |
| BASELINE | 27 | 27 |
| ADDRESSES | 13 | 13 |
| USES_METHOD | 2 | 2 |
| EVALUATED_ON | 151 | 153 |
| CITES | 39 | 44 |

## Độ toàn vẹn, độ bao phủ và ngữ nghĩa

- Bản xem trước có 76 đề xuất. Bốn đề xuất bị loại do chưa xác định được đối tượng được đề xuất hoặc tài liệu đích. Bổ sung 65 USES, 2 EVALUATED_ON và 5 CITES. Lần áp dụng thứ hai nhận diện đủ 72 ID đã có, thêm 0 cạnh. Có 65 ánh xạ ID về tên chuẩn khi tra cứu. Giữ nguyên ID gốc và các biến thể dữ liệu.
- Không phát hiện cạnh thiếu nguồn hoặc sai revision ở cả hai lần kiểm tra. Cạnh nội dung đối chiếu với paper, section và chunk. Cạnh tác giả dùng metadata, cạnh trích dẫn dùng mục tài liệu tham khảo. SOURCE_MATCHED chỉ xác nhận nguồn tồn tại.
- Liên kết được 39 rồi 44 trong 72.030 tham chiếu với bài trong kho (0,054% lên 0,061%). Năm liên kết mới gồm bốn mục trước đây chưa xác định và một mục từng xếp ngoài kho. Còn 61.863 chưa xác định và 10.123 ngoài kho. Không thiếu cạnh cho tham chiếu đã phân giải. Tỷ lệ này phụ thuộc vào phạm vi kho.
- Bộ kiểm tra cuối ghi nhận 2.342 cạnh được quy tắc hỗ trợ, 111.416 chỉ nhắc tên, 7.939 cạnh metadata và 516 cạnh NEEDS_REVIEW. Loại 516 cạnh này khi trả kết quả xác nhận, không xóa hay thay đổi bằng chứng lưu trữ. Không có cạnh mới nào thuộc nhóm này. Lần đầu ghi nhận 462 cạnh cần xem lại. Sau đó đã siết kiểm tra phiên bản dữ liệu, danh sách tác vụ, thư viện và chỉ số, nên hai lần đếm dùng tiêu chí khác nhau.
- Mẫu ngẫu nhiên phân tầng theo 9 loại quan hệ có 98 dòng, tối đa 12 dòng mỗi loại, seed 20261226. Tệp cục bộ `data/structured/after-sample.json` chứa loại thực thể, predicate, bằng chứng, vị trí và kết quả kiểm tra bằng quy tắc. Hai trường manual_type và manual_relation để trống cho người duyệt. Chưa đo độ chính xác ngữ nghĩa bằng đánh giá thủ công.

## Truy vấn và kiểm thử

Số bài được xác nhận trên toàn kho, giới hạn 100 bài. Mỗi điều kiện áp dụng theo bài. Hai điều kiện có thể thuộc hai thí nghiệm khác nhau.

| Điều kiện | Trước | Sau |
|---|---:|---:|
| USES BERT | 5 | 8 |
| USES Adam | 17 | 60 |
| USES CNN | 7 | 10 |
| EVALUATED_ON KITTI | 2 | 3 |
| EVALUATED_ON CIFAR10 | 14 | 14 |

Truy vấn “Which papers use BERT and Adam?” trả 3 bài, thay and bằng or trả 65 bài. Truy vấn phủ định được thông báo giới hạn. Điều kiện chưa biết trong OR không bị bỏ qua. CIFAR-10-C và SQuAD 2.0 không có kết quả xác nhận. Tìm lại đủ 25/25 cặp bài và tập dữ liệu đã biết. Đây là kiểm tra hồi quy trên bộ cũ, chưa đo độ bao phủ toàn kho.

API và giao diện phân biệt GRAPH_CONFIRMED, GRAPH_RELATED, VECTOR_RELATED và KEYWORD_RELATED. Trong mục hỏi nhóm, bảng đối chiếu dùng từng bằng chứng đánh giá riêng, ghi rõ trường chưa xác định. Không suy ra mô hình từ cạnh USES khác trong bài. Không xếp hạng khi thiếu điều kiện so sánh.

Đã chạy 117 ca thuộc các nhóm graph, kg, structured, research_group, adaptive_qa và intent_router. Có 111 đạt, 0 lỗi, 6 bỏ qua. Dịch vụ lỗi được mô phỏng. Có kiểm tra trực tiếp truy vấn Neo4j và PostgreSQL. Chưa kiểm tra sinh câu trả lời bằng mô hình, giao diện qua trình duyệt hoặc rollback trên kho thật.

## Chạy lại và hoàn tác

Từ thư mục dự án trong môi trường Python đã cấu hình cơ sở dữ liệu, chạy lần lượt từng lệnh sau. Kiểm tra kế hoạch, checksum và báo cáo trước khi áp dụng.

```sh
python -m scripts.refine_knowledge_graph --dry-run
python -m scripts.refine_knowledge_graph --apply
python -m scripts.refine_knowledge_graph --audit
```

Tệp hiện có trong `data/structured/` gồm `pre-refine-26.jsonl.gz` (bài, tham chiếu và cạnh, không phải bản sao toàn bộ cơ sở dữ liệu), `refine-plan.json`, `before-audit.json`, `after-audit.json` và `after-review.json`. Giữ các tệp cùng nhau. Dùng `--dry-run --recheck` để kiểm lại đề xuất trước khi ghi. Sau khi đã ghi, dry-run giữ kế hoạch cũ. Thêm cùng tùy chọn `--workspace data/structured/run-next` vào từng lệnh nếu cần bắt đầu đợt mới ở thư mục riêng.

Nếu bị gián đoạn, chạy lại `--apply` với cùng kế hoạch. Hai hệ quản trị cam kết riêng, cần chạy audit sau khi tiếp tục. Nếu cần hoàn tác, dừng các tác vụ ghi và chạy `python -m scripts.refine_knowledge_graph --rollback` trong đúng workspace rồi chạy `--audit`. Lệnh chỉ nhắm vào cạnh của đợt này, nút mới không còn liên kết và trạng thái tham chiếu tương ứng. Không phục hồi toàn bộ đồ thị. Khi revision thay đổi, dừng để kiểm tra.
