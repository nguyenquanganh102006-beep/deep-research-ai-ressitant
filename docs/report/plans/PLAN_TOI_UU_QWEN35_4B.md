> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Tối ưu Qwen 3.5 4B cho hỏi đáp PDF trên RTX 4050

Ngày 12/12/2026 · Trạng thái **Đã kiểm kê dữ liệu, chưa chạy tối ưu**.

## 1. Mục tiêu và phạm vi

Giữ nguyên qwen3.5:4b Q4_K_M đã thắng Phase 8. Tăng điểm trả lời có căn cứ trên một PDF được chỉ định, đặc biệt với công thức, thuật toán và bảng. Giữ khả năng từ chối khi thiếu thông tin, trích đúng trang và chạy ổn định trên RTX 4050 Laptop 6 GB.

Vòng này tối ưu cách app tìm, đóng gói bằng chứng và gọi model. Giữ nguyên trọng số, quantization và embedding. Không huấn luyện trên đáp án benchmark. Tìm kiếm toàn thư viện và so sánh lại các model nằm ngoài phạm vi.

- [Phase 8](../history/LOCAL_LLM_BENCHMARK_PROGRESS.md) ghi nhận 4B đạt 0,53125 trên 112 câu, Math 0,35.
- [Nghiệm thu app](../history/RTX_4050_ACCEPTANCE.md) ghi nhận 4B đạt 0,563 trên 16 ca, p50 pipeline 5,87 giây và p95 13,55 giây. Khi cố định bằng chứng, điểm là 0,625.
- Hai phép đo khác tập và cách cấp bằng chứng. Mọi mức tăng trong kế hoạch này phải so với cấu hình gốc chạy lại cùng câu, cùng điều kiện.

## 2. Khóa dữ liệu

Nguồn local trong data/benchmark/curated_v1/ phiên bản 1.0-ai-reviewed. Nhãn do AI đối chiếu, chưa được chuyên gia xác nhận.

| File | PDF | Math | Code | Table | Thiếu dữ kiện | Tổng | Mục đích |
|---|---:|---:|---:|---:|---:|---:|---|
| dev.jsonl | 12 | 40 | 27 | 31 | 22 | 120 | Phân tích lỗi và chọn cấu hình |
| test_frozen.jsonl | 24 | 90 | 66 | 58 | 54 | 268 | Đối chiếu lịch sử Phase 6 sau khóa |
| train.jsonl | 10 | 20 | 57 | 11 | 24 | 112 | Đã dùng làm held-out Phase 8, chỉ đối chiếu sau khóa |
| Tổng | 46 | 150 | 150 | 100 | 100 | 500 | Báo cáo hồi cứu |

- [x] Đếm trực tiếp 500 ID câu hỏi, 46 ID paper, không trùng ID giữa các tập. Dev gồm 90 câu Việt và 30 câu Anh.
- [x] Dev dài tối đa 48 trang. Có 34 câu thuộc 3 PDF test dài hơn 50 trang, tối đa 83 trang.
- [ ] Trước inference, xác minh SHA-256 của từng PDF theo papers.jsonl, số trang, liên kết câu với PDF và checksum split. Dừng khi sai dữ liệu, không tự thay phiên bản paper.
- [ ] Chỉ đưa câu hỏi và PDF vào pipeline. Cấm dùng ID, category, subtype, đáp án, trang chuẩn hoặc từ khóa từ nhãn để định tuyến hay tạo prompt. Đọc nhãn ở bước chấm riêng.
- [ ] Giữ giới hạn upload thật 50 trang. Chạy nhóm 34 câu dài trong tiến trình benchmark riêng với DEEPRESEARCH_MAX_PAGES=200 cho cả hai cấu hình. Báo riêng 466 câu trong giới hạn, 34 câu mở rộng và tổng 500. Không tuyên bố app mặc định xử lý đủ 500.

## 3. Tiêu chí chốt trước khi chạy

