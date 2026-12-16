> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Tiến độ B0 trên 268 câu test frozen

**2026-12-15 10:48 giờ Việt Nam · Đã chạy bù và chấm xong. B0 đạt 140/268 (52,2%).**

## Kết quả gốc với giới hạn 50 trang

| Mục | Tiến độ |
|---|---:|
| Ca ghi kết quả | 268/268 |
| Ca sinh được đáp án | 234 |
| Ca lỗi khi chạy | 34 |
| Ca đã chấm | 268/268 |
| Lần tiếp tục từ sàn RAM 1 GiB | 22 |

B0 đạt **124,5/268** điểm, bản mới đạt **136,5/268**. Chênh lệch bản mới trừ B0 là **12,0 điểm**.

Lượt này dùng bản dựng lại B0. Bốn ca kiểm tra trên dev khớp đáp án, đoạn truy xuất và trang ảnh của B0 đã lưu.

Checkpoint chạy (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/predictions.jsonl`) · Tiến độ chấm theo ID (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/decisions.jsonl`) · Đối chiếu mẫu dev (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/probe_comparison.json`)

## Đọc công thức trên 3 câu dev

Dùng cùng vùng ảnh đã chọn trước, Qwen 3.5 4B, seed 45. Chấm đáp án cuối riêng với độ chính xác của LaTeX.

| Câu | Đáp án cần có | Qwen đọc ảnh | UniMERNet Small ONNX → Qwen | RapidLaTeXOCR → Qwen |
|---|---|---|---|---|
| math-0063 | 2 | 1 | 1/2 | Từ chối tính |
| math-0091 | 1/6, 1/2, 1/3 | 1/3, 2/3, 0 | 1/4, 3/4, 1/2 | 1/4, 3/4, 1/8 |
| math-0137 | XXᵀα=y | Đúng | Đúng | Xα=y |

UniMERNet giữ đúng ký hiệu 3/3 sau khi bỏ khác biệt khoảng trắng. Qwen trả lời đúng 1/3 với ảnh và 1/3 với UniMERNet. Hai lỗi sau UniMERNet đều ở bước tính.

- BatchNorm phải tính (7−3)/√4 = 2. Qwen chép đúng biểu thức nhưng tính sai.
- Softmax có các trọng số chưa chuẩn hóa 1, 3, 2. Mẫu số là 6. Kết quả Qwen từ UniMERNet cộng lại bằng 1,5, vi phạm điều kiện tổng bằng 1.
- Rapid đọc đúng 1/3. Nó nhận sai μ và chỉ số ở BatchNorm, nhầm α thành Q và sai ký hiệu tổng ở softmax. Render 2× sửa được softmax nhưng 4× lại sai, BatchNorm vẫn sai ở cả hai. Với hệ phương trình, Rapid đọc đúng nhưng Qwen bỏ Xᵀ nên đáp án cuối đúng 0/3.

9 đáp án (`../data/benchmark/pipeline_repairs/formula_ab_20261215/answers.jsonl`) · UniMERNet (`../data/benchmark/pipeline_repairs/formula_ab_20261215/unimer.json`) · Rapid (`../data/benchmark/pipeline_repairs/formula_ab_20261215/rapid.json`)

## So sánh frozen

Bản mới tăng 12 điểm, gồm Table +7, Math +2, Code +0,5 và thiếu dữ kiện +2,5. Có 26 câu tăng, 228 hòa, 14 giảm. Hai lượt cùng bị chặn 34 câu do PDF vượt 50 trang. B0 dựng lại khớp 10/11 file nguồn, riêng llm.py khác checksum. Trợ lý chấm một lượt.

Chi tiết từng cặp (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/paired_reviews.jsonl`) · Tổng hợp (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/paired_summary.json`)

## Chạy bù B0

Chỉ nâng giới hạn lên 200 trang trong tiến trình chạy bù cho T5, GPT-3 và PaLM. Giữ nguyên 234 đáp án cũ. Kiểm tra trùng khớp 34 ID lỗi, hash PDF, model và tham số sinh. Ba lần tạm dừng ở sàn RAM 1 GiB đều tiếp tục thành công.

| Nhóm | Đúng trọn | Một phần | Sai | Điểm |
|---|---:|---:|---:|---:|
| Thiếu chứng cứ | 7 | 2 | 8 | 8/17 |
| Bảng | 7 | 1 | 9 | 7,5/17 |
| Chạy bù | 14 | 3 | 17 | 15,5/34 |
| B0 sau ghép | 97 | 86 | 85 | 140/268 |

Đã sinh đủ 268 đáp án. Trợ lý chấm một lượt theo đáp án tham chiếu, mỗi câu một phần được 0,5 điểm. Bản mới chưa chạy bù nên chưa thể đối chiếu trực tiếp với 140 điểm.

34 đáp án (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/retry200/predictions.jsonl`) · Chấm từng câu (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/retry200/combined/reviews.jsonl`) · Tổng hợp (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/retry200/combined/summary.json`)

