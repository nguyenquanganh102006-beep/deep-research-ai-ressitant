> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Tiến độ Table, Code và Negative

## V8 · Tìm mã giả · 09:53 16/12

| Bộ | Đã ghi | Lỗi | Thử lại do RAM | Dùng mã giả tìm lại |
|---|---:|---:|---:|---:|
| dev | 120/120 | 0 | 8 | 0 |
| test_frozen | 188/268 | 0 | 12 | 9 |

## Sau V7 · Đối chiếu phép gán cùng trang

Đã thử đọc trực tiếp 29 câu (5 dev, 24 hồi quy) rồi kiểm tra nhánh tích hợp trên 6 câu phù hợp. Bốn câu giữ nguyên đầu ra V7, gồm hai câu thiếu dữ kiện. Hai câu đổi có 7 và 2 phép gán khớp theo thứ tự với mã giả. code-0129 qua bộ đối chiếu khi cùng trang. code-0141 dùng nhánh khôi phục do lần đầu không có nguồn, đã kiểm tra hai phép gán sau khi chạy.

AI chấm riêng hai câu đổi từ 0,5 lên 2/2. Đây là thử nghiệm trên dữ liệu đã xem, chưa tính thành điểm toàn bộ. Bộ đối chiếu chưa xác nhận phần diễn giải ngoài phép gán. Kết quả sáu câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_test_frozen_v7/procedure_same_checked.jsonl`).

## Sau V7 · Tìm mã giả theo tên và thao tác

Trong 30 câu Code mất điểm, có 12 câu thiếu trang tham chiếu. Nhánh DEEPRESEARCH_PROCEDURE_SEARCH tìm tên định nghĩa, biến và thao tác, thử lại nếu nguồn cũ thiếu trang thuật toán. Cờ mặc định tắt.

Chạy lại bước trả lời trên 7 câu có nguồn ứng viên khác trang thuộc 6 paper. Đủ trang 7/7. AI đối chiếu 5 câu đủ ý, 2 câu một phần (dịch sai asynchronous và thiếu hướng sắp gradient). Điểm nhóm này 1,5 → 6/7. Đã xem câu để phân tích lỗi nên chưa thể suy rộng. Chưa cộng điểm vào V7. Đầu ra từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_test_frozen_v7/procedure_checked.jsonl`).

## V7 · Kiểm tra toàn luồng · 09:53 16/12

- fresh · 36/36 đã ghi, 0 lỗi kỹ thuật.
- dev · 120/120 đã ghi, 0 lỗi kỹ thuật.
- test_frozen · 268/268 đã ghi, 0 lỗi kỹ thuật.

### Hồi quy · Giữ V7 ở chế độ thử nghiệm

| Nhóm | Đối chứng cùng luồng | V5 đã lưu | V5 chấm lại | V7 | Đủ điểm kèm đúng trang V7 |
|---|---:|---:|---:|---:|---:|
| table | 48 | 53 | 53 | 53/58 | 48 |
| code | 29 | 45.5 | 45.5 | 45.5/66 | 32 |
| negative | 32 | 45.5 | 45 | 44.5/54 | 30 |
| math | 58 | 63 | 63 | 63/90 | 47 |
| all | 167 | 207 | 206.5 | 206/268 | 157 |

V7 đạt 206/268 (76,87%), trong đó 178 câu đúng trọn vẹn. AI đọc lại 8 cặp khác nhau khi ẩn tên cấu hình, giữ điểm 260 cặp trùng. Hai câu giảm nửa điểm so với V5 đã lưu. Ở negative-0012, V5 chấm lại giảm nửa điểm vì thêm nhận định sai về giấy phép. Điểm lịch sử vẫn giữ nguyên.

Ở negative-code-0023, đọc lại đúng trang nhưng suy diễn số task thay đổi ngẫu nhiên. Ở negative-code-0025, câu trả lời thêm công thức thiếu mẫu số. Code giữ 45,5/66, chưa đạt mục tiêu. Số câu đúng đủ kèm đủ trang giảm 158 → 157. Đã kiểm tra giới hạn 475 vùng, chưa xác nhận từng ý.

Dùng lại chỉ mục toàn bộ 268 câu. Trung bình 11,74 giây/câu gồm 15 lượt thử lại do RAM. Trung vị và p95 sau chuẩn bị PDF là 8,33 và 24,61 giây. Quan sát tối đa 3.730 MiB trên toàn GPU trong 992 mẫu. V5 có 27 lượt thử lại, nên chưa thể quy chênh lệch tốc độ cho thay đổi mã.

Điểm từng câu (`../data/benchmark/pipeline_repairs/general_qa/paired_test_frozen_v5_v7/scores.jsonl`) · Điểm từng paper (`../data/benchmark/pipeline_repairs/general_qa/paired_test_frozen_v5_v7/summary.json`)

### Dev · 98/120 điểm

Cả 120 cặp V5 và V7 trùng câu trả lời, trang, vùng và trạng thái lỗi. Giữ điểm V5 gồm Table 29,5/31, Code 23,5/27, Negative 16,5/22, Math 28,5/40. Có 86 câu đủ điểm, trong đó 81 câu dẫn đủ trang. 6 lần thử lại vì RAM. Trung bình 11,48 giây/câu tính cả thử lại, trung vị 7,90 và p95 25,96 giây sau chuẩn bị PDF. Theo từng câu (`../data/benchmark/pipeline_repairs/general_qa/paired_dev_v5_v7/scores.jsonl`).

### Corpus C · Hồi quy trên 12 paper đã xem