Các ngưỡng dưới đây là mục tiêu đề xuất cho vòng này. Lưu phiên bản tiêu chí trước B0. Không hạ ngưỡng sau khi xem kết quả.

| Chỉ số trên cùng 120 câu dev | Điều kiện để chọn bản mới |
|---|---|
| Điểm rubric trung bình theo câu | Tăng ít nhất 0,05 tuyệt đối so với B0, tương đương 6 điểm cộng dồn trên 120 câu |
| Từng nhóm và từng ngôn ngữ | Không nhóm nào giảm quá 0,03 tuyệt đối |
| Thiếu dữ kiện | Số câu bịa đáp án trên 22 câu không tăng, số từ chối sai trên 98 câu có đáp án không tăng |
| Trích dẫn | Tỷ lệ câu có đáp án được nguồn trích hỗ trợ không giảm, không có trang ngoài PDF |
| Hoàn tất | 120/120 có phản hồi hợp lệ, không OOM hay timeout |
| Chi phí | p95 pipeline khi cache ấm không quá 1,20 lần B0 trên cùng máy, tuân thủ ngưỡng RAM |

Giữ thang rubric và hướng dẫn chấm từ Phase 8. Tính trung bình trên toàn bộ ID, lỗi kỹ thuật nhận 0, báo riêng loại lỗi. Chênh lệch từng câu bằng điểm mới trừ điểm gốc. Báo thắng, hòa, thua, trung bình và khoảng tin cậy 95% từ 10.000 lần bootstrap theo cụm PDF, seed 45, lấy lại toàn bộ câu của mỗi PDF được chọn. Với 12 PDF và nhiều lần thử, CI dev chỉ mô tả độ ổn định. Nếu CI chứa 0, giữ bản mới ở trạng thái thử nghiệm. Không đạt điều kiện thì giữ B0.

## 4. Trình tự thực hiện

### P0 • Dựng bộ chạy có thể lặp lại

- [ ] Tạo scripts/run_qwen_optimization.py dựa trên scripts/run_app_acceptance_4050.py và bộ chấm Phase 8. Dùng đúng ingest_pdf_bytes, retrieve, needs_visual_evidence, render_evidence_pages và answer_question của app. Tách phần chấm khỏi phần sinh.
- [ ] Ghi manifest gồm git HEAD và hash thay đổi local, model digest, Ollama, GPU, phiên bản thư viện, cấu hình, prompt, seed, checksum PDF và split. Khóa seed 45 khi gọi Ollama cho cả hai nhánh, ghi rõ đây là điều kiện đo bổ sung.
- [ ] Lưu local tại data/benchmark/qwen35_4b_optimization/<run_id>/ gồm manifest.json, predictions.jsonl, traces.jsonl, reviews.jsonl, metrics.json. Ghi nối từng câu, chỉ resume khi manifest khớp. Giữ lịch sử lỗi và lần thử lại, không chọn câu trả lời tốt nhất giữa các lần chạy.
- [ ] Chạy tuần tự một model. Kế thừa ngưỡng Phase 8, RAM trống ít nhất 6 GiB ổn định 60 giây trước tải và dừng khi dưới 1 GiB lúc chạy. Theo dõi RAM, VRAM mỗi giây, thời gian từng bước, timeout, số token và lý do kết thúc. Khi dừng, lưu checkpoint, giải phóng model của lượt chạy và kiểm tra lại trước resume.
- [ ] Test cách ly nhãn, cache theo hash PDF và cấu hình index, trang đánh số từ 1, resume không trùng ID, lỗi không mất mẫu số. Chạy thử 8 câu dev cố định, mỗi nhóm 2 câu. Tách output thử khỏi lần đo chính.

### P1 • Đo B0 và lập bảng lỗi