## Kiểm tra ảnh hưởng của chỉ dẫn cho Qwen

B0 yêu cầu chép công thức rồi dừng, dễ bỏ qua yêu cầu tính. Giữ nguyên đầu vào UniMERNet và tham số sinh, thay hướng dẫn trên ba câu dev. Yêu cầu giải từng bước khiến cả ba bị cắt ở 220 token. Yêu cầu chỉ viết một dòng phép tính giúp BatchNorm ra 2 và giữ đúng hệ phương trình, đạt 2/3 về đáp án cuối. Softmax vẫn ra 1/6, 3/4, 1/4 (tổng 7/6). Cả ba thiếu định dạng trích dẫn chuẩn. Mẫu nhỏ, chưa đo tìm vùng tự động và chưa thay đổi ứng dụng.

Giải từng bước (`../data/benchmark/pipeline_repairs/formula_ab_20261215/diagnostic.jsonl`) · Một dòng (`../data/benchmark/pipeline_repairs/formula_ab_20261215/compact.jsonl`)

## Thử luồng UniMERNet và SymPy ngày 15/12/2026

Bộ nhận diện chọn 4/40 câu Math dev. Hai lượt qua answer_question từ PDF và câu hỏi cho cùng kết quả. Không truyền ID, trang, tọa độ hay đáp án vào bộ giải. Chỉ đánh giá kết quả chính và trang, chưa chấm đầy đủ lập luận.

| Câu | Kết quả | Trang | Cách xuất |
|---|---|---:|---|
| math-0063 | 2 | 3 | Qwen giữ đúng chuỗi |
| math-0065 | μ = 3, σ² = 8/3, x̂ = √6/2 | 3 | Mẫu đã kiểm tra |
| math-0091 | 1/6, 1/2, 1/3 | 3 | Mẫu đã kiểm tra |
| math-0137 | XXᵀα = y | 9 | Mẫu đã kiểm tra |

Chi tiết lượt cuối (`../data/benchmark/pipeline_repairs/formula_ab_20261215/verified_1797306850043995600.jsonl`)

Bản thử tìm neo chữ trong PDF, cắt vùng rồi nhận dạng bằng UniMERNet. Chỉ khi LaTeX khớp một trong ba cấu trúc hỗ trợ mới dùng SymPy tính chuẩn hóa hoặc softmax, hoặc giữ nguyên hệ phương trình. Nếu Qwen không giữ nguyên phép toán và trích dẫn theo định dạng cho phép, chương trình xuất mẫu xác định. Chưa hỗ trợ PDF scan hoặc LaTeX tùy ý. Chưa chạy lại 36 câu còn lại.

Bật thử trong PowerShell ở thư mục dự án với môi trường Python 3.11 có SymPy, worker Python 3.10 và thư mục ocr_runtime hiện có bên cạnh thư mục model.

```powershell
$env:DEEPRESEARCH_FORMULA_EVIDENCE = "1"
$env:DEEPRESEARCH_UNIMER_DIR = (Resolve-Path "data/benchmark/pipeline_repairs/formula_ab_20261215").Path
.\.venv-sanity311\Scripts\python.exe -m streamlit run app.py
```

## Mở rộng Math dev ngày 15/12/2026

Đối chiếu với dev_regrade_20261215 (37,5/40 Math), tách biệt với B0 frozen. Trong 36 câu còn lại, 32 đúng trọn, 4 đúng một phần. Cả 4 câu thiếu điểm đã trích đúng trang. Hai câu khác có đáp án đúng nhưng thiếu trang nhãn.

| ID | Vấn đề trước | Kết quả khi chạy lại | Trang |
|---|---|---|---:|
| 0061 | Trang 2 thay vì 1 | Tìm đoạn đặt tên internal covariate shift | 1 |
| 0066 | Lấy trang huấn luyện thay cho suy luận | 5/4 × 4 = 5 | 4 |
| 0098 | Nhân đôi thay vì dùng K | K = 6, các đầu độc lập và có thể chạy song song | 5 |
| 0100 | Nhầm micro-F1 với accuracy | Micro-F1 tăng 0,039 | 8 |
| 0126 | Chỉ nêu công thức | 9/12 = 0,75 | 5 |
| 0134 | Thiếu kết luận về cận | Xấp xỉ 1, cận tầm thường không hữu ích | 5 |