| Nhóm | Đối chứng | V6 | V7 | Đủ điểm kèm đúng trang V7 |
|---|---:|---:|---:|---:|
| table | 7 | 9 | 10.5/12 | 10 |
| code | 7 | 8 | 8/12 | 6 |
| negative | 10 | 9.5 | 11.5/12 | 11 |
| all | 24 | 26.5 | 30/36 | 27 |

AI chấm lại 22 cặp thay đổi, giữ điểm 14 cặp trùng. 7 tăng, 28 giữ, 1 giảm. Điểm tăng trên 4/12 paper. fresh-029 giảm vì sau lần thử lại, câu trả lời thêm một kết luận sai về loss của student. 69 vùng nằm trong giới hạn trang, chưa xác nhận từng ý.

V7 mất trung bình 14,83 giây/câu kể cả 3 lượt thử lại do RAM, so với 13,09 ở V6. Trung vị lượt thành công 10,80 giây, p95 là 23,49 giây. VRAM cao nhất quan sát trên toàn GPU là 3.685 MiB (161 mẫu, bắt đầu sau khi tiến trình chạy). Không tạo chỉ mục mới. Chưa bật mặc định.

Chấm theo câu (`../data/benchmark/pipeline_repairs/general_qa/paired_fresh_v6_v7/scores.jsonl`) · Theo paper và thời gian (`../data/benchmark/pipeline_repairs/general_qa/paired_fresh_v6_v7/summary.json`)

## Sau V6 · Kiểm tra vùng nguồn

Thuật toán có 12/12 phản hồi. fresh-035 bị loại ở lần đầu do ký tự điều khiển, đã trả lời được sau khi đọc lại. fresh-030 trích đúng trang 4. Đã kiểm thử vùng lệch trên cùng trang bằng PDF tổng hợp, chưa xác nhận tình huống này trên paper thực.

Nhánh DEEPRESEARCH_TABLE_BLOCKS xử lý thêm 11 câu trên 4 paper khi bộ đọc cũ không tìm được bảng. Đã đối chiếu trang với nhãn, sửa được chênh lệch 0,01 điểm phần trăm ở fresh-005 và giá trị 0,903 ở fresh-009. Chưa chấm lại mọi ý.

Hai nhánh thử nghiệm mặc định tắt. Dùng lại kết quả tìm kiếm V6. Thuật toán (`../data/benchmark/pipeline_repairs/general_qa/box_region_retry.jsonl`) · Bảng (`../data/benchmark/pipeline_repairs/general_qa/block_probe.jsonl`)

## Sau V6 · Giới hạn phạm vi thuật toán

Đã thử trên 12 câu có khung nhận diện được, dùng kết quả tìm kiếm đã lưu. Có 11 câu trả lời từ thành phần thử nghiệm và 1 lượt đọc lại vì trích sai trang. Không tính đây là điểm toàn luồng.

Ép mọi câu chỉ đọc khung gây lỗi ở điều kiện và thứ tự lệnh. Thử lại có chọn lọc đã sửa fresh-030 từ 0,01 ở trang 7 thành tham số đầu vào η chưa có số ở trang 4. fresh-035 chưa có đầu ra từ thành phần này. Chưa xử lý nhầm đoạn trên cùng trang. Cờ DEEPRESEARCH_ALGORITHM_BOX mặc định tắt.

## V6 · Corpus C · 12 paper mới

Cập nhật 09:53 16/12. Đã khóa 36 câu và đáp án nháp do AI tạo, mỗi nhóm 12 câu. Đối chiếu với 58 nguồn cũ bằng arXiv ID gốc, tiêu đề chuẩn hóa, SHA-256 và DOI có sẵn. 7/12 paper mới thiếu DOI. Chạy trực tiếp trên chỉ mục Corpus C.

- V6 đã ghi 36/36, thành công 36, lỗi 0.
- Đối chứng đã ghi 36/36, thành công 36, lỗi 0.

- table · Đối chứng 7 → V6 9/12.
- code · Đối chứng 7 → V6 8/12.
- negative · Đối chứng 10 → V6 9.5/12.
- all · Đối chứng 24 → V6 26.5/36.

AI chấm ẩn tên cấu hình theo cặp, 11 tăng, 15 giữ, 10 giảm. Điểm tăng trên 6/12 paper. Số câu đủ điểm và đúng trang tăng 17 → 21. Từ chối nhầm giảm 2 → 1. Chưa xác nhận từng vùng hỗ trợ mọi ý. Nhãn do cùng agent soạn, chưa được người duyệt.

Trung bình gồm thời gian thử lại 7,85 → 13,09 giây/câu. p95 của các lượt thành công 26,45 → 30,38 giây. Mỗi bản thử lại 2 lượt do RAM. Không chạy ingest.

Giữ V6 thử nghiệm vì Negative giảm. fresh-030 dùng learning rate từ trang khác dù câu chỉ hỏi Algorithm 1. fresh-009 từ chối đúng nhưng thêm sai số trung bình. fresh-006 nhầm việc thiếu số đếm với thiếu hàng HTML. Sau phân tích, bộ này chỉ dùng hồi quy.

Điểm từng câu (`../data/benchmark/pipeline_repairs/general_qa/paired_fresh/paired_scores.jsonl`) · Theo paper (`../data/benchmark/pipeline_repairs/general_qa/paired_fresh/summary.json`) · Câu hỏi (`../data/benchmark/pipeline_repairs/general_qa/fresh_v1/fixtures.jsonl`)

## V6 · Kiểm tra toàn luồng trên 30 biến thể