- [ ] Chạy 120 câu với context 4096, num_predict 220, temperature 0,15, top_k 4, think=False. Giữ prompt và logic ảnh hiện tại. Mỗi câu bắt đầu phiên hội thoại trống. Đo ingest lạnh riêng, làm ấm index trước khi đo hỏi đáp, lưu thứ tự cố định.
- [ ] Lưu các đoạn tìm được, thứ hạng, trang thực sự vào prompt, ảnh gửi đi, phần bị cắt, câu trả lời và trang trích. Với 98 câu có đáp án, đo tỷ lệ tìm trúng ít nhất một trang chuẩn và đủ tất cả trang chuẩn ở cả bước truy xuất và sau đóng gói. Báo riêng trường hợp thiếu nhãn trang.
- [ ] Chấm ẩn tên cấu hình, đảo thứ tự A/B. Yêu cầu đối chiếu ý đúng, đơn vị, công thức và bằng chứng trên trang. Trang mở được chưa đủ để tính là hỗ trợ. Duyệt chéo 24 câu phân tầng và mọi bất đồng ảnh hưởng quyết định. Lưu lý do và nhãn AI-review.
- [ ] Phân mỗi lỗi theo nguyên nhân chính đầu tiên và ghi lỗi phụ nếu có. Thứ tự gồm đọc PDF, tìm sai trang, mất đoạn khi đóng gói, đọc sai ảnh hoặc ô, suy luận sai, bịa hoặc từ chối sai, trích sai, lỗi kỹ thuật. Tổng hợp theo nhóm, PDF và ngôn ngữ.
- [ ] Trên các câu dev sai có đáp án, chạy chẩn đoán bằng trang chuẩn, không đưa đáp án vào prompt. Báo số câu được cứu. Không tính lượt này vào điểm ứng viên. Ưu tiên sửa tầng có nhiều điểm mất và có thể phục hồi nhất.

### P2 • Thử từng thay đổi độc lập

Mỗi dòng so với B0, giữ nguyên các biến còn lại. Chỉ chạy khi P1 có lỗi tương ứng. Với thay đổi truy xuất, đo offline trên toàn dev trước. Với thay đổi sinh, sàng lọc trên 24 câu dev cố định từ trước B0, 6 câu mỗi nhóm. Chọn Math gồm 3 câu Việt và 3 câu Anh, ba nhóm còn lại chỉ có câu Việt. Toàn bộ 30 câu Anh của dev đều thuộc Math nên không suy rộng chênh lệch theo ngôn ngữ sang các nhóm khác. Ghi mọi kết quả kể cả thất bại.

| Mã | Thay đổi duy nhất | Cách kiểm tra |
|---|---|---|
| R1 | Tăng top_k từ 4 lên 6, giữ ngân sách prompt | Đếm trang được cứu và trang bị đẩy ra sau cắt |
| R2 | Xếp lại đoạn theo khớp số hiệu bảng, công thức, thuật toán xuất hiện trong câu hỏi | So thứ hạng và lỗi khớp nhầm số |
| E1 | Giữ tiêu đề hàng, cột, đơn vị và chú thích đi cùng ô bảng | Đếm lỗi chọn nhầm hàng, cột và điều kiện |
| E2 | Ưu tiên ảnh trang có công thức hoặc bảng khi Markdown mất cấu trúc | So độ chính xác, p95 và VRAM với cùng kết quả truy xuất |
| G1 | Đổi prompt để nêu dữ kiện kèm trang, kiểm tra biến, bước thuật toán, đơn vị và từ chối có lý do | So điểm, bịa, từ chối sai và trích dẫn |
| G2 | Tăng num_predict từ 220 lên 384 khi B0 bị cắt | Kiểm tra done_reason, câu thiếu kết luận và p95 |
| G3 | Hạ temperature từ 0,15 xuống 0 | So độ ổn định và điểm với cùng bằng chứng |

- [ ] Điều kiện kích hoạt trong app chỉ dựa trên câu hỏi và nội dung truy xuất được. Không tạo ngoại lệ riêng cho từng câu hoặc paper.
- [ ] So prompt và tham số sinh bằng cùng gói bằng chứng B0. Mọi ứng viên cuối phải chạy lại đầu cuối. Không dùng điểm trên 24 câu để công bố mức tăng.
- [ ] Chọn tối đa 3 thay đổi có tín hiệu tốt nhất để đo riêng trên 120 câu. Chỉ ghép các thay đổi có lợi, thử tối đa 2 cấu hình ghép. Nếu ngang điểm, ưu tiên ít thay đổi và p95 thấp hơn.