Sáu trường hợp dùng chữ gốc PDF và mẫu diễn đạt có điều kiện. Bốn trường hợp cũ qua OCR cũng được chạy lại, trong đó 0063 sửa biểu thức chuẩn hóa và 0137 bổ sung phép thế cùng ma trận Gram. Không dùng ID hay trang nhãn trong bộ giải. Các mẫu nhận dạng phụ thuộc cách diễn đạt của tài liệu dev.

Chạy qua answer_question với PDF và câu hỏi, không gọi lại bước lập chỉ mục hay truy xuất. Trợ lý đối chiếu 10 câu với rubric, từ 7,5 lên 10/10 và từ 8 lên 10 câu dẫn đủ trang. Với 30 câu khác chỉ rà kết quả cũ và xác nhận bộ giải bỏ qua. Chưa có điểm mới cho toàn bộ tập. 13 kiểm thử đạt. Vẫn bật thử theo hai biến môi trường ở trên.

10 kết quả và 30 ca bỏ qua (`../data/benchmark/pipeline_repairs/formula_ab_20261215/extended_1797307167208106100.jsonl`) · Đối chiếu 40 ID (`../data/benchmark/pipeline_repairs/formula_ab_20261215/math_dev_comparison.jsonl`)

## Kiểm tra trên 7 paper khác trong Corpus C · 15/12/2026

12 câu do trợ lý soạn và chấm sau khi chọn paper theo chủ đề. Đã kiểm tra SHA PDF và loại ID arXiv trùng các fixture, gồm train, dev và frozen. Câu hỏi, trang đối chiếu và đáp án được lưu trước khi chạy. Dùng BM25 top 4 trong từng paper, Qwen 3.5 4B seed 45 qua answer_question, bật bộ giải, không cấp ảnh trang cho Qwen. Đây là phép thử có chủ đích, không ước lượng chất lượng toàn Corpus C.

- Bộ giải trực tiếp nhận 2/12 câu đặt tên, 1 đúng trọn và 1 thừa từ. 10 câu đi tiếp qua luồng thường.
- Đúng trọn 4/12 theo nội dung, không tính điểm trang. Gồm 0/5 phép tính, 2/3 tên gọi và 2/4 đối chứng. Câu 6 lấy được tên chính nhưng giữ từ nối nên không đạt tiêu chí tên chính xác.
- Cả 5 phép tính có trang nguồn trong top 4. Bốn câu tiếng Anh không tìm được vùng bằng neo chữ, một câu tiếng Việt không qua bộ nhận diện. Hai câu dùng chung công thức.
- Cắt tay 4 công thức khác nhau sau lượt chính. Đối chiếu ảnh thấy UniMERNet giữ được cấu trúc toán học cả 4. Bộ tính từ chối cả 4 vì mẫu LaTeX cố định. Hai công thức chuẩn hóa dùng biến và ký hiệu khác. Softmax có tập ứng viên khác, còn SelfAttention chỉ gọi Softmax trong biểu thức lớn hơn. Cần kiểm tra cấu trúc và phạm vi phép tính trước khi thay số.

| Ca | arXiv | Trang đối chiếu | Đúng trọn | Nhận xét |
|---|---|---:|---|---|
| 1 | 2004.05511 | 7 | Không | 0,5 thay vì 2 |
| 2 | 2601.10743 | 12 | Không | 0,6154 thay vì −1 |
| 3 | 2601.18457 | 4 | Không | Từ chối dù đủ dữ kiện để tính 1/5 và 4/5 |
| 4 | 2004.11449 | 9 | Không | Chia logits trực tiếp thay vì lấy mũ, cần 1/4, 1/4, 1/2 |
| 5 | 1904.00784 | 2 | Có | Đúng code-switching |
| 6 | 2001.08896 | 2 | Không | Thừa từ as trước co-matrix adaptation |
| 7 | 2510.03871 | 5 | Có | Đúng norm transfer |
| 8 | 2004.05511 | 7 | Không | −4 thay vì −2 |
| 9 | 2004.05511 | 7 | Không | Tự gán phương sai bằng 0 |
| 10 | 2601.18457 | 4 | Có | Từ chối đưa số khi thiếu logit thứ ba |
| 11 | 2004.11449 | 9 | Có | Không khẳng định tốc độ tăng 8 lần |
| 12 | 1904.00784 | 2 | Không | Gán nhầm code-switching cho lò phản ứng hóa học |

Câu hỏi (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/cases.json`) · Đầu ra (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/answers.jsonl`) · Chấm từng câu (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/reviews.jsonl`) · OCR cắt tay (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/manual.json`)

## Qwen xuất JSON cho SymPy · 15/12/2026