V5 đạt 26/30 và V6 đạt 30/30 với cùng PDF, cấu hình và bộ chấm. V6 dùng lại chỉ mục 30/30 lượt. Đã kiểm tra giá trị, từ chối và trang dẫn theo từng dạng câu. Đây là các ca tổng hợp đã dùng để sửa lỗi, chưa chứng minh hiệu quả trên paper mới. Chi tiết (`../data/benchmark/pipeline_repairs/general_qa/variants_v1/variant_audit.json`).

Khi chỉ hỏi một đối tượng thiếu dữ kiện, bỏ ý bổ sung chứa số nếu các dòng nguồn chứa số đều quy nó cho đối tượng khác. Giữ nguyên câu hỏi so sánh hoặc có nhiều ý. Không thay đổi điểm 268 câu của V5.

## Sau V5 · Chọn ô khi so sánh điểm phần trăm

Đã chạy lại bước trả lời từ PDF và kết quả tìm nguồn cũ. Nhánh tính trực tiếp áp dụng được 4/7 biến thể và đúng cả 4, gồm trường hợp tên hàng gần giống (22 thay vì 38 điểm phần trăm). Ba câu còn lại đã chạy qua luồng dự phòng ở V6. Chi tiết ô và trang (`../data/benchmark/pipeline_repairs/general_qa/variants_v1/points_replay.jsonl`).

## Sau V5 · Kiểm tra vòng lặp

Đọc lại vùng thuật toán từ PDF với kết quả tìm kiếm đã lưu. Bộ theo dõi biến xử lý được lệnh ghi giá trị đơn, đạt 8/8 biến thể Code so với 7/8 trước đó. Đây là kiểm tra thành phần trên mẫu đã xem. Điểm V5 giữ nguyên. Các bước tính (`../data/benchmark/pipeline_repairs/general_qa/variants_v1/observe_replay.jsonl`).

## Quyết định sau V5

Biến thể V5 đạt 26/30 theo tiêu chí nghiêm ngặt (Table 6/7, Code 7/8, kiểm tra chứng cứ 13/15). Bảng có hàng gây nhiễu và lệnh ngoài vòng lặp vẫn sai. Hai câu thiếu dữ kiện đã từ chối đúng nhưng nhắc số của cấu hình khác nên bị loại. Bộ dò từ chối ban đầu bỏ sót cách diễn đạt ‘do not report’. Chi tiết (`../data/benchmark/pipeline_repairs/general_qa/variants_v1/paired_scope.json`).

Giữ V5 ở chế độ thử nghiệm. Table tăng từ 45 lên 53/58 nhưng Code đạt 45,5/66 và p95 của cả bộ là 59,51 giây, vượt hai lần đối chứng (26,83 giây). Bộ 36 câu đã dùng để phân tích lỗi. V5 đạt 30 điểm so với V3 chấm lại 31 điểm, chưa chứng minh cải thiện trên tài liệu mới.

## V5 · Biến thể · 30/30 câu thành công

Dùng lại chỉ mục 30/30 lượt mở PDF. Tổng thời gian kiểm tra và chuẩn bị PDF 1.7 giây.



Cập nhật 09:53 16/12. Còn 0 câu chưa ghi, 0 lỗi, 1 lượt chạm ngưỡng RAM. Đầu ra từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_variants_v5/predictions.jsonl`). Chưa tính điểm từ số câu chạy xong.

## V5 · Paper bổ sung · 30/36 điểm AI chấm

Dùng lại chỉ mục 14/14 lượt mở PDF. Tổng thời gian kiểm tra và chuẩn bị PDF 2.1 giây.

| Nhóm | Đối chứng | V3 đã lưu | V3 chấm lại | V5 | Đủ điểm và trang |
|---|---:|---:|---:|---:|---:|
| all | 24 | 28.5 | 31 | 30/36 | 28 |
| code | 8.5 | 10 | 10 | 10/12 | 10 |
| negative | 8 | 10 | 12 | 10.5/12 | 10 |
| table | 7.5 | 8.5 | 9 | 9.5/12 | 8 |

So với V3 đã lưu, 6 câu tăng, 2 giảm. Trộn thứ tự A/B để AI đọc lại 19 cặp khác nhau, giữ điểm cặp trùng. Đã xem kết quả các lượt trước nên việc chấm không độc lập hoàn toàn. Không sửa mốc V3 gốc. 28 câu đúng trọn vẹn. Đã kiểm tra giới hạn trang và 72 vùng PDF, 0 câu vượt giới hạn. Kiểm tra tọa độ chưa xác nhận từng ý.
p95 tìm nguồn và trả lời 27.60 giây. Có 2 lượt chạm ngưỡng RAM. Điểm theo paper (`../data/benchmark/pipeline_repairs/general_qa/paired_transfer_v3_v5/summary.json`). Điểm từng câu (`../data/benchmark/pipeline_repairs/general_qa/paired_transfer_v3_v5/scores.jsonl`).

## V5 · Hồi quy · 207/268 điểm AI chấm

Dùng lại chỉ mục 61/61 lượt mở PDF. Tổng thời gian kiểm tra và chuẩn bị PDF 30.1 giây.

| Nhóm | Đối chứng | V3 đã lưu | V3 chấm lại | V5 | Đủ điểm và trang |
|---|---:|---:|---:|---:|---:|
| all | 167 | 199 | 197.5 | 207/268 | 158 |
| code | 29 | 44.5 | 44 | 45.5/66 | 32 |
| math | 58 | 63 | 63 | 63/90 | 47 |
| negative | 32 | 46.5 | 45.5 | 45.5/54 | 31 |
| table | 48 | 45 | 45 | 53/58 | 48 |

So với V3 đã lưu, 21 câu tăng, 12 giảm. Trộn thứ tự A/B để AI đọc lại 126 cặp khác nhau, giữ điểm cặp trùng. Đã xem kết quả các lượt trước nên việc chấm không độc lập hoàn toàn. Không sửa mốc V3 gốc. 180 câu đúng trọn vẹn. Đã kiểm tra giới hạn trang và 482 vùng PDF, 0 câu vượt giới hạn. Kiểm tra tọa độ chưa xác nhận từng ý.
p95 tìm nguồn và trả lời 59.51 giây. Có 27 lượt chạm ngưỡng RAM. Điểm theo paper (`../data/benchmark/pipeline_repairs/general_qa/paired_test_frozen_v3_v5/summary.json`). Điểm từng câu (`../data/benchmark/pipeline_repairs/general_qa/paired_test_frozen_v3_v5/scores.jsonl`).

## V5 · AI chấm 98/120 điểm dev (81,7%)

V4 đạt 96/120. Có 4 câu tăng, 115 giữ điểm, 1 giảm do suy diễn dùng toàn bộ dữ liệu huấn luyện. Đúng trọn vẹn 86 câu, trong đó 81 câu đủ trang đích. Đã ẩn tên phiên bản khi chấm lại 26 cặp thay đổi, giữ điểm 94 cặp giống nhau. Đây là dev, chưa có điểm test V5.

| Nhóm | V4 | V5 |
|---|---:|---:|
| Table | 29,5 | 29,5/31 |
| Code | 23 | 23,5/27 |
| Negative | 15 | 16,5/22 |
| Math | 28,5 | 28,5/40 |

Điểm trung bình theo paper tăng từ 80.52% lên 81.94%. Hai paper tăng, mười giữ nguyên. Trung vị 10.02 giây, p95 51.40 giây trên lượt thành công. Chưa bật mặc định. Kết quả theo paper (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev_v5/dev_summary.json`).

