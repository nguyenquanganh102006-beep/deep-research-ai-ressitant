# Tổng hợp dataset benchmark

**Bản tổng hợp lập ngày 23/10/2026; trạng thái file SciCode được đối chiếu lại ngày 12/11/2026 — Asia/Saigon.** Các đường dẫn dữ liệu bên dưới tính từ project root `deep-research-ai-ressitant/`. Đây là bản tổng hợp dữ liệu và hướng dẫn sử dụng, không phải báo cáo điểm model.

## 1. Tổng quan và trạng thái

| Bộ dữ liệu | Quy mô local đã kiểm tra | Mục đích | Trạng thái |
|---|---|---|---|
| QASPER v0.3 | 5.049 QA / 1.585 paper | Paper text QA, paragraph evidence retrieval | Đã nhập, giữ annotation và split gốc; validation đạt |
| PDF QA `curated_v1` | 500 QA / 46 PDF | Math, algorithm/code, bảng, abstention, citation theo trang | Đã freeze; audit đạt; AI-reviewed |
| LitQA2 / LAB-Bench | 199 QA công khai | Literature retrieval và science QA | Đã tải đủ subset và kiểm checksum; chưa tích hợp runner |
| SciCode | 80 bài chính: 15 dev + 65 test; 341 `sub_steps` trong snapshot | Scientific code generation | Đề và source harness đã tải; file kiểm thử số chưa hoàn tất |
| SPIQA | Không sử dụng | — | Đã bỏ theo yêu cầu; thư mục local không còn tại lần kiểm tra này |

**Hai track chính đã chốt có 5.549 QA**, tương ứng 1.630 nhóm paper duy nhất. Có paper chung giữa hai track, nhưng không có nhóm paper bị chia sang nhiều split. Con số này không cộng LitQA2 hoặc SciCode. LitQA2 là nguồn bổ sung 199 QA; SciCode đếm theo bài chính/subproblem, không cộng thành một tổng QA chung hoặc gộp điểm với các track khác.

Manifest chính **dataset_manifest.json** chỉ mô tả hai track đã freeze. Nguồn bổ sung có manifest riêng. Không xem trường `complete: true` trong manifest đề SciCode là bằng chứng toàn bộ bộ kiểm thử SciCode đã sẵn sàng.

## 2. QASPER — paragraph-level paper QA