Dùng lại 4 chuỗi OCR từ ảnh cắt tay ở trên. Script `scripts/try_sympy_ollama.py` chỉ gửi câu hỏi và LaTeX cho Ollama (Qwen 3.5 4B, seed 45, nhiệt độ 0). Qwen xuất danh sách biểu thức số hoặc báo thiếu dữ kiện. Chỉ các phép toán cho phép mới được chuyển qua SymPy. Không viết công thức riêng cho từng loại bài.

| Tập | Đúng số | Báo thiếu dữ kiện đúng |
|---|---:|---:|
| Lượt cũ xuất LaTeX | 2/5 | 0/2 theo định dạng yêu cầu |
| JSON biểu thức sau chỉnh prompt và hỗ trợ ln | 5/5 | 2/2 |
| Đổi số và cách hỏi, giữ nguyên prompt | 2/4 | 2/2 |

Ngoài nhóm trên, ca 11 về tốc độ song song cũng được đánh dấu thiếu dữ kiện, không tính vào điểm. Hai lỗi biến thể do Qwen lập sai phép tính. Ca 2 tính √9 × (6−0) thay vì (0−6)/√9. Ca 4 trả lại hai logits thay vì trọng số 3/10 và 7/10. Đây là kiểm tra bước lập biểu thức và tính, chưa kiểm toàn bộ PDF, chưa dùng paper mới ở lượt biến thể.

Đầu ra chính (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/structured_sympy_v2.jsonl`) · Câu biến thể (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/variant_cases.json`) · Đầu ra biến thể (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/structured_sympy_check.jsonl`)

## Dò công thức tự động và thử Qwen · 15/12/2026

Bộ dò thử nghiệm duyệt các trang PDF, tìm dấu bằng gần đường phân số, ghép vùng chữ theo hình học rồi xếp hạng theo số phương trình, từ khóa và biến. Lượt đầu chọn nhầm công thức biến đổi affine ở một paper. Đã tăng trọng số biến vế trái và lời giới thiệu công thức. Không cấp số trang, tọa độ, đáp án hay tên bài cho bộ dò. Đầu vào là PDF có sẵn và câu hỏi.

Sau chỉnh, 13 câu cùng dùng 4 công thức khác nhau trên 4 paper. Đã kiểm tra trực quan cả 4 vùng tự cắt và đối chiếu LaTeX UniMERNet. Đúng cấu trúc 4/4. Có trường hợp đồng điểm chọn theo thứ tự đọc. Đây là kiểm tra trên tài liệu đã dùng để phát triển, chưa đánh giá độc lập trên bộ PDF khác.

Ảnh, vùng và câu hỏi (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/geometry/jobs.json`) · Điểm theo từng cấu hình (`../data/benchmark/pipeline_repairs/formula_ab_20261215/transfer_v1/geometry/summary.json`)

Lượt đầu giữ nguyên lời nhắc cho kết quả 5/5 câu số gốc, 2/4 biến thể và 4/4 câu thiếu.

| Qwen 3.5 4B, seed 45 | Gốc | Biến thể | Báo thiếu đúng |
|---|---:|---:|---:|
| Giữ prompt gốc (baseline) | 5/5 | 2/4 | 4/4 |
| Prompt ngắn (brief) | 4/5 | 3/4 | 4/4 |
| Xuất quy tắc và biến (mapped) | 2/5 | 2/4 | 4/4 |
| Bổ sung ràng buộc (strict) | 3/5 | 2/4 | 4/4 |
| Suy luận 360 token (reason) | 0/5 | 0/4 | 0/4 |
| Suy luận 1.536 token (long) | 0/5 | 0/4 | 0/4 |

Hai lượt suy luận đều không sinh JSON hoàn chỉnh. Ở lượt dài, cả 13 lần đều chạm giới hạn. Prompt ngắn sửa được hai lỗi cũ nhưng bỏ tử số ở một câu và thiếu ngoặc ở câu có số âm. Giữ prompt gốc cho thử nghiệm tiếp. Không ghép đáp án tốt nhất giữa các lượt. Chưa đổi ứng dụng. Các lượt dùng lại bộ nhớ đệm OCR theo vùng ảnh. Không so tốc độ giữa các lượt vì có chạy đồng thời.

Mã thử trong scripts/auto_formula_trial.py, scripts/score_formula_trial.py và scripts/review_formula_trial.py. Kết quả lưu riêng trong thư mục geometry, mỗi cấu hình một file JSONL.

## Math test frozen · so sánh trên 90 câu ngày 15/12/2026

Trạng thái lượt chạy (`../data/benchmark/pipeline_repairs/frozen_geometry_20261215/progress.md`) · Kết quả trực tiếp (`../data/benchmark/pipeline_repairs/frozen_geometry_20261215/answers.jsonl`)