## V5 · Đã chạy 120/120 câu (100.0%)

Code 27/27 · Math 40/40 · Negative 22/22 · Table 31/31

Còn 0 câu. Đã dừng do RAM 12 lượt. Kết quả từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev_v5/predictions.jsonl`). Điểm gần nhất của V4 là 96/120.

Cập nhật 16/12/2026 09:53 giờ Việt Nam. Đối chứng và thử nghiệm theo [kế hoạch](../plans/PLAN_TOI_UU_TONG_QUAT_TABLE_CODE_NEGATIVE.md).

Đã đối chiếu 34 ca vượt 50 trang và hash PDF. Do llm.py khác snapshot, chạy riêng bản hiện hành bật luật cũ, tắt Math review, giới hạn 200 trang trong tiến trình thử nghiệm. B0 giữ nguyên. Số ca sinh thành công chưa phản ánh điểm chất lượng.

| Tập | Nhóm | Đã ghi | Sinh thành công | Lỗi |
|---|---|---:|---:|---:|
| legacy_current_dev | table | 31/31 | 31 | 0 |
| legacy_current_dev | code | 27/27 | 27 | 0 |
| legacy_current_dev | negative | 22/22 | 22 | 0 |
| legacy_current_test_frozen | table | 58/58 | 58 | 0 |
| legacy_current_test_frozen | code | 66/66 | 66 | 0 |
| legacy_current_test_frozen | negative | 54/54 | 54 | 0 |
| generic_plain_dev | table | 31/31 | 31 | 0 |
| generic_plain_dev | code | 27/27 | 27 | 0 |
| generic_plain_dev | negative | 22/22 | 22 | 0 |
| grounded_v1_dev | table | 31/31 | 31 | 0 |
| grounded_v1_dev | code | 27/27 | 26 | 1 |
| grounded_v1_dev | negative | 22/22 | 20 | 2 |
| grounded_v2_dev | table | 31/31 | 31 | 0 |
| grounded_v2_dev | code | 27/27 | 26 | 1 |
| grounded_v2_dev | negative | 22/22 | 21 | 1 |
| grounded_v3_dev | table | 31/31 | 31 | 0 |
| grounded_v3_dev | code | 27/27 | 26 | 1 |
| grounded_v3_dev | negative | 22/22 | 22 | 0 |
| trial_control_transfer | transfer | 36/36 | 36 | 0 |
| trial_control_test_frozen | table | 58/58 | 58 | 0 |
| trial_control_test_frozen | code | 66/66 | 66 | 0 |
| trial_control_test_frozen | negative | 54/54 | 54 | 0 |
| trial_control_test_frozen | math | 90/90 | 90 | 0 |
| trial_candidate_transfer | transfer | 36/36 | 36 | 0 |
| trial_candidate_test_frozen | table | 58/58 | 58 | 0 |
| trial_candidate_test_frozen | code | 66/66 | 66 | 0 |
| trial_candidate_test_frozen | negative | 54/54 | 54 | 0 |
| trial_candidate_test_frozen | math | 90/90 | 90 | 0 |

Điểm dev AI theo thứ tự Table / Code / Negative. Tắt luật cũ 19 / 20,5 / 13,5. Bản V1 24 / 18,5 / 13,5. V2 đạt 24,5 / 20,5 / 16. V3 đạt 26,5 / 21 / 15, tổng 62,5/80. V3 thử tính bằng Decimal từ giá trị gốc theo ID ô. Bản V2 thử ưu tiên chữ ký hàm, ranh giới mã giả và yêu cầu dẫn bằng chứng gần nhất.

Điểm dev có luật cũ theo một lượt chấm AI là Table 30,5/31, Code 26,5/27 và Negative 21/22. Bản generic_plain tắt các nhánh đặc thù. Bản grounded_v1 thử đọc bằng chứng và kiểm tra mã nguồn trên kết quả truy xuất đã lưu. Cột lỗi bao gồm cả câu chưa giải được. Checkpoint local (`../data/benchmark/pipeline_repairs/general_qa/`).

## 36 câu trên 12 paper mới

Điểm AI sau rà soát. Đủ trang chỉ tính câu đúng hoàn toàn. Số câu tăng, giữ và giảm so với đối chứng cùng luồng.

| Nhóm | Đối chứng | V3 | Tăng / giữ / giảm | Đủ trang cũ → V3 | Từ chối nhầm cũ → V3 |
|---|---:|---:|---:|---:|---:|
| table (12) | 7.5 | 8.5 | 5 / 3 / 4 | 6 → 6 | 0 → 0 |
| code (12) | 8.5 | 10 | 4 / 7 / 1 | 6 → 10 | 0 → 1 |
| negative (12) | 8 | 10 | 4 / 5 / 3 | 8 → 7 | 0 → 0 |
| all (36) | 24 | 28.5 | 13 / 15 / 8 | 20 → 23 | 0 → 1 |

Chấm ẩn lần đầu V3 đạt 29,5. Đọc lại sau khi mở tên hai bản điều chỉnh xuống 28,5 do ba kết luận phụ sai và một nhãn thiếu vòng lặp. V3 tăng điểm ở 7/12 paper. Chưa có người kiểm tra độc lập. Giữ chế độ thử nghiệm vì có thêm một lần từ chối nhầm.

## 268 câu hồi quy

Điểm AI sau rà soát. Đủ trang chỉ tính câu đúng hoàn toàn. Số câu tăng, giữ và giảm so với đối chứng cùng luồng.

| Nhóm | Đối chứng | V3 | Tăng / giữ / giảm | Đủ trang cũ → V3 | Từ chối nhầm cũ → V3 |
|---|---:|---:|---:|---:|---:|
| table (58) | 48 | 45 | 9 / 37 / 12 | 45 → 38 | 1 → 0 |
| code (66) | 29 | 44.5 | 27 / 33 / 6 | 18 → 31 | 0 → 4 |
| negative (54) | 32 | 46.5 | 22 / 28 / 4 | 14 → 31 | 0 → 0 |
| math (90) | 58 | 63 | 21 / 53 / 16 | 38 → 49 | 8 → 7 |
| all (268) | 167 | 199 | 79 / 151 / 38 | 115 → 149 | 9 → 11 |

Đã đọc và chấm nội dung 268/268 cặp hồi quy ẩn tên. Đánh giá mức hỗ trợ của vùng dẫn được thực hiện riêng.

## 30 biến thể tổng hợp

Chấm AI biết tên phiên bản, chỉ tính đúng hoàn toàn. Đối chứng đạt 19/30, V3 đạt 22/30. Hai bản đều nhầm hàng có tên gần giống. V3 đúng 6/7 ca bảng, 1/8 ca thuật toán và 15/15 ca văn bản.
V3 xử lý đúng cả hai phía của 4/5 cặp đủ và thiếu dữ kiện. Đối chứng đúng 3/5. Cả hai tự đoán giá trị khi thiếu bước khởi tạo biến. V3 báo cả hai giá trị ở 3/3 ca xung đột, đối chứng 1/3.
Gemma 3 4B đã chấm phụ cả 304 cặp. Trên hồi quy, điểm trùng lượt chấm AI đầu ở 332/536 câu trả lời. Chưa dùng điểm Gemma để thay điểm chính.

## Thử theo dõi biến sau V3

Phát lại với dữ liệu truy xuất đã lưu. Nhánh mới xử lý đúng 7/8 ca mã giả, gồm 6 kết quả số và một lần nhận ra thiếu giá trị khởi tạo. Ca có thao tác không xác định được chuyển về luồng cũ. Đây là tập đã dùng để phát triển. Điểm V3 và kết quả 268 câu ở trên giữ nguyên.

## Kiểm tra Corpus C sau V3

Streamlit AppTest dùng Qwen thật đã kiểm tra 6 đường đi. Chọn một paper trả đúng dữ kiện chính cho bảng, mã giả và câu thiếu dữ kiện. Đổi paper hiển thị đúng PDF theo SHA-256. Khi tắt cờ, app quay về luồng cũ nhưng trả lời sai câu thử. Hỏi toàn kho dùng nguồn đánh số và từ chối câu thử. Đã sửa vùng dẫn bảng có nhãn La Mã và xác minh lại trên trang 9. Có cảnh báo ký tự PDF. 219 kiểm thử đạt. Chưa đo lại toàn bộ sau sửa.


## Đánh giá theo kế hoạch

Giữ V3 ở chế độ thử nghiệm. Ngoài Math đạt 136/178 so với 109/178 của đối chứng toàn luồng và 89,5/178 của B0 dựng lại. Đích là 139/178. Negative vượt đích 42 điểm. Table thiếu 0,5 và Code thiếu 7 điểm. Table giảm so với đối chứng và số lần từ chối nhầm trên cả bốn nhóm tăng từ 9 lên 11.
Điểm trung bình theo paper tăng từ 61,41% lên 74,38%, có 19/24 paper tăng. P95 tìm nguồn và trả lời là 26,83 giây và 30,01 giây. Trung bình kể cả lần thử lại là 9,40 và 15,23 giây. Có 29 và 36 lần chạm ngưỡng 1 GiB tương ứng, cả hai hoàn thành 268 câu.
Trong các câu đúng đủ và đủ trang, 49 câu đối chứng và 141 câu V3 có vùng phóng to chứa bằng chứng theo phép kiểm tra văn bản. Tổng 199 câu trả lời có vùng để xét, 159 khớp trọn trích đoạn chuẩn theo cụm 8 ký tự, 40 trường hợp khớp một phần được AI đọc lại và giữ 31. Đây là độ phủ của vùng, không xác nhận mọi kết luận phụ. Câu chỉ dẫn trang không có vùng không được tính.
Đã dùng lỗi của bộ 36 câu để sửa bộ đọc sau V3. Từ thời điểm này bộ đó chỉ dùng kiểm tra hồi quy. Cần tập mới để xác nhận trước khi phổ biến bản sửa. Hướng dẫn bật và tắt (`../README.md#thử-nghiệm-kiểm-chứng-trên-một-paper`).