**Nguồn:** [allenai/qasper](https://huggingface.co/datasets/allenai/qasper), Dasigi et al., 2021. License theo dataset card: **CC BY 4.0**.

| Split chính thức | QA | Paper |
|---|---:|---:|
| Train | 2.593 | 888 |
| Dev | 1.005 | 281 |
| Test | 1.451 | 416 |
| Tổng | 5.049 | 1.585 |

- Paper NLP tiếng Anh; giữ câu hỏi, mọi annotation, đáp án và evidence gốc. Không chọn riêng annotation thuận lợi cho model.
- `answerable: null` ở cấp tổng hợp thể hiện bất đồng annotator; không đổi thành câu unanswerable. Có 246 câu bất đồng trong dữ liệu đã nhập.
- Evidence gắn với đoạn/element/section; **không có ground truth trang PDF**. `page` và `pdf_sha256` để null, không tự suy ra.
- 427 evidence chưa ghép được element được giữ nguyên và đánh dấu `unmapped`: train 142, dev 77, test 208. Đây là số evidence, không phải số câu bị loại.
- Marker `FLOAT SELECTED:` chỉ được bỏ khi đối chiếu caption; quote nguồn vẫn giữ. Baseline hiện chỉ tính retrieval trên annotation answerable có mapping evidence đầy đủ; phải báo mẫu số và số loại trừ.

**File dùng trực tiếp:**

| Đường dẫn dưới `data/benchmark/external/qasper/` | Nội dung |
|---|---|
| `train.jsonl`, `dev.jsonl`, `test.jsonl` | Nhãn QA và toàn bộ annotations cho evaluator |
| `documents_train.jsonl`, `documents_dev.jsonl`, `documents_test.jsonl` | Nội dung paper làm đầu vào retrieval; không chứa nhãn QA |
| `raw/` | Archive và JSON upstream gốc |
| `manifest.json` | Nguồn, số lượng, checksum |
| `validation.json` | Kiểm tra bảo toàn nguồn, split, ID, evidence mapping, checksum |

Chỉ index các file `documents_*.jsonl`; không index file nhãn QA. Runner hiện là single-paper open-book paragraph retrieval, chưa phải tìm paper trên toàn kho. Hit/Recall/MRR/nDCG của runner không phải official QASPER answer F1 và không đo citation theo trang.

## 3. PDF QA tự xây — `curated_v1`

**Phiên bản:** `1.0-ai-reviewed`. **Nguồn nhãn:** AI tạo và đối chiếu PDF; agent Luna max và agent điều phối có provenance riêng. **Không phải human-reviewed/expert gold.** Việc thay người duyệt bằng agent đã được người dùng cho phép; không xem đó là hoàn tất gate human review trong plan.

### Quy mô và split

| Category | Train | Dev | Test khóa | Tổng |
|---|---:|---:|---:|---:|
| Math/equation | 20 | 40 | 90 | 150 |
| Code/algorithm | 57 | 27 | 66 | 150 |
| Table/result | 11 | 31 | 58 | 100 |
| Unanswerable/ambiguous | 24 | 22 | 54 | 100 |
| Tổng | 112 | 120 | 268 | 500 |

46 PDF được cố định phiên bản/hash. Ngôn ngữ câu hỏi/đáp án: **380 tiếng Việt, 120 tiếng Anh**; paper nguồn chủ yếu tiếng Anh, tập trung ML và các phương pháp nổi tiếng. Không đại diện toàn bộ khoa học, PDF scan/OCR hoặc repository code.

### Nhãn và evidence

| Trường/nhóm trường | Ý nghĩa |
|---|---|
| `question_id`, `dataset_source`, `dataset_version`, `track`, `split` | Định danh và phiên bản đánh giá |
| `paper_ids` | Đúng paper/version được dùng |
| `category`, `subtype`, `difficulty`, `language` | Nhóm năng lực, dạng câu, độ khó, ngôn ngữ |
| `question`, `reference_answer`, `answerable` | Câu hỏi, đáp án tham chiếu, khả năng trả lời |
| `evidence[]` | Paper ID, SHA-256 PDF, trang PDF **1-based**, section/element, quote nguyên văn |
| `expected_reasoning_checks` | Rubric các ý cần kiểm tra; không thay bằng so khớp chuỗi đơn thuần |
| `review_status`, `reviewer_id`, provenance/thời gian | Lịch sử AI review và giới hạn xác minh |
| `absence_review` khi áp dụng | Phạm vi/từ khóa/phương pháp kiểm thông tin thiếu hoặc mơ hồ |
| `latex_reference`, metadata phụ khi có | Biểu diễn hỗ trợ; không mặc định là LaTeX do chuyên gia xác nhận |
| `source_page_text_path`, `source_page_text_sha256` trong evidence | Sidecar nguồn và checksum để tái kiểm tra |

Math kiểm công thức, ký hiệu, giả định và suy luận. Code kiểm pseudocode/thuật toán trong paper, **không chứng minh implementation chạy đúng**. Table kiểm hàng/cột, metric, đơn vị và protocol. Negative gồm thiếu thông tin hoặc nhiều setting khiến không có một đáp án duy nhất. Tiền đề sai nhưng sửa được bằng nguồn vẫn là answerable; thiếu thông tin không đồng nghĩa giá trị bằng 0.

### Review và kiểm định

- 500 câu có primary AI source review. **128/500 câu (25,6%)** có AI khác tác giả kiểm tra độc lập: 50 math, 38 code, 23 table, 17 negative.
- Receipt hiện hành đều pass, không stale/unresolved. Đây là mẫu kiểm tra có chủ đích, không phải mẫu ngẫu nhiên để ước lượng tỷ lệ lỗi toàn dataset.
- Kiểm schema, ID/câu hỏi trùng, hash/version PDF, số trang, quote khớp text đúng trang sau NFKC + bỏ whitespace **giữ phân biệt hoa/thường**; các kiểm tra này không tự bảo đảm mọi suy luận đều đúng.
- Có **210 text sidecar trang nguồn**, checksum byte đã đối chiếu. Text sidecar không thay ảnh PDF khi kiểm công thức hoặc bảng.
- Snapshot annotation khớp staging đã ký. Sự cố ghi file trong curation đã phục hồi đủ và kiểm lại trước freeze; lịch sử nằm trong **AGENT_LOG.md**.

### File dùng trực tiếp

Tất cả dưới `data/benchmark/curated_v1/`:

| File/thư mục | Vai trò |
|---|---|
| `train.jsonl`, `dev.jsonl`, `test_frozen.jsonl` | Bộ QA phát hành; dùng các file này để benchmark |
| `papers.jsonl` | URL nguồn, version, đường dẫn local PDF và SHA-256 |
| `source_pages/` | Text sidecar của trang evidence |
| `annotations.reviewed.jsonl` | Snapshot annotation gốc để đối chiếu fingerprint receipt |
| `reviews/*_cross_review.jsonl`, `reviews/coverage.json` | Receipt và độ phủ độc lập còn hiệu lực |
| `audit.json` | Audit frozen và SHA-256 file phát hành/receipt |
| `audit_latest.json` nếu có | Kết quả tái kiểm tra sau freeze, không thay audit phát hành |
| `staging/` | Nguồn curation, không dùng thay split phát hành |
| `DATASET_CARD.md` | Chi tiết provenance, phương pháp, giới hạn |

PDF gốc có thể nằm trong `papers/` hoặc `staging/papers/`; lấy đường dẫn thực từ `papers.jsonl`. Chưa xác lập quyền phân phối lại toàn bộ PDF, nên giữ local và lưu URL/version/hash; trước công bố cần xem quyền PDF/trích đoạn.

`data/benchmark/gold_v1/` là **30 câu legacy Adam/FlashAttention**, đã dùng thử prompt và giữ dev; không cộng thêm vào 500 câu phát hành, không gọi là human gold.

## 4. LitQA2 — nguồn bổ sung literature QA

**Nguồn:** [futurehouse/lab-bench](https://huggingface.co/datasets/futurehouse/lab-bench), chỉ tải subset `LitQA2`, không tải bảy subset khác. License: **CC BY-SA 4.0** theo upstream. Revision cố định: `5c77cec648430f30611808808861eb86f81d5eaa`.

- **199 câu** trong public snapshot, ID duy nhất; public release không bao gồm phần private của tác giả.
- Dữ liệu thuộc literature/science QA có thiên hướng biology theo LAB-Bench; báo cáo riêng, không xem là cùng phân phối AI/ML PDF QA.
- Giữ nguyên `id`, `question`, `ideal`, `distractors`, `source`/`sources`, `key-passage`, `tag`, `version`, `is_opensource`, `subtask` và canary upstream.
- File: `data/benchmark/external/litqa2/raw/LitQA2/train-00000-of-00001.parquet`; card/LICENSE trong `raw/`; URL/revision/checksum trong `manifest.json`.
- Tên split upstream là `train`, nhưng giữ nguồn này **chỉ để đánh giá**, không dùng huấn luyện hoặc tune bằng đáp án. Không xóa canary.
- Đã đọc parquet và kiểm checksum. Chưa có runner tích hợp, chưa xác nhận tải paper/evidence ngoài các trường upstream, chưa đo khả năng multi-paper search. Không tự gán PDF page ground truth.

## 5. SciCode — nguồn bổ sung scientific coding

**Nguồn:** [SciCode repository](https://github.com/scicode-bench/SciCode) và [SciCode1/SciCode](https://huggingface.co/datasets/SciCode1/SciCode). License snapshot: **Apache 2.0**. HF revision: `4510f6a6aa27c43fad7b43da2c59602a86e88480`; source harness commit: `e3158ea011d4235245a547460d3688d7ccbf9900`.

- **80 bài chính**, chia **15 dev / 65 test**. Đếm thực tế **341 phần tử `sub_steps`** trong snapshot đã tải; khác số 338 subproblem mô tả trong README upstream. Khi báo cáo ghi rõ revision và cách đếm, không âm thầm sửa dữ liệu để khớp README.
- Nội dung có đề chính, input/output, dependencies, background, substeps và tests; giữ đúng những trường upstream cung cấp, không suy rằng mọi split đều có gold solution.
- Phạm vi nhiều lĩnh vực khoa học; đây là sinh chương trình, khác đọc pseudocode trong PDF. Không gộp pass rate với QA accuracy/retrieval.

| Đường dẫn dưới `data/benchmark/external/scicode/` | Trạng thái |
|---|---|
| `raw/problems_dev.jsonl`, `raw/problems_test.jsonl` | Đã tải, parse và kiểm checksum |
| `manifest.json` | Manifest các file HF đã tải |
| `source.zip`, `source_manifest.json` | Harness upstream đã cố định commit; archive hợp lệ; **chưa thực thi** |
| `test_data.h5` | Đã tải đủ: 1.049.345.865 byte; kích thước và SHA-256 khớp `test_data_manifest.json` |
| `test_data_manifest.json` | URL, kích thước và SHA-256 đã pin của file numeric test |

File numeric test chính thức đã tải đủ **1.049.345.865 byte**; SHA-256 trong manifest khớp file và chữ ký HDF5 hợp lệ. Source harness cũng đã tải đúng checksum và pin theo commit nêu trên. Harness chưa được thực thi, chưa xác nhận sandbox và chưa có pass rate. Khi đánh giá code cần sandbox cô lập, giới hạn tài nguyên và log lỗi; không chạy code sinh ra trực tiếp trong môi trường ứng dụng.

## 6. Quy tắc benchmark và chống leakage

1. Giữ riêng từng nguồn và báo cáo riêng từng task. Không tạo một điểm trung bình chung giữa QASPER, PDF QA, LitQA2 và SciCode.
2. Với hai track chính, split theo nhóm paper/các phiên bản; paper đã có trong QASPER giữ official split. Hai paper legacy đã dùng prompt được giữ dev. Không chia ngẫu nhiên QA cùng paper sang nhiều split.
3. Chỉ index tài liệu nguồn. Không index câu hỏi test, đáp án, rubric, evidence labels hoặc receipt. Oracle evidence là chế độ chẩn đoán có chủ đích, phải ghi riêng.
4. Dùng dev chọn prompt/chunking/retrieval. Chỉ chạy held-out test sau khi chốt cấu hình; không dùng điểm test để lặp tuning. Sửa nhãn sau freeze phải phát hành version mới.
5. Phân biệt single-paper open-book với multi-paper retrieval; paper có sẵn trong index không đồng nghĩa evaluator được phép đưa đáp án vào context.
6. Giữ nguyên bất đồng annotator, unmapped evidence, lỗi parse/retrieval; báo rõ mẫu số và loại trừ, không bỏ âm thầm các ca khó.
7. Review AI và audit tự động không phải xác nhận chuyên gia. Khi dùng làm kết quả nghiên cứu cần công khai provenance và giới hạn nhãn.

## 7. Đo gì và bằng cách nào

| Năng lực | Dữ liệu phù hợp | Metric/đánh giá |
|---|---|---|
| Paragraph retrieval | QASPER | Hit@1/5/10, Recall@K, MRR, nDCG; macro theo annotation answerable mapping đầy đủ |
| Page retrieval/citation | PDF QA | Metric trên trang PDF unique, citation có thực sự hỗ trợ claim; tách theo category |
| Math/algorithm/table QA | PDF QA | Đối chiếu `reference_answer` + rubric + PDF; không chỉ ROUGE/F1 |
| Abstention | 100 PDF negative và annotation QASPER phù hợp | Đúng từ chối/nhận diện ambiguity; kiểm phạm vi nguồn |
| Literature retrieval/QA | LitQA2 | Cần runner riêng theo protocol nguồn; hiện chưa đo |
| Scientific code generation | SciCode | Chỉ báo pass rate sau chạy tests trong sandbox; hiện chưa đo |
| Parser math/code/table | PDF và ảnh trang nguồn | Cần chấm layout/ký hiệu/thụt lề/hàng cột; quote-match không thay parser quality score |

Runner PDF có `oracle` (trang nguồn) và `no_retrieval` để tách lỗi reasoning khỏi retrieval; hai chế độ này không đo retrieval. Đáp án sinh ra vẫn mang trạng thái cần review rubric. Khi báo cáo lưu run ID, dataset/model/version, quantization, prompt/parser/embedding/retrieval config, checksum đầu vào, hardware, latency, lỗi và mẫu số.

## 8. Lệnh sử dụng hiện có

Chạy từ project root trong PowerShell. Các lệnh dưới đây là hướng dẫn; **không chạy thêm benchmark model để viết bản tổng hợp này**.

```powershell
# Kiểm định, không gọi model
.venv\Scripts\python.exe -m src.benchmark.validate
.venv\Scripts\python.exe -m src.benchmark.audit_curated
.venv\Scripts\python.exe data/benchmark/curated_v1/reviews/check_reviews.py
.venv\Scripts\python.exe -m unittest discover -s tests -p test_benchmark.py

# Retrieval dev QASPER
.venv\Scripts\python.exe -m src.benchmark.run_qasper --split dev --method bm25
# Có thể thay bm25 bằng dense hoặc hybrid

# Retrieval dev PDF; bắt đầu ít câu để kiểm môi trường
.venv\Scripts\python.exe -m src.benchmark.run_pdf --split dev --method bm25 --limit 10

# Sinh đáp án dev: cần Ollama/model và review rubric sau chạy
.venv\Scripts\python.exe -m src.benchmark.run_pdf --split dev --method hybrid --answer
```

Không chạy lại `audit_curated --freeze` để thay bộ test đã khóa. Runner PDF dùng split `test` để đọc `test_frozen.jsonl`. `--model` của runner mặc định `qwen3.5:4b`, nhưng cần đối chiếu cấu hình thực của đường gọi generation trước khi công bố model; tên tham số không tự chứng minh model thực chạy. Dense/hybrid có thể cần tải embedding nếu cache chưa có.

Kết quả runner nằm dưới `data/benchmark/evaluations/<run_id>/`; báo cáo tổng hợp hiện có ở **QUALITY_REPORT.md**. Điểm cũ chỉ áp dụng cho input/config/checksum của chính lần chạy, không tự coi là đánh giá đủ bộ mới.

## 9. Bằng chứng kiểm định và phần còn lại

| Bằng chứng | Nội dung |
|---|---|
| **Manifest chính** | Quy mô, split và SHA-256 của 5.549 QA hai track chính |
| **QASPER validation** | Bảo toàn annotation, official split, checksum, mapping |
| **PDF audit frozen** | 500 QA/46 paper, schema, nguồn, split, checksum |
| **AI review coverage** | 128 receipt còn hiệu lực, 0 stale/unresolved |
| **Extension validation** | Số lượng LitQA2/SciCode đã đọc thực tế |
| Manifest riêng `external/litqa2/` và `external/scicode/` | Revision, URL và checksum nguồn bổ sung |
| **Nhật ký agent** | Thao tác, lỗi, phục hồi và các bước chưa hoàn tất |

Đã có kết quả kiểm định hai track chính đạt và 7 test benchmark đạt trong lượt chốt dữ liệu trước đó. Lượt viết tài liệu này đối chiếu lại file thực tế; không coi việc đọc báo cáo cũ là một lần chạy lại toàn bộ tests.

**Phần còn lại:** hoàn tất/kiểm file numeric SciCode, chuẩn bị sandbox và runner nếu benchmark code generation; tích hợp protocol LitQA2 khi đánh giá literature QA; chấm đáp án/citation bằng rubric và mở rộng human/expert review nếu cần kết quả nghiên cứu. Model benchmark và mở rộng production corpus nằm ngoài công việc chốt dataset hiện tại. Không có dữ liệu SPIQA trong phạm vi sử dụng.

## 10. Các câu dev đã sửa và xác minh

Đối chiếu từng ID với kết quả ban đầu cho thấy **62 trong 120 câu dev đã được xác minh đúng nội dung và trang nguồn sau các đợt sửa**. Đây là toàn bộ 62 ca từng sai, đúng một phần hoặc lỗi kỹ thuật trong phiếu B0. B0 chấm 0 cho 36 câu và 0,5 cho 26 câu trong số này. B0 có 58 câu đúng hoàn toàn và đạt 71/120 điểm nội dung khi tính cả câu đúng một phần. Bảng này lưu các lượt xác minh từng ca. Kết quả chạy đồng loạt bản hiện tại được ghi ở mục 11. **Phiếu phân loại lỗi B0**

Câu hỏi, đáp án tham chiếu, mã paper và trang nguồn nằm trong **curated_v1/dev.jsonl**. Mở file và tìm ID theo cột đầu hoặc đi tới dòng ghi trong bảng. PDF gốc nằm trong **curated_v1/papers**, theo mã arXiv và phiên bản ghi trong từng bản ghi.

| ID | Dòng trong dev.jsonl | Kết quả sau sửa | Trang PDF | Biên bản |
|---|---:|---|---:|---|
| `table-0012` | 69 | Batch 8K dùng ít hơn 969.000 bước huấn luyện so với batch 256 | 6 | **App** |
| `table-0013` | 70 | Cùng 160GB, MNLI-m tăng 0,9 điểm từ 89,3 đến 90,2 | 7 | **App** |
| `table-0014` | 71 | SQuAD tăng 2,1 điểm, từ 87,3 lên 89,4 | 7 | **App** |
| `table-0015` | 72 | Điểm CoLA của RoBERTa single-task trên dev là 68,0 | 8 | **App** |
| `table-0061` | 85 | LDM-4-G với guidance scale 1,5 đạt FID 3,60 trên ImageNet | 7 | **App** |
| `table-0062` | 86 | LDM-4 đạt preference score 70,6% ở Task 2 của nhóm SR on ImageNet | 8 | **App** |
| `table-0063` | 87 | FID 1,50 | 9 | **App** |
| `table-0064` | 88 | LDM-4 200 bước đạt FID 35,80 trên OpenImages 512 × 512 | 22 | **App** |
| `table-0072` | 96 | 63,4% thấp hơn 67,6%, chênh 4,2 điểm phần trăm | 11 | **App** |
| `table-0073` | 97 | BoolQ hơn 23,2 điểm phần trăm | 13 | **Lượt gọi Qwen** |
| `table-0074` | 98 | TriviaQA tăng 0,5 điểm phần trăm | 14 | **Lượt gọi Qwen** |
| `table-0096` | 111 | 334M so với 18M, khoảng 18,5 lần, cùng 24 layer | 5 | **App** |
| `table-0097` | 112 | 89M → 64M và Avg 81,6 → 81,7 | 7 | **App** |
| `table-0099` | 114 | RACE tăng 5,2 điểm và MNLI giữ 87,8. ALBERT chạy 32 giờ, BERT chạy 34 giờ | 8 | **App** |
| `table-0100` | 115 | SQuAD2.0 F1 giảm 0,9 điểm và Avg tăng 0,7 điểm. Trang 7 xác nhận thứ tự F1/EM | 8 | **App** |
| `math-0062` | 2 | Đạo hàm sigmoid tại 8 khoảng 0,000335238. Độ dốc nhỏ làm suy giảm gradient truyền ngược và làm chậm quá trình học | 2 | **App** |
| `math-0064` | 4 | Giữ sức biểu diễn, γ bằng căn phương sai và β bằng kỳ vọng | 3 | **App** |
| `math-0065` | 5 | Trung bình 3, phương sai 8/3 và giá trị chuẩn hóa của x=5 khoảng 1,224745 | 3 | **App** |
| `math-0068` | 8 | 32 × 3 × 3 = 288 giá trị kích hoạt và một cặp γ, β trên bản đồ đặc trưng | 5 | **App** |
| `math-0069` | 9 | Với a > 0 và bỏ qua epsilon, BN((aW)u) = BN(Wu), nên đầu ra chuẩn hóa bất biến theo quy mô trọng số | 5 | **App** |
| `math-0070` | 10 | Tỉ số số bước 31,0/2,1 khoảng 14,76 lần. Phần mô tả của bài báo tóm tắt 14 lần | 7 | **App** |
| `math-0091` | 11 | Softmax cho 1/6, 1/2 và 1/3 | 3 | **App** |
| `math-0093` | 13 | LeakyReLU cho điểm −2 × 0,2 = −0,4 trước khi lấy mũ | 3 | **App** |
| `math-0096` | 16 | Lấy trung bình giữ 3 điểm mỗi nút, nối 4 head cho 12 điểm | 4 | **App** |
| `math-0097` | 17 | 1.000 × 16 × 8 + 3.000 × 8 = 152.000 trong biểu thức cận độ phức tạp | 5 | **App** |
| `math-0122` | 22 | Accuracy 0,80 cao hơn confidence 0,60. Nhóm thiếu tự tin và điểm nằm phía trên đường chéo | 2 | **App** |
| `math-0123` | 23 | ECE 9% | 3 | **App** |
| `math-0124` | 24 | MCE bằng 0,09 (9%), do nhóm thứ 2 quyết định | 3 | **App** |
| `math-0125` | 25 | Tổng NLL bằng −ln(0,8) − ln(0,25), khoảng 1,60944 nats | 3 | **App** |
| `math-0127` | 27 | 100 hệ số ma trận đầy đủ và 10 hệ số đường chéo | 6 | **App** |
| `math-0128` | 28 | Chia logit cho T=2 được 1,5 và 0,5, độ tin cậy khoảng 0,7311 và giữ lớp dự đoán | 6 | **App** |
| `math-0129` | 29 | Chia cho tổng 0,60 được [0,50, 0,25, 0,25], chọn lớp đầu với độ tin cậy 0,50 | 6 | **App** |
| `math-0130` | 30 | ECE giảm tuyệt đối 15,27 điểm phần trăm và giảm tương đối 92,38% | 6 | **App** |
| `math-0131` | 31 | Định lý khẳng định tồn tại mạng với 2n+d trọng số | 8 | **App** |
| `math-0133` | 33 | Với mọi k ≥ 2, tồn tại mạng ReLU độ sâu k, độ rộng O(n/k), O(n+d) trọng số biểu diễn mọi hàm trên mẫu n điểm trong d chiều | 14 | **App** |
| `math-0135` | 35 | Uniform stability đo độ nhạy khi thay một mẫu, chỉ xét thuật toán và bỏ qua đặc điểm dữ liệu cùng phân phối nhãn | 5 | **App** |
| `math-0136` | 36 | Hàng nhãn ngẫu nhiên với ba thiết lập đều tắt cho top-1 train 95,20% và test 0,11% | 13 | **App** |
| `math-0137` | 37 | Hệ XXᵀα = y và ma trận Gram | 9 | **App** |
| `math-0138` | 38 | Hessian là (1/n)Xᵀdiag(β)X, có định nghĩa βᵢ tại z = yᵢ. Hessian độc lập với w nên curvature giống nhau ở các nghiệm tối ưu | 9 | **App** |
| `math-0139` | 39 | Dùng wavelet làm chuẩn L2 tăng khoảng 220 → 390, test error giảm 1,2% → 0,6%. Chuẩn nhỏ nhất chỉ giải thích được một phần tổng quát hóa | 9 | **App** |
| `math-0140` | 40 | Train error luôn bằng 0, test/generalization error tiến tới 90% khi mức nhiễu nhãn tiến tới 1 | 5 | **App** |
| `code-0038` | 41 | p là Return và q là In-out | 5 | **App** |
| `code-0039` | 42 | Tính π = PreprocessModifiedWeights(G, p, q), rồi tạo G′ = (V, E, π) | 5 | **App** |
| `code-0040` | 43 | Vòng ngoài lặp r lần, vòng trong duyệt tất cả node | 5 | **App** |
| `code-0044` | 47 | Gọi StochasticGradientDescent(k, d, walks), gán cho f rồi trả về f | 5 | **App** |
| `code-0045` | 48 | Tiền xử lý xác suất chuyển tiếp, mô phỏng bước đi ngẫu nhiên, rồi tối ưu bằng SGD theo thứ tự tuần tự | 5 | **App** |
| `code-0046` | 49 | Tính trước xác suất chuyển tiếp để lấy mẫu node bằng alias sampling trong thời gian O(1) | 5 | **App** |
| `code-0060` | 53 | Hai tổng theo trạng thái và hành động, giữ trọng số ρ, xác suất π và advantage A | 3 | **App** |
| `code-0097` | 63 | Tỷ lệ PPO bằng xác suất hành động theo policy mới chia xác suất theo policy cũ, cùng trạng thái và hành động | 3 | **App** |
| `code-0100` | 66 | r(θold) = 1, tử và mẫu bằng nhau tại điểm bắt đầu tối ưu | 3 | **App** |
| `code-0101` | 67 | Policy surrogate và sai số value function, với entropy bonus tùy chọn | 5 | **App** |
| `negative-0025` | 89 | Bảng và phụ lục mô tả lựa chọn bắt buộc giữa hai ảnh, thiếu số lượt trả lời dùng để tính tỷ lệ. App dẫn thêm phương pháp trang 27 | 8 | **App** |
| `negative-0027` | 91 | Bảng 1 và 10 dùng 50k mẫu. Hình 6, 7 và 17 dùng 5k mẫu. Hai đoạn phương pháp ở trang 26 và 27 chưa nêu seed | 6 | **App** |
| `negative-0035` | 99 | Bảng thành phần MassiveText thiếu giấy phép cho từng tập con | 22 | **App** |
| `negative-0038` | 102 | Nguồn báo kết quả MMLU 5-shot thiếu nguyên văn prompt và thứ tự ví dụ | 11 | **App** |
| `negative-0039` | 103 | Đoạn so sánh Chinchilla cảnh báo rò rỉ dữ liệu có thể nâng điểm nhưng thiếu số câu trùng và tỷ lệ đo được | 10 | **App** |
| `negative-0059` | 105 | Chú thích trang 3 và 4 mô tả cách tạo 500.000 truy vấn, thiếu danh sách đầy đủ và nơi công bố danh sách | 3 | **App** |
| `negative-0064` | 110 | RN50x64 dùng 592 GPU V100 trong 18 ngày. Đoạn huấn luyện thiếu số điện năng và CO₂e | 5 | **App** |
| `negative-code-0012` | 116 | Trang 4 mô tả chuyển tiếp sau khi đi qua một cạnh. Mã giả trang 5 khởi tạo walk ở nút xuất phát và chưa cho quy tắc chọn t hay phân phối riêng | 5 | **App** |
| `negative-code-0016` | 118 | Đoạn line search thiếu giới hạn số lần thử | 14 | **App** |
| `negative-code-0017` | 119 | Algorithm 1 yêu cầu tính advantage và chưa nêu quy tắc bootstrap khi rollout bị ngắt bởi giới hạn thời gian | 5 | **App** |
| `negative-code-0018` | 120 | Algorithm 1 tính advantage rồi tối ưu surrogate theo minibatch, chưa nêu phạm vi chuẩn hóa advantage | 5 | **App** |

Có thêm các ca cải thiện nguồn hoặc vận hành. `table-0032` đã đúng 76,2% ở B0 và nay mở thêm ô bảng trang 7. `code-0063` qua lỗi vượt context trong lượt ảnh nguyên trang. `negative-0029` giữ kết luận thiếu dữ kiện của B0 và mở thêm đúng đoạn mô tả huấn luyện ở trang 7. **Biên bản AppTest của negative-0029**

## 11. Chấm lại toàn bộ 120 câu dev ngày 15/12/2026

Qwen 3.5 4B đạt **116/120 điểm nội dung (96,7%)**. Có **112 câu đúng hoàn toàn, 8 câu đúng một phần** và 0 câu 0 điểm. So với B0, 62 câu tăng điểm, 50 câu giữ nguyên và 8 câu giảm từ 1 xuống 0,5. Trên 112 câu mà cả hai lượt đều sinh được đáp án, tổng điểm tăng từ 71 lên 108.

| Nhóm | B0 | Lượt chấm lại | Đúng hoàn toàn ở lượt mới |
|---|---:|---:|---:|
| Code | 19,5/27 | 26,5/27 | 26/27 |
| Math | 20,5/40 | 37,5/40 | 35/40 |
| Table | 18,5/31 | 30,5/31 | 30/31 |
| Thiếu dữ kiện | 12,5/22 | 21,5/22 | 21/22 |
| **Tổng** | **71/120** | **116/120** | **112/120** |

| Chỉ số | B0 | Lượt chấm lại |
|---|---:|---:|
| Hoàn tất sinh đáp án | 112/120 | 120/120 |
| Dẫn ít nhất một trang trong nhãn nguồn | 86/120 | 113/120 |
| Dẫn đủ các trang trong nhãn nguồn | 78/120 | 108/120 |
| Vừa đúng hoàn toàn vừa dẫn đủ trang trong nhãn nguồn | 45/120 | 101/120 |

Các chỉ số trích dẫn so số trang với nhãn nguồn. Trang bổ sung có thể chứa bằng chứng phù hợp và cần đọc riêng để xác nhận mức độ hỗ trợ. Điểm nội dung dùng thang 1/0,5/0 của B0, do trợ lý chấm theo đáp án và rubric. 19 đáp án giữ nguyên nội dung sau khi bỏ ký hiệu trích dẫn được giữ điểm B0.

| ID giảm điểm | Lỗi còn lại |
|---|---|
| `code-0099` | Thiếu ý phép lấy min tạo cận dưới thận trọng cho PPO. |
| `math-0063` | Kết quả thế số bằng 2, biểu thức tổng quát viết sai mẫu số. |
| `math-0098` | Nhận ra các head chạy song song nhưng ghi hệ số 2 thay vì 6. |
| `math-0100` | Tính đúng 0,039 nhưng gọi micro-F1 là accuracy. |
| `math-0126` | Nêu công thức k/n và bỏ kết quả 9/12 = 0,75. |
| `math-0134` | Thiếu kết quả xấp xỉ 1 và hệ quả đối với cận tổng quát hóa. |
| `negative-0058` | Nêu tỷ trọng YFCC100M 3,7% nhưng thiếu tổng 400 triệu cặp và kết luận về phân rã theo nguồn. |
| `table-0019` | Lấy đúng 84,5 và 86,6 nhưng tính chênh lệch thành 1,9 thay vì 2,1 điểm. |

Lượt chạy dùng backend upload PDF với Qwen 3.5 4B Q4_K_M, seed 45, context 4.096, bật cả năm cờ cải tiến. Ba lần chạm sàn RAM 1 GiB được tiếp tục từ checkpoint. Đầu vào lúc sinh chỉ gồm câu hỏi và PDF, đáp án tham chiếu dùng ở bước chấm. Dev đã được dùng trong quá trình cải tiến. Lượt này chỉ đo dev. Kết quả bộ 268 câu test frozen nằm ở mục 12.

**Mỗi câu và lý do chấm** · **Đáp án gốc** · **Tổng hợp** · **Cấu hình và checksum**

## 12. Test frozen ngày 15/12/2026

Pipeline upload PDF hiện tại với Qwen 3.5 4B đạt **136,5/268 điểm (50,9%)** trên bộ frozen. Có **93 câu đúng hoàn toàn, 87 câu đúng một phần và 88 câu 0 điểm**. Trong 234 câu sinh được đáp án, điểm là **136,5/234 (58,3%)**. 34 ca bị từ chối ở bước upload được tính 0 điểm trong kết quả đầu-cuối.

| Nhóm | Điểm trên toàn bộ nhóm | Đúng hoàn toàn | Sinh được đáp án |
|---|---:|---:|---:|
| Code | 30/66 (45,5%) | 18 | 66/66 |
| Math | 52,5/90 (58,3%) | 31 | 90/90 |
| Table | 32,5/58 (56,0%) | 29 | 41/58 |
| Thiếu dữ kiện | 21,5/54 (39,8%) | 15 | 37/54 |
| **Tổng** | **136,5/268 (50,9%)** | **93** | **234/268** |

Ba PDF vượt giới hạn 50 trang của luồng upload.

| PDF | Số trang | Số ca bị từ chối |
|---|---:|---:|
| T5, `1910.10683v4.pdf` | 67 | 11 |
| GPT-3, `2005.14165v4.pdf` | 75 | 11 |
| PaLM, `2204.02311v1.pdf` | 83 | 12 |

Có 174/268 câu dẫn ít nhất một trang trong nhãn nguồn, 167/268 dẫn đủ trang nhãn và 81/268 vừa đúng hoàn toàn vừa dẫn đủ trang. Chỉ số trang đối chiếu với nhãn benchmark. Chẳng hạn `table-0002` dẫn đúng trang 8 nhưng lấy BLEU EN-DE 28,4 thay cho EN-FR 41,8. `math-0025` dẫn đúng trang và tính đúng mức giảm 850 GB, nhưng tính sai tỷ lệ phần trăm.

Lượt test dùng đúng model digest, seed, context, giới hạn sinh và các cờ pipeline của lượt dev. Mỗi câu có một kết quả chính thức. 15 lần chạm sàn RAM 1 GiB đã tiếp tục từ checkpoint. Thời gian backend trung vị là 5,245 giây trong các ca sinh được đáp án. Năm file dữ liệu audit giữ nguyên checksum, bao gồm bộ test frozen. Trợ lý chấm theo rubric 1/0,5/0, chưa có người duyệt độc lập. Kết quả mô tả backend upload trong cấu hình này. Lượt Phase 6 trước đây dùng giao thức cung cấp nguồn khác.

**Điểm và lý do từng câu** · **Kết quả chạy** · **Tổng hợp** · **Cấu hình và checksum**