Giữ prompt gốc, seed 45, không bật suy luận. Quét toàn bộ 9 PDF. Chấp nhận mọi kết quả số hợp lệ từ SymPy, kể cả khi khác đáp án cũ. Nếu không có số thì dùng đáp án cũ trong phép so sánh ghép. Điểm nhánh số độc lập tính 0 khi không có đáp án. Không dùng nhãn để chọn nhánh.

### Đã chạy và chấm 90/90 câu Math

**Ghép bộ tính mới với bản trước vẫn đạt 52,5/90. Số câu dẫn đủ trang nhãn giảm từ 70 xuống 68.** Chưa bật mặc định.

| Phương án | Điểm | Đúng trọn | Một phần | Không điểm | Đủ trang nhãn |
|---|---:|---:|---:|---:|---:|
| B0 dựng lại | 50,5 | 31 | 39 | 20 | 67 |
| Bản trước (test_frozen_20261215) | 52,5 | 31 | 43 | 16 | 70 |
| Ghép 11 đáp án mới và 79 đáp án cũ | 52,5 | 32 | 41 | 17 | 68 |

Bộ tính độc lập trả số cho 11/90 câu. Trên chính 11 câu này, cả bản trước và bộ tính mới đạt 5/11 điểm. Nếu tính tất cả ca không trả số là 0, nhánh độc lập đạt 5/90. Nhiều câu Math hỏi giải thích hoặc chứng minh, nằm ngoài khả năng trả lời bằng số. Đây là thử nghiệm thay thế đáp án, chưa chạy lại toàn bộ ứng dụng.

- **1 tăng, 2 giảm, 87 giữ điểm**, gồm 79 ca dùng lại đáp án trước. Câu 0105 tính đúng trung bình 2 thay vì từ chối. Câu 0059 dùng căn thay cực đại tích lũy. Câu 0101 cộng sai hai xác suất trước khi lấy log.
- 10 câu không có vùng phù hợp, 27 câu dùng 11 vùng OCR vượt giới hạn 150 token, 38 câu Qwen báo thiếu dữ kiện, 4 câu có biểu thức bị từ chối. Trạng thái thiếu do mô hình báo, không phải kết luận PDF thiếu dữ liệu.
- Bộ dò chọn trang thuộc nhãn ở 23/90 câu. Trong 11 ca có số, chỉ 3 ca trùng trang. Bảy câu GAN dùng cùng ảnh công thức bộ phân biệt tối ưu (`../data/benchmark/pipeline_repairs/frozen_geometry_20261215/875a2c21041c5dc0.png`), kể cả câu 0105 hỏi trung bình gradient. Đúng trang chưa đủ để chứng minh đúng nguồn. Một ảnh LoRA (`../data/benchmark/pipeline_repairs/frozen_geometry_20261215/a1649b8eec507417.png`) lẫn cả dòng văn bản và bị cắt ở mép.
- Chạy từ PDF và câu hỏi, không truyền nhãn. Đối chiếu SHA đầu vào, 9 PDF và model với hai lượt cũ. Qwen 3.5 4B seed 45, nhiệt độ 0 thay cho 0,15 trước đó. Chấm nội dung một lượt bằng trợ lý theo đáp án và các ý cần có, tách trang trích dẫn. Không dùng kết quả test để chỉnh cấu hình trong lượt này.

| ID | Bản trước | Bộ tính | Nhận xét |
|---|---:|---:|---|
| math-0055 | 0 | 0 | Trả ba số cho hai đại lượng, không gắn nhãn. Có 1/5 ở vị trí thứ hai, thiếu 0,004 vì không bình phương gradient. |
| math-0059 | 0.5 | 0 | Dùng căn thay vì cực đại tích lũy. |
| math-0082 | 0.5 | 0.5 | Đúng đóng góp trực tiếp 3, tổng sai 2,2 thay vì 0,6. |
| math-0101 | 0.5 | 0 | Lấy log của tổng thay vì tổng hai log. |
| math-0102 | 1 | 1 | Đúng 3/4. |
| math-0104 | 1 | 1 | Đúng 5 bước và 4/5. |
| math-0105 | 0 | 1 | Đúng trung bình 2. |
| math-0106 | 0 | 0 | Sai cả hai số theo thứ tự hỏi, cần 16 và 12. |
| math-0108 | 0.5 | 0.5 | Biểu thức đúng, thiếu số gần đúng theo yêu cầu như đáp án cũ. |
| math-0109 | 1 | 1 | Đúng hiệu 11. |
| math-0144 | 0 | 0 | Sai phép lũy thừa, cần 0,32768. |