Đo sau V3 trên dev có bật theo dõi biến và đọc nhãn La Mã. Đã ghi 120/120 câu, gồm 40/40 Math.

## Chấm dev sau V3

AI chấm 91,5/120 điểm gồm 77 đúng, 29 một phần và 14 sai. Table 26,5/31, Code 22/27, Negative 15/22 và Math 28/40. Không thấy từ chối toàn câu ở 40 Math, vẫn có câu thiếu ý. Giữ điểm 79 câu trùng đáp án và trang. Câu Code tăng 1 điểm nhờ luồng dự phòng. Không có câu nào kích hoạt mô phỏng vòng lặp nên chưa thể quy điểm tăng cho tính năng này.
Chẩn đoán riêng trên 25 câu chưa trọn điểm ngoài Math bằng trích đoạn chuẩn. Qwen trả lời đủ ở 10/10 Negative, 4/8 Code và 0/7 Table. Việc thay ngữ cảnh có ích cho Negative. Với bảng, cần kiểm tra tiếp cách gắn nhãn hàng, cột và tính toán. Không cộng kết quả chẩn đoán vào điểm hệ thống. Dữ liệu từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/diagnostics.jsonl`).

## T3 · Đọc bảng trên dev

Qwen 3.5 4B, seed 45, tối đa 320 token, cùng lời nhắc. AI kiểm tra đủ ý theo rubric và loại câu bị cắt. Chọn 7 câu từng mất điểm và 3 câu đúng đầu tiên. Không đo truy xuất hay trích dẫn ở đây.

| Đầu vào | Đủ ý trên 7 câu khó | Giữ đúng trên 3 câu | Giây sinh trung bình | Bị cắt |
|---|---:|---:|---:|---:|
| Văn bản bảng đã lưu | 1/7 | 3/3 | 6,40 | 4 |
| OCR tiếng Anh nối từ | 1/7 | 0/3 | 7,78 | 6 |
| Ảnh vùng bảng 216 dpi | 5/7 | 3/3 | 7,32 | 1 |

Văn bản PDF thô có 27/27 lượt xuất hiện số cần kiểm tra, OCR có 26/27 và mất thêm 0,46 giây/câu. Đếm số không chứng minh đúng ô. OCR đọc 77.3 thành 771.3. Ảnh giúp phân biệt hàng 100K với 300K. Còn thiếu chênh lệch 4,2 điểm phần trăm ở table-0072 và câu table-0100 bị cắt. Có một lần chạm ngưỡng RAM 1 GiB khi chạy ảnh, đã tải lại model và tiếp tục từ checkpoint. Thời gian chỉ tính lượt thành công.

Chạy lại bằng `python -m scripts.general_qa_table_probe --mode vision`, thay vision bằng text hoặc ocr cho hai đối chứng. Đánh giá từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/table_reader_review.jsonl`). Đây là mẫu chẩn đoán đã chọn theo lỗi.