### P3 • Xác nhận và khóa

- [ ] Chạy lại B0 và ứng viên dẫn đầu với seed 46 và 47 trên cùng 120 câu. Báo từng seed và trung bình, yêu cầu mức tăng dương ở cả hai seed phụ. Kiểm tra lại các điều kiện chất lượng và chi phí ở mục 3 trên seed chính.
- [ ] Lưu cấu hình thắng, hash mã, prompt, kết quả và phương án quay lại B0. Nếu chưa đạt, giữ B0, ghi nguyên nhân và dừng vòng này trước khi mở hai tập còn lại.
- [ ] Sau khóa, chạy B0 và bản mới trên 268 + 112 câu với seed 45. Tái sử dụng dev seed 45 nếu hash cấu hình và dữ liệu khớp. Báo riêng từng split, nhóm dài, nhóm ngắn và trung bình có trọng số theo số câu. Không tính trung bình đơn giản của ba split.
- [ ] Nếu điểm tổng trên 380 câu ngoài dev giảm, có lỗi tài nguyên hoặc trích trang ngoài PDF, giữ B0 khi phát hành. Không lấy lỗi trên 380 câu để chỉnh rồi chấm lại như test mới. Muốn kết luận khả năng tổng quát hóa cần thêm PDF và câu hỏi chưa từng dùng.

### P4 • Đưa vào app và bàn giao

- [ ] Chỉ đổi mặc định sau khi vượt các điều kiện. Cho phép quay lại B0 bằng cấu hình. Chạy regression và bộ 16 ca RTX 4050 trên 4B, kiểm tra upload độc lập, tìm paper trong Catalog B, hỏi trong Corpus C và mở đúng trang. Kiểm tra 2B vẫn hoạt động khi người dùng chọn.
- [ ] Xuất docs/QWEN35_4B_OPTIMIZATION_REPORT.md gồm bảng B0 và bản mới, điểm từng nhóm, CI, lỗi còn lại, thời gian, RAM/VRAM, cấu hình tái lập và quyết định triển khai. Chỉ đưa báo cáo tổng hợp, mã và cấu hình vào Git.
- [ ] Nếu bằng chứng đã đủ mà model vẫn sai thường xuyên, đề xuất vòng fine-tune riêng với dữ liệu huấn luyện mới, tách theo paper. Không tái dùng 500 câu làm dữ liệu huấn luyện.

## 5. Thứ tự bàn giao

1. Bộ chạy, kiểm thử và kết quả thử 8 câu.
2. Báo cáo B0 đủ 120 câu và bảng nguyên nhân mất điểm trước khi sửa app.
3. Bảng từng thử nghiệm, kết quả lặp seed và quyết định khóa hoặc giữ B0.
4. Nếu có ứng viên đạt chuẩn, báo cáo hồi cứu 500 câu và kiểm tra app sau tích hợp.

## Kết quả thực hiện ngày 12/12/2026

| Phép đo | Kết quả |
|---|---|
| Xác minh bộ dữ liệu | Checksum và số trang khớp cho 46 PDF. Liên kết PDF hợp lệ cho 500 câu. |
| Truy xuất dev top_k 4 | 120/120 hoàn tất, đủ trang nguồn ở 90/98 câu có đáp án |
| Truy xuất dev top_k 6 | 120/120 hoàn tất, đủ trang ở 96/98. Phục hồi 6 câu, không mất ca nào. |
| Sinh thử trên RTX 4050 | 7/8 hoàn tất trong lượt đầu. Ca Table cuối chạm ngưỡng RAM 1 GiB và hoàn tất khi chạy riêng. |
| Baseline B0 | Đã khởi chạy kiểm tra tài nguyên. Chưa có điểm rubric. |