So sánh 90 câu và đáp án (`../data/benchmark/pipeline_repairs/frozen_geometry_20261215/comparison.jsonl`) · Điểm theo trạng thái (`../data/benchmark/pipeline_repairs/frozen_geometry_20261215/summary.json`) · Cấu hình (`../data/benchmark/pipeline_repairs/frozen_geometry_20261215/manifest.json`)

## Rà soát Math tổng quát · 15/12/2026

**[Kết quả cuối khi tắt các hàm tính chuyên biệt](#math-final)**

Trạng thái dev (`../data/benchmark/pipeline_repairs/general_math/review_dev.md`) · Trạng thái test (`../data/benchmark/pipeline_repairs/general_math/review_test.md`)

Chạy thêm một bước kiểm tra trên bản nháp và thứ hạng truy xuất đã lưu từ dev_regrade_20261215 và test_frozen_20261215. Chỉ thay câu có bản sửa qua kiểm tra. Giữ nguyên 17 kết quả tính sẵn trên dev để đo phần tăng thêm của bước rà soát. Không truyền nhãn vào bước suy luận. Không thay đổi cấu hình theo kết quả test.

### Kết quả bước rà soát đầu tiên

| Tập | Điểm trước → sau | Dẫn đủ trang trước → sau | Tăng / giảm |
|---|---|---|---|
| Dev có 17 đáp án từ bộ tính cũ | 37,5 → 39,5 / 40 | 38 → 38 | 4 / 0 |
| Test Math, không có đáp án từ bộ tính cũ | 52,5 → 55,5 / 90 | 70 → 74 | 7 / 2 |

Không coi điểm dev ở bảng này là điểm chạy thuần tổng quát. Dev từng câu (`../data/benchmark/pipeline_repairs/general_math/review_dev.comparison.jsonl`) · Test từng câu (`../data/benchmark/pipeline_repairs/general_math/review_test.comparison.jsonl`).

### Kiểm tra bỏ hàm tính riêng

17 câu chạy lại trong ứng dụng qua answer_question (`../data/benchmark/pipeline_repairs/general_math/app_generic.jsonl`) · Dev sau bổ sung lượt giải độc lập (`../data/benchmark/pipeline_repairs/general_math/final_dev.md`) · Theo dõi test cuối (`../data/benchmark/pipeline_repairs/general_math/final_test.md`)

Bổ sung lượt giải độc lập cho trường hợp đề yêu cầu phép tính nhưng bộ chuyển đổi chưa diễn đạt được bằng biểu thức hoặc đáp án cũ không khớp kết quả. Lượt này được phát triển sau khi đã xem kết quả lần trước. Số đo trên test là đối chiếu hồi quy, không phải ước lượng mù trên dữ liệu chưa thấy.

<a id="math-final"></a>
### Kết quả cuối khi tắt các hàm tính chuyên biệt

| Tập Math | Bản trước | Tổng quát | Đúng trọn / một phần / sai | Dẫn đủ trang | Đúng trọn và đủ trang |
|---|---:|---:|---:|---:|---:|
| Test frozen | 52,5/90 | **58/90** | 35 / 46 / 9 | 70 → 77 | 27 → 31 |
| Dev | 37,5/40 | **34/40** | 31 / 6 / 3 | 38 → 35 | 33 → 28 |

- **Test** dùng lại 90 câu trả lời đầu và thứ hạng truy xuất của cùng Qwen 3.5 4B seed 45. Không có kết quả tính chuyên biệt trong 90 bản nháp này. Có 27 câu đổi nội dung, 13 tăng điểm, 3 giảm, 74 giữ điểm tính cả 63 câu không đổi. Thời gian kiểm tra bổ sung khoảng 190 giây trên máy hiện tại. Các lần gọi Ollama có thể cho kết quả khác dù cùng seed.
- Bộ phân loại đưa 31 câu vào bước lập phép tính. SymPy nhận 24 biểu thức hoặc nhóm biểu thức hợp lệ, 5 câu báo thiếu đầu vào và 2 câu bị loại. Hợp lệ về cú pháp không chứng minh đã chọn đúng phép tính. Bộ rà soát đọc lại nguồn cho 41 câu, 32 câu có trang đầu nằm trong nhãn. Không có vùng OCR nào được đưa vào lượt test cuối. Phần đóng góp đo được ở đây là từ lớp chữ PDF, Qwen và SymPy. Đúng trang không đồng nghĩa với trích đúng bằng chứng.
- **Dev** chạy lại 17 câu có đáp án chuyên biệt qua hàm hỏi đáp thật, dùng các đoạn truy xuất được lưu, không gọi hàm tính theo dạng bài. Nhóm này đạt 11,5/17. Các câu còn lại dùng lượt kiểm tra bản nháp. Mốc 39,5 chỉ có nếu giữ 17 đáp án cũ. Không dùng mốc đó làm kết quả tổng quát. Lỗi còn lại gồm nhầm số chiều, áp sai phép biến đổi, bỏ sót ý và nhầm tên chỉ số.
- **Kiểm tra ngoài tập** dùng 8 câu tự soạn trên 3 paper khác thuộc Corpus C, xác minh SHA và không trùng ID các fixture. Truy xuất BM25 top 4 trong từng PDF, Qwen đọc văn bản. Chấm đúng kết quả chính 4/6 → 5/6 câu có số và 2/2 câu thiếu dữ kiện trước và sau. Còn thiếu kết quả số cho F1. Đây là phép thử nhỏ. Trên 9 câu số từ các ảnh công thức thử trước đó, kiểm tra đồng thuận giữ 5 kết quả đúng và bỏ 4 ca bất đồng, gồm 2 ca ban đầu đúng. Bốn ca thiếu dữ kiện vẫn báo thiếu.
- Chấm một lượt bởi trợ lý theo thang 0, 0,5 và 1 với 90 test và 40 dev, tái sử dụng điểm cũ khi giữ nguyên đáp án. Đã đối chiếu ID, SHA của PDF, mã và model. Tập frozen đã được xem trong các lần thử trước nên đây là kết quả hồi quy. Không có bảng tra ID trong mã ứng dụng. Chưa thử giao diện Streamlit tương tác. Toàn bộ 194 kiểm thử unittest đạt.

| ID thay đổi điểm test | Trước | Sau | Nhận xét |
|---|---:|---:|---|
| math-0021 | 0 | 0.5 | Đúng trọng số và đầu ra nhưng mô tả sai khởi tạo hai ma trận Gaussian để có tích 0. |
| math-0025 | 0.5 | 1 | Đúng 850 GB và 70,8%. |
| math-0059 | 0.5 | 1 | Đúng hai cực đại 0,25 và 0,36. |
| math-0072 | 1 | 0.5 | Nhắc giảm trọng số về 0 nhưng không nói rõ F(x) phải tiến đến 0. |
| math-0076 | 0 | 0.5 | Đúng hai lớp sau nhưng sai số kênh đầu và tổng. |
| math-0079 | 1 | 0.5 | Đúng chênh lệch nhưng làm tròn tỷ lệ 11,42 thay cho 11,41. |
| math-0081 | 0 | 1 | Đúng 3 bước và kết quả 5. |
| math-0083 | 0 | 0.5 | Đúng tích và kết quả nhưng cận trên mô tả nhầm 2 thay vì l+2. |
| math-0085 | 0.5 | 1 | Đúng 5,95 điểm phần trăm. |
| math-0101 | 0.5 | 1 | Đúng hai số hạng, phép thế và log(0,56). |
| math-0105 | 0 | 0.5 | Đúng cách lấy trung bình và giá trị 2 nhưng thừa hàm h trong công thức. |
| math-0106 | 0 | 0.5 | Đúng 12 mẫu thật, sai giải thích và thiếu 4 mẫu nhiễu ở bước generator. |
| math-0107 | 0.5 | 1 | Đã nêu cả điều kiện, 1/2 và giá trị chính xác −ln(4) nats. |
| math-0108 | 0.5 | 1 | Đúng phép thế và kết quả xấp xỉ −0,88629. |
| math-0144 | 0 | 0.5 | Đúng hệ số 0,32768 nhưng diễn đạt nhầm mốc chuẩn và dùng k thay cho khoảng cách t−k. |
| math-0149 | 1 | 0.5 | Đúng hai giá trị nhưng tự phủ định kết luận. |

90 câu test (`../data/benchmark/pipeline_repairs/general_math/final_test.comparison.jsonl`) · 40 câu dev tổng quát (`../data/benchmark/pipeline_repairs/general_math/general_dev.comparison.jsonl`) · 8 câu trên paper khác (`../data/benchmark/pipeline_repairs/general_math/unseen.comparison.jsonl`) · Tóm tắt test (`../data/benchmark/pipeline_repairs/general_math/final_test.summary.json`) · Hướng dẫn bật thử (`../README.md`)

Chạy lại bước rà soát bằng `python scripts/general_math_trial.py test_frozen ten_luot_moi` từ thư mục dự án có dữ liệu local. Đổi `test_frozen` thành `dev` để chạy trên bản nháp dev hoặc `transfer` để kiểm tra bộ tính ngoài dev. Với dev, cần kiểm tra riêng nhóm đã dùng hàm chuyên biệt như mô tả trên. Không dùng lại tên lượt cũ khi đổi cấu hình.

## 15/12/2026 · Kiểm tra số học cuối câu

Chạy lại riêng bước mới trên câu trả lời đã lưu với Qwen 3.5 4B, dùng bản tổng quát cho 17 câu dev từng qua hàm chuyên biệt. Đọc lại 6 đáp án thay đổi theo tham chiếu, giữ điểm 124 câu còn lại. Test đã được xem khi phân tích lỗi làm tròn nên chỉ dùng đánh giá hồi quy.

| Tập | Điểm cũ | Điểm mới | Đúng đủ | Một phần | Sai |
|---|---:|---:|---:|---:|---:|
| Dev (`../data/benchmark/pipeline_repairs/general_math/audit_dev_final.comparison.jsonl`) | 34/40 | 36/40 | 34 | 4 | 2 |
| Test (`../data/benchmark/pipeline_repairs/general_math/audit_test_final.comparison.jsonl`) | 58/90 | 58,5/90 | 36 | 45 | 9 |

Dev cải thiện math-0096, 0097, 0100. Test cải thiện math-0079. Hai câu 0068 và 0078 giữ đủ điểm. Kiểm tra số học chỉ xác nhận phép tính, mô hình vẫn có thể chọn sai công thức. Chưa đo lại độ trễ toàn luồng. Bật qua DEEPRESEARCH_MATH_REVIEW=1. Chạy lại riêng bước này bằng `python scripts/math_audit_trial.py test_frozen ten_moi` hoặc thay test_frozen bằng dev.

## 15/12/2026 · Mục tiêu khoảng 70/90 Math

Đang thử mở rộng lời giải với 3 đoạn PDF được xếp hạng độc lập. Các kết quả thô dev (`../data/benchmark/pipeline_repairs/general_math/depth_dev.jsonl`) và test (`../data/benchmark/pipeline_repairs/general_math/depth_test.jsonl`) ghi từng câu khi chạy. Mốc đối chiếu 36/40 và 58,5/90. Cần chấm lại sau khi thử nghiệm, một câu viết dài hơn chưa chắc đúng hơn.

Chấm thử sau khi lọc các phương án sửa cho ra 37/40 dev và 70/90 test. Đang chạy lại bằng chính hàm `deepen` của ứng dụng để kiểm chứng, không đọc nhãn lúc sinh. Dev (`../data/benchmark/pipeline_repairs/general_math/verified_depth_dev.jsonl`) · Test (`../data/benchmark/pipeline_repairs/general_math/verified_depth_test.jsonl`).

### Kết quả kiểm chứng lúc 12:57

Qwen 3.5 4B, seed 45, Ollama trên RTX 4050. Chạy lại hàm `deepen` trên 130 câu trả lời của bản trước. Đầu ra khớp từng câu với bản đã chấm. Mình chấm thủ công theo đáp án và các ý cần có, dùng thang 0 / 0,5 / 1 và giữ điểm cũ cho câu giống hệt. Tập test đã được xem trong quá trình phân tích nên đây là đo hồi quy, chưa có người chấm độc lập hoặc kiểm tra trên tập kín.

| Tập | Điểm cũ → mới | Đủ / một phần / sai | Đủ trang cũ → mới | Đủ ý và đủ trang cũ → mới | Thời gian bước mới |
|---|---|---|---|---|---|
| Dev (`../data/benchmark/pipeline_repairs/general_math/depth_dev_final.comparison.jsonl`) | 36 → 37/40 | 35 / 4 / 1 | 35 → 36 | 31 → 32 | 110,17 s |
| Test (`../data/benchmark/pipeline_repairs/general_math/depth_test_final.comparison.jsonl`) | 58,5 → 70/90 | 53 / 34 / 3 | 77 → 77 | 32 → 44 | 352,24 s |

Trong 64 câu test đổi nội dung, 5 câu tăng 1 điểm, 14 câu tăng nửa điểm, 44 câu giữ điểm và math-0086 giảm nửa điểm do suy diễn thêm về lỗi huấn luyện khi bảng báo cáo lỗi phân loại. Cải thiện đáng kể ở giải thích khái niệm, biến đổi phương trình, điều kiện kích thước và phép thế. Còn lỗi nhầm hàng bảng, đảo dấu, thêm phát biểu sai sau kết quả đúng.

Để lặp lại từ đầu ra cũ tại thư mục dự án, chạy `python scripts/math_depth_trial.py test_frozen ten_moi` hoặc thay test_frozen bằng dev. Script ghi manifest để kiểm tra khi tiếp tục. Thời gian trên chỉ tính bước mới. Chưa chạy từ khâu tải và lập chỉ mục PDF. Bật trong ứng dụng theo README (`../README.md`).