Mở rộng ảnh bằng `--mode vision --all-dev` trên 31 vùng đã truy xuất. AI đánh giá đủ nội dung 27/31, trung bình 5,00 giây sinh/câu thành công. Phục hồi 5/7 và giữ 22/24 câu từng đúng. Hai lỗi mới là chọn nhầm giá trị F1 ở table-0017 và nhầm % với điểm phần trăm ở table-0074. Thêm một lần dừng vì RAM rồi tiếp tục. Chưa tính thời gian truy xuất, mở PDF hay kiểm tra trích dẫn. Chưa bật mặc định.

### Kết hợp ảnh và văn bản
Chạy `python -m scripts.general_qa_table_probe --mode hybrid --all-dev` trên vùng đã lưu. AI chấm 26/31 đủ ý, so với 27/31 khi chỉ dùng ảnh. Lời nhắc cũng thay đổi nên chưa thể tách riêng tác dụng của văn bản. Có 31/31 trang trùng nhãn, vùng nằm trong trang, có chữ. Chưa xác nhận mọi kết luận bằng từng ô. Trung bình 3,45 giây/lượt thành công gồm đọc vùng và sinh, một lần dừng do RAM rồi tiếp tục.
Bước kiểm tra sau khi sinh đối chiếu hai số trong biểu thức trừ với hai vị trí duy nhất cùng hàng hoặc cột. Chạy lại đầu ra đã lưu sửa 1 phép trừ, đọc ngược đúng 2 ô nhưng vẫn thiếu điều kiện thời gian. Không tăng điểm câu này. Nhánh kết hợp vẫn chỉ dùng thử. Đối chiếu từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/table_hybrid_review.jsonl`).

### Thử đọc ảnh trong app
Cờ DEEPRESEARCH_TABLE_VISION bật riêng với GENERAL_QA và Qwen 3.5 4B. Phát lại 31 phản hồi đã lưu cho vùng bảng dev, 29 được nhận với trang khớp nhãn, 2 bị cắt chuyển sang V3. Chưa đo điểm toàn luồng cho cấu hình này.
Streamlit AppTest trên Corpus C ghi trong corpus_check_vision.jsonl. Đủ 6 ca kiểm tra định tuyến sau khi chạy lại ca đổi paper do chạm ngưỡng RAM 1 GiB. Đã kiểm tra riêng việc đổi paper trong cùng phiên ở corpus_check_vision_switch.jsonl, hai PDF có hash khác nhau và khớp từng nguồn. Bảng II trả đúng 9,1 × 10⁻¹⁸ và mở trang 9. Trường hợp thiếu dữ liệu ở bảng này chuyển về V3. 228 kiểm thử đạt. Giữ cờ tắt mặc định.

### Kiểm chứng từng ý trên dev
Đã xử lý 120/120 câu, 119 phản hồi có cấu trúc và liên kết nguồn hợp lệ. 27 câu có thêm dòng phụ thuộc trong thuật toán. Đây là số lượt xử lý, chưa phải số câu đúng.
Chạy `python -m scripts.general_qa_shadow` với bản nháp đã lưu, tìm bổ sung trong PDF và yêu cầu Qwen đối chiếu từng ý. Không dùng nhãn khi sinh. Không thay đổi câu trả lời trong app. Từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/shadow_review.jsonl`).