Hai lượt top_k đo các trang được truy xuất trước khi đóng gói prompt. Cần đo đầu cuối và chấm câu trả lời để quyết định cấu hình triển khai.

Kiểm tra ca math-0061 trên PDF gốc cho thấy trang 2 giải thích đúng thuật ngữ dù trang chuẩn trong nhãn là trang 1. Khi chấm chất lượng trích dẫn, kiểm tra nội dung trang thực tế trước khi kết luận. Số đo tìm lại đúng trang theo nhãn vẫn giữ nguyên.

Baseline B0 đã kiểm chứng nối tiếp checkpoint. Tại mốc 44/120 có 41 phản hồi hoàn tất và 3 lần dừng trong lúc sinh ở ngưỡng 1 GiB. Lượt tự tiếp tục giữ yêu cầu 6 GiB RAM trống ổn định trong 60 giây.

### Kết quả vòng thử seed 45

E2 ghi đủ 120 ID dev, gồm 112 phản hồi hợp lệ. Điểm nội dung sơ bộ 68/120 so với 71/120 của B0. Giữ B0 và dừng nhánh xác nhận E2 trước hai tập ngoài dev. Xem [báo cáo kết quả](../history/QWEN35_4B_OPTIMIZATION_REPORT.md).

R2 tăng độ phủ trang offline từ 90/98 lên 93/98, nhưng đạt 11,5/24 điểm ở lượt sinh so với 13,5/24 của B0. Giữ R2 ở mức thử nghiệm. R1 và G1 giảm điểm sàng lọc, G3 hòa, G2 chưa có câu bị cắt vì hết token để kích hoạt. E1 đã có phép đo độ phủ phát hiện bảng, còn thiếu trích xuất ô đáng tin cậy và lượt sinh. Chẩn đoán trang chuẩn đang chạy riêng, không dùng vào điểm ứng viên.

Đã hoàn tất lượt chẩn đoán trang chuẩn trên 45 ca dev. Điểm sơ bộ tăng 11,5 lên 26,5, 24 ca cải thiện và 14 đạt tối đa. Chi tiết và giới hạn đo ở báo cáo. Giữ dữ liệu chẩn đoán ngoài luồng ứng viên.

Ảnh nguyên trang đạt 10/24, có hai lỗi context và hai lỗi RAM. B0 lịch sử đạt 13,5/24. Bản thử chưa qua sàng lọc, giữ B0. E1 không tạo thay đổi prompt mẫu khi loại bảng có ô gộp sai. Chưa có biến thể đủ điều kiện để mở hai tập ngoài dev hoặc đổi mặc định app.

### Đối chiếu bàn giao

| Phần | Bằng chứng và trạng thái |
|---|---|
| P0 Bộ chạy | Có runner, manifest, checkpoint và smoke. Truy xuất 8/8; sinh 7/8 lần đầu, ca lỗi chạy thành công ở lượt riêng. Chưa có chuỗi RAM/VRAM đầy đủ cho mọi lượt. |
| P1 Baseline và chẩn đoán | B0 đủ 120 bản ghi, chẩn đoán trang chuẩn đủ 45 bản ghi. Đã kiểm tra nguồn mẫu 24 ca B0 một lượt; còn thiếu duyệt chéo độc lập và xác minh trích dẫn toàn dev. |
| P2 Thử biến thể | Đã đo R1, R2, E2, G1, G3 và ảnh nguyên trang. E1 đã thử đóng gói offline; G2 chưa có ca hết ngân sách sinh để kích hoạt. |
| P3 Xác nhận | Giữ B0 theo điều kiện dừng tại dev. Chưa có ứng viên qua ngưỡng để chạy seed phụ và 380 câu ngoài dev. |
| P4 Bàn giao | Báo cáo đã ghi tham số, kết quả, giới hạn đo và quyết định. B0 vẫn là cấu hình app. Kiểm thử tích hợp sau đổi mặc định phụ thuộc vào ứng viên đạt chuẩn. |