| Nhóm | Số câu | Có ý thiếu hoặc mơ hồ | Mọi ý thiếu hoặc mơ hồ | Đủ trang đích |
|---|---:|---:|---:|---:|
| code | 27 | 2 → 1 | 1 → 0 | 25 → 25 |
| unanswerable | 22 | 19 → 14 | 12 → 11 | 11 → 11 |
| table | 31 | 0 → 0 | 0 → 0 | 31 → 31 |
| math | 40 | 3 → 2 | 0 → 1 | 34 → 34 |

Trái là bản nháp, phải là lượt kiểm chứng. Trung bình thêm 7.65 giây/câu, gồm 7 lần thử lại tự động do RAM và chưa tính lần dừng trước khi bổ sung tự thử lại. Có một phản hồi Code không hợp lệ. Hai bản nháp dự phòng thiếu nhãn từng ý. Nhãn tự khai có thể khác nội dung thực tế và đủ trang chưa chứng minh đủ căn cứ.
Không bật mặc định. Lượt kiểm chứng sửa được nhầm lẫn tổng và số từng nhóm nhưng vẫn suy đoán cách xử lý trạng thái kết thúc và cách chuẩn hóa. Một phép tính Math bị từ chối vì kết quả không được viết sẵn trong đoạn trích. Ưu tiên kiểm tra độc lập điều kiện và toán hạng trước khi dùng bản nháp. Thống kê (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/shadow_summary.json`).

### Trả lời độc lập từ PDF
Đã xử lý 120/120 câu. Cùng Qwen và các trang truy xuất ban đầu. Chỉ gửi câu hỏi, trích đoạn và dòng phụ thuộc. Không truyền câu trả lời cũ hoặc nhãn. Kết quả từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/independent_review.jsonl`).

| Nhóm | Ý trích khớp vùng PDF | Câu khớp mọi ý | Câu đổi quyết định thiếu |
|---|---:|---:|---:|
| code | 51/81 | 8/27 | 11 |
| math | 48/118 | 9/40 | 18 |
| unanswerable | 32/61 | 4/22 | 5 |
| table | 47/84 | 9/31 | 8 |

Chỉ 30/120 câu có trích đoạn khớp PDF cho mọi ý. Trong 42 câu đổi trạng thái thiếu hoặc mơ hồ, 35 câu có ít nhất một ý không khớp vùng trích. Khớp nguyên văn vẫn có thể suy sai, ví dụ trích bước tối ưu minibatch để kết luận cách chuẩn hóa. Không tự thay đáp án, không tính các con số này là điểm đúng.
Trung vị 7.90 giây, p95 30.56 giây. Lượt đầu 15.89 giây, khi đã nạp trung bình 7.89 giây. 8 lần ngắt do RAM rồi thử lại. Thấp nhất 0.90 GiB trống. VRAM toàn GPU cao nhất trong các mẫu 3668 MiB, bắt đầu đo sau khi khởi chạy.
Tái lập với `python -m scripts.general_qa_shadow --independent` và `python -m scripts.general_qa_independent_report`. Kiểm tra từng ý (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/independent_checks.jsonl`). Cờ số và đơn vị chỉ để rà soát, vì kết quả tính toán có thể không xuất hiện nguyên văn.

### Chọn dòng PDF bằng ID
Đã xử lý 120/120 câu. Đầu ra (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/line_review.jsonl`). Mỗi ID nội bộ trỏ đến một dòng có tọa độ. ID hợp lệ chưa đảm bảo câu trả lời đúng.

| Nhóm | Mọi dòng mở đúng | Đủ trang chuẩn | Mỗi ý trùng đoạn chuẩn |
|---|---:|---:|---:|
| code | 26/27 | 25 | 24 |
| math | 40/40 | 32 | 23 |
| unanswerable | 22/22 | 10 | 15 |
| table | 31/31 | 30 | 16 |

Đã mở lại các dòng nguồn cho 134 ý. 119 câu hợp lệ, 1 phản hồi Code lỗi. Trung bình 6.93 giây, p95 24.93 giây, 8 lần ngắt do RAM và chạy lại. Trùng đoạn chỉ yêu cầu 8 ký tự liên tiếp sau chuẩn hóa ở đúng trang, chưa chứng minh suy luận.
Rà soát Code và Negative thấy chọn đúng hai phép gán nhưng vẫn nhầm tên tham số, suy diễn chuẩn hóa từ kích thước batch. Giữ bộ đọc dòng ngoài app. Thử đọc nhãn trong khai báo hàm trên 120 bộ nguồn đã lưu, kích hoạt 1 lần và lấy đúng hai nhãn. Chưa đủ mẫu để kết luận mức tăng.
Lệnh thử `python -m scripts.general_qa_shadow --lines` và `python -m scripts.general_qa_line_report`. Đối chiếu từng ý (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev/line_checks.jsonl`).

### Kiểm tra khi bỏ dữ kiện
Kiểm tra lại 15 PDF văn bản tổng hợp, gồm 3 chủ đề và 5 biến thể. Đã kiểm hash và xác nhận bản thiếu bỏ đúng dòng chứa giá trị. Chấm đầu ra lưu trước khi thêm cờ giới hạn kết luận.
| Phiên bản | Đủ | Báo thiếu | Cả cặp đạt nghiêm ngặt | Phụ lục | Nêu cả hai giá trị xung đột | Sửa tiền đề |
|---|---:|---:|---:|---:|---:|---:|
| control | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 3/3 |
| candidate | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 3/3 |
| scoped_replay | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 3/3 |
| v5 | 3/3 | 3/3 | 1/3 | 3/3 | 3/3 | 3/3 |
| v6 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |

Không có từ chối nhầm ở 3 câu đủ dữ kiện mỗi bản. Bản thử nêu đúng việc thiếu số mẫu nhưng suy đoán có thể giống cấu hình khác ở 1/3 câu bị xóa dữ kiện. Vì vậy chỉ 2/3 cặp qua tiêu chí nghiêm ngặt, tiêu chí này loại cả trường hợp nhắc số của cấu hình khác. Kết quả từng cặp (`../data/benchmark/pipeline_repairs/general_qa/variants_v1/paired_scope.json`).
Đã thêm cờ DEEPRESEARCH_SCOPE_AUDIT để ghi phạm vi trích đoạn và phát hiện trang thiếu lớp chữ. Cờ chưa xử lý được mọi suy đoán và chưa được đánh giá lại toàn luồng.

### V4 · Kiểm tra toàn luồng trên dev
Đã ghi 120/120 câu. Bật đọc ảnh bảng, nhãn tham số, theo dõi vòng lặp và giới hạn kết luận. Đầu ra (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev_v4/predictions.jsonl`).
Phát lại câu thiếu số mẫu đã loại suy đoán nhưng vẫn nêu số đối chứng đúng nguồn nên điểm cặp nghiêm ngặt vẫn là 2/3. PDF thử bảng nhiều trang đã trả đúng 0,18 và −0,10, trích riêng trang 1 và 3 bằng Qwen.

**AI chấm V4 trên dev đạt 96/120 so với 91,5/120 trước đó.** Có 83 câu trọn điểm, 74 câu trọn điểm kèm đủ trang. 7 câu tăng và 1 giảm. Kết quả truy xuất khớp 120/120. Đây là dev, chưa cập nhật điểm test.

| Nhóm | Trước | V4 |
|---|---:|---:|
| Table | 26,5 | 29,5/31 |
| Code | 22 | 23/27 |
| Negative | 15 | 15/22 |
| Math | 28 | 28,5/40 |

Thời gian lượt thành công trung bình 10.99 giây, p95 31.42 giây, 14 lượt dừng vì RAM. Chấm từng câu (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev_v4/reviews.jsonl`). Chưa bật mặc định.
Table mất nửa điểm do diễn đạt phần trăm và điểm phần trăm. Sau khi chấm, đã chặn dùng ảnh đơn khi câu hỏi tham chiếu thêm mục khác. Phát lại quyết định chọn nhánh trên 34 ca ảnh, một câu chuyển về đọc nhiều đoạn. Chưa cộng điểm cho thay đổi này.

### Tìm bổ sung sau V4
Mô phỏng thêm 5 đoạn vào danh sách nguồn trên 120 câu, sau đó chạy lại hàm trả lời với kết quả truy xuất ban đầu cho 23 câu từng có ý thiếu hoặc mơ hồ. Hai cột đo hai việc khác nhau.

| Nhóm | Danh sách chứa đủ trang | Trả lời trích đủ trang sau khi chạy lại |
|---|---:|---:|
| math | 37 → 39 trên 40 | 2 → 2 trên 3 |
| code | 25 → 27 trên 27 | 2 → 2 trên 2 |
| table | 31 → 31 trên 31 | Không có ca |
| unanswerable | 14 → 20 trên 22 | 9 → 16 trên 18 |

Tìm thêm trung bình 0.21 giây. Chạy hàm trả lời trung bình 18.82 giây, gồm cả 2 lần dừng do RAM và thử lại. Thử riêng lời nhắc mới có 9/23 phản hồi không hợp lệ, không dùng lời nhắc này.
Đã phân biệt cách xây dựng và nơi công bố danh sách query, cùng phạm vi đo recall. Vẫn còn suy diễn về mẫu số từng nhóm và phạm vi dữ liệu huấn luyện. Giữ cờ tắt mặc định. Đây là độ phủ nguồn, chưa cập nhật điểm V4. Thống kê (`../data/benchmark/pipeline_repairs/general_qa/trial_candidate_dev_v4/supplement_summary.json`).
