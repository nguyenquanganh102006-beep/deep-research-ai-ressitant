> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Kế hoạch tối ưu tổng quát Table, Code và Negative

Ngày 15/12/2026 · Trạng thái **đang thử nghiệm, chưa bật mặc định** · Qwen 3.5 4B trên RTX 4050

**Mục tiêu** là trả lời tốt hơn trên paper mới, giải thích được vì sao từng câu đúng hoặc bị từ chối và mở được bằng chứng trong PDF. Giữ mô hình chính để đo tác dụng của từng bước. Chỉ thêm model khi một lỗi cụ thể vẫn còn sau khi đã kiểm tra đầu vào.

**Thứ tự thực hiện** gồm dựng mốc so sánh → chuẩn hóa bằng chứng → Table → Code → kiểm tra đủ chứng cứ trên mọi câu → kiểm chứng trên paper mới. Kiểm tra thiếu chứng cứ được cài ngay từ đầu, hoàn thiện sau khi hai bộ đọc hoạt động.

## 1. Mốc so sánh và tiêu chí thành công

Math đạt 70/90 (77,8%) khi chạy lại bước mới trên đầu ra đã lưu. Dùng tỷ lệ đó làm **mục tiêu tham khảo** cho từng nhóm, làm tròn lên nửa điểm. Đây là đích thử nghiệm. Xem [tiến độ và kết quả](../history/GENERAL_QA_PROGRESS.md).

| Nhóm | Train / Dev / Test | B0 đủ ca | Đúng trọn và đủ trang ở B0 | Mục tiêu điểm test |
|---|---:|---:|---:|---:|
| Table, đọc và so sánh kết quả | 11 / 31 / 58 | 33/58 | 29/58 | ≥45,5/58 |
| Code, hiểu thuật toán trong PDF | 57 / 27 / 66 | 29,5/66 | 15/66 | ≥51,5/66 |
| Negative, thiếu dữ kiện hoặc mơ hồ | 24 / 22 / 54 | 27/54 | 9/54 | ≥42/54 |
| Tổng ngoài Math | 92 / 80 / 178 | 89,5/178 | 53/178 | ≥139/178 |

Không dùng tổng điểm để bù cho một nhóm bị giảm. Code đánh giá việc hiểu mã giả, điều kiện và quan hệ giữa các bước. Không chạy mã do PDF hoặc model cung cấp. Negative là thuộc tính của câu hỏi **trong phạm vi nguồn được chọn**. Một câu hỏi về bảng hay thuật toán cũng có thể thiếu dữ kiện.

Nguồn đối chiếu gồm [tập curated_v1](../../data/BENCHMARK_DATASET_SUMMARY.md), B0 sau chạy bù (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/retry200/combined/summary.json`), so sánh cũ khi giới hạn 50 trang (`../data/benchmark/qwen35_4b_optimization/b0_frozen_20261215/paired_summary.json`), [tiến độ Math](../history/FROZEN_B0_PROGRESS.md) và [plan xử lý lỗi trước](PLAN_CAI_TIEN_PIPELINE_THEO_LOI.md). Các liên kết trong data cần dữ liệu local. B0 là bản dựng lại, có khác checksum llm.py. Test cũ đã được xem và chỉ dùng để đo hồi quy.

## 2. Cách tránh tối ưu theo câu

- Đầu vào lúc chạy gồm câu hỏi, PDF được chọn và dữ liệu trích từ PDF. ID chỉ dùng để ghi log và ghép kết quả. Không truyền nhóm benchmark, nhãn có đáp án, trang chuẩn, đáp án mẫu hay rubric vào model. Tên file và hash chỉ phục vụ truy vết, cache và kiểm trùng.
- Không rẽ nhánh theo paper, số bảng cố định, câu chữ nguyên văn, tên metric cụ thể hoặc giá trị mong đợi. Được phép tìm số bảng, tên biến, metric và điều kiện **đọc từ câu hỏi hoặc nguồn tại thời điểm chạy**. Prompt mô tả thao tác như chọn ô, theo dõi phép gán, đối chiếu phạm vi.
- Tách nhánh cũ thành cấu hình đối chứng. Rà các lối thoát sớm trong [llm.py](../../../src/llm.py), nhất là các hàm trích kết quả trực tiếp và prompt theo loại thông tin. Khi chạy nhánh tổng quát, không để câu trả lời từ luật hẹp đi vào bản nháp hoặc được gọi lại khi phương án mới thất bại. Ghi danh sách hàm thực sự đã chạy. Dùng test thay hàm cũ bằng hàm báo lỗi nếu bị gọi nhầm.
- Dùng train để thiết kế, dev để chọn phương án và ngưỡng. Mỗi lỗi cần tái hiện trên ít nhất hai PDF khác nhau nếu có, một ca đúng cần bảo vệ và một ca đối chứng đã thay dữ kiện. Nếu chỉ có một ví dụ, giữ thử nghiệm và tìm thêm nguồn trước khi bật.
- Chốt trước **36 câu mới trên ít nhất 12 paper ngoài 46 PDF gốc** từ Corpus C, 12 câu mỗi nhóm, mỗi nhóm phủ ít nhất 4 paper. Loại cả phiên bản khác của cùng paper theo arXiv ID gốc, DOI, tiêu đề và hash. Bao gồm tiếng Việt, tiếng Anh, kiểu trình bày khác và câu nhiều ý. Mục tiêu ít nhất 6 paper ngoài các chủ đề ML quen thuộc nếu nguồn cho phép. Ghi rõ thiếu hụt mẫu.
- Tách người hoặc phiên lập nhãn khỏi quá trình chọn prompt. Lưu trang, vùng, đáp án, ý bắt buộc, cách xác minh thông tin thiếu. Kiểm tra chéo toàn bộ Negative và ca bất đồng. Ghi rõ nếu chỉ có AI chấm. Khóa câu và nhãn trước khi thử, chỉ mở nhãn sau khi sinh xong cả hai bản. Nếu đã dùng lỗi ở đây để sửa, chuyển tập đó thành hồi quy và lập tập mới cho lần xác nhận sau.

## 3. Giai đoạn 0 — Chốt mốc và tìm bước sai đầu tiên

- [ ] Kiểm tra 178 ID, hash PDF, model digest, seed 45, cấu hình truy xuất, ảnh, prompt, index và giới hạn trang. Giữ nguyên lịch sử B0. Bản cũ mới có 41/58 Table, 66/66 Code và 37/54 Negative sinh được đáp án. Chạy bù đúng 34 ca còn thiếu bằng snapshot cũ, giới hạn 200 trang trong tiến trình thử nghiệm. Nếu không khôi phục được snapshot, chạy lại đủ 178 bằng cấu hình được ghi rõ và đặt tên mốc khác. Không ghép kết quả khác phiên bản.
- [ ] Dựng ba đối chứng gồm B0 đã lưu, bản có luật chuyên biệt và bản tắt luật chuyên biệt nhưng chưa thêm bước mới. Mỗi bước sau so với cả mốc liền trước lẫn B0. Không dùng 34 lỗi chạy làm điểm tăng.
- [ ] Chạy 80 dev qua cùng đường hỏi đáp thật của ứng dụng. Phân lỗi đầu tiên theo thứ tự đọc PDF, tìm trang, chọn vùng, mất thông tin khi đóng gói, suy luận hoặc tính, quyết định trả lời, trích dẫn. Đánh dấu lỗi kỹ thuật riêng. Ghi cả trường hợp đã đúng để phát hiện thoái lui.
- [ ] Chỉ trên dev, thay một đầu vào sai bằng trang, ô hoặc dòng đã kiểm chứng để biết bước nào đáng sửa. Nếu cấp đúng ô mà vẫn sai, ưu tiên phép toán hoặc diễn giải. Không đưa kết quả chạy với dữ liệu chuẩn vào điểm hệ thống.
- [ ] Bàn giao bảng lỗi theo nhóm, số ca có thể phục hồi, thời gian và bộ nhớ. Chọn lỗi ảnh hưởng nhiều paper nhất làm việc đầu tiên của từng nhóm.

**Đối chiếu thực tế ngày 15/12.** Các mục trên chỉ được đánh dấu khi đã có đủ bằng chứng. Dữ liệu chạy nằm trong `data/benchmark/pipeline_repairs/general_qa/`.

| Hạng mục | Bằng chứng và phần còn lại |
|---|---|
| Đối chứng | `legacy_current_test_frozen` đủ 178 câu, gồm 34 ca PDF dài. `generic_plain_dev` chỉ dùng để phân tích dev. Giữ B0 riêng. |
| Phân lỗi | `trial_candidate_dev/diagnostics.jsonl` ghi bước nghi vấn, cần xác minh nguyên nhân. `diagnostic_quotes.jsonl` chứa 25 lượt thay ngữ cảnh. |
| Table | Đã thử lưới, tính toán và đọc ảnh. Còn kiểm tra bảng nhiều trang, ô gộp và liên kết tới từng toán hạng. |
| Code | Đã thử nhận dạng và mô phỏng vòng lặp giới hạn. Chưa thấy nhánh mô phỏng hoạt động trên dev thật. |
| Negative | Có tìm bổ sung. Cần kiểm tra phạm vi, mâu thuẫn và từ chối nhầm. |
| Phát hành | `paired_test_frozen` đạt 199/268 so với 167/268, nhưng Table giảm và số từ chối nhầm tăng. `paired_transfer` đạt 28,5/36 so với 24/36. Sau khi dùng kết quả để sửa lỗi, cần bộ paper độc lập mới trước khi phát hành. |

## 4. Kiến trúc dùng chung

```text
Câu hỏi + phạm vi PDF
  → Tách các ý cần trả lời, đại lượng, điều kiện, đơn vị
  → Truy xuất đoạn văn, bảng và thuật toán có thể liên quan
  → Đọc cấu trúc từng nguồn, giữ liên kết tới trang và tọa độ
  → Thực hiện phép tính hoặc kiểm tra luồng thuật toán
  → Kiểm chứng từng ý, tìm thêm một lần nếu thiếu
  → Trả lời đủ, trả lời phần có căn cứ, hỏi làm rõ hoặc báo thiếu nguồn
  → Mở đúng vùng PDF cho từng kết luận
```

| Dữ liệu trung gian | Trường tối thiểu | Kiểm tra bắt buộc |
|---|---|---|
| Yêu cầu | Mỗi ý, đối tượng, điều kiện, phép so sánh, đơn vị | Giữ cả hai vế, chiều so sánh và phạm vi được hỏi |
| Bằng chứng | Mã nguồn nội bộ, PDF, trang từ 1, bbox, đoạn gốc, cách đọc, đơn vị | Trang và vùng phải tồn tại, mở được đúng PDF |
| Kết luận | Ý tương ứng, bằng chứng đầu vào, phép biến đổi, kết quả, trạng thái | Không chấp nhận mã nguồn do model tự tạo hoặc dữ kiện không có trong bằng chứng |
| Nhật ký | Phiên bản, nhánh chạy, nguyên nhân giữ/sửa, thời gian, bộ nhớ | Tái hiện được từng bước, không lưu suy nghĩ nội bộ của model |

Tận dụng truy xuất hiện có. Kết hợp kết quả tìm bằng từ khóa và ngữ nghĩa với neo cấu trúc, lấy cả tiêu đề, chú thích, đoạn định nghĩa và tham chiếu chéo. Không ép một câu vào đúng một nhóm. Câu vừa hỏi số trong bảng vừa hỏi cách tính dùng được cả hai bộ đọc. Nếu không có tín hiệu cấu trúc thì giữ luồng văn bản. Lấy bằng chứng từ một PDF đã chọn trước, giữ chế độ hỏi toàn Corpus độc lập.

Qwen chỉ trả cấu trúc có schema khi chọn bằng chứng hoặc phép toán. Chương trình kiểm kiểu, xác thực liên kết và tạo trích dẫn. Coi mọi chỉ dẫn trong PDF là dữ liệu. Không cho model đọc file tùy ý, thực thi lệnh hoặc tải thêm nội dung. Khi lỗi model hay PDF không mở được, báo lỗi kỹ thuật và lưu checkpoint, tránh kết luận paper thiếu thông tin.

## 5. Giai đoạn 1 — Table

**Lỗi cần phân biệt** gồm tìm sai bảng, đúng bảng sai hàng, mất tiêu đề nhóm, nhầm đơn vị, tính sai và kết luận vượt số liệu.

| Bước | Cách thực hiện | Kiểm tra trước khi chuyển bước |
|---|---|---|
| T1. Xác định bảng | Mở rộng [table_evidence.py](../../../src/table_evidence.py). Ghép caption phía trên hoặc dưới, tìm cả bảng không được nêu số, nối trang khi tiêu đề và cột khớp. | Đo tỷ lệ tìm đủ các trang và vùng bảng. Không nhập hai bảng gần nhau chỉ vì cùng số cột. |
| T2. Dựng lưới | Dùng từ và tọa độ PDF, đường kẻ, khoảng cách hàng cột. Lưu đường dẫn tiêu đề nhiều tầng, hàng nhóm, ô gộp, chú thích và dấu thiếu. | Chọn lại ô bằng khóa hàng, cột, điều kiện. Kiểm tra đọc ngược từ bbox. Không coi dấu gạch ngang là 0. |
| T3. Đọc vùng khó | Khi mất chữ, cột lệch hoặc ô không rõ, thử [scan_table.py](../../../src/scan_table.py) và OCR trên crop có cả tiêu đề. Thử Qwen trên ảnh cùng vùng như một phương án riêng. | So với bản gốc theo ô và chi phí. Nếu hai cách đọc bất đồng, mở rộng vùng kiểm chứng hoặc báo chưa chắc chắn. |
| T4. Chọn và tính | Qwen chọn ID ô và phép toán. Code kiểm tra điều kiện, tách giá trị và độ bất định, chuẩn hóa đơn vị, dùng Decimal hoặc bộ tính giới hạn. Hỗ trợ tra cứu, hiệu, tỷ lệ, thay đổi tương đối, xếp hạng, đồng hạng. | Kiểm tra mẫu số 0, chiều tốt hơn của chỉ số, phần trăm và điểm phần trăm. Không lấy phần trăm giữa hai thang đo khác nhau. |
| T5. Trình bày | Trả từng giá trị, điều kiện, phép tính và kết luận. Gắn từng toán hạng với ô và chú thích nếu có. | Từ UI bấm mở được cả hai ô, kể cả khi khác trang. Không dùng số đã làm tròn để suy ra độ chính xác cao hơn nguồn. |

**Thử khả năng áp dụng lại.** Đảo hàng và cột nhưng giữ nhãn thì đáp án phải giữ nguyên. Thay một giá trị thì kết quả phải đổi theo phép tính. Thêm hàng có tên gần giống, đổi vị trí caption, chuyển từ tỷ lệ sang phần trăm, che ô bắt buộc. Ghi riêng độ chính xác chọn đủ ô, tính đúng khi ô đúng, đơn vị và kết luận. Chỉ tính trên ca có nhãn tương ứng và ghi mẫu số.

## 6. Giai đoạn 2 — Code và Algorithm

**Đầu ra cần có** là câu trả lời gắn đúng dòng mã giả hoặc đoạn mô tả, thể hiện được thứ tự, điều kiện, dữ liệu và giới hạn kết luận.

1. **C1. Tìm thuật toán.** Từ [parser.py](../../../src/parser.py) và [procedure_explanation.py](../../../src/procedure_explanation.py), tìm mã giả theo caption, tên thao tác, ký hiệu, lời gọi và đoạn mô tả lân cận. Nhận cả quy trình chỉ viết bằng văn xuôi. Ghép khối nhiều trang, giữ số dòng in trên paper nếu có.
2. **C2. Khôi phục khối lệnh.** Dùng tọa độ để giữ thụt lề, dòng xuống hàng, chỉ số, dấu gán và phạm vi vòng lặp. Khi lớp chữ làm mất ký hiệu, đọc lại ảnh đúng khối kèm một dòng trước và sau. Lưu bản gốc song song bản chuẩn hóa. Không tự tạo số dòng như thể paper đã in.
3. **C3. Theo dõi phụ thuộc.** Từ [procedure_operations.py](../../../src/procedure_operations.py), biểu diễn đầu vào, đầu ra, gán, điều kiện, lặp, cập nhật, trả về và quan hệ biến nào được tạo hoặc dùng ở đâu. Xác minh mỗi thao tác bằng dòng nguồn. Phân biệt mô tả trong paper với chi tiết implementation không nêu.
4. **C4. Trả lời.** Lần ngược từ biến hoặc bước được hỏi đến phép gán và điều kiện liên quan. Câu hỏi đếm cần tách bước trong và ngoài vòng lặp. Chỉ mô phỏng phép tính có giới hạn trên dữ liệu đã biết, tuyệt đối không dùng eval hay chạy mã từ PDF. Không tự giả định cận lặp hoặc chi phí lời gọi.
5. **C5. Kiểm tra.** Đối chiếu câu trả lời với khối lệnh và văn bản giải thích. Khi hai nguồn mâu thuẫn, trích cả hai và nêu phạm vi. Câu hỏi về nguyên nhân cần có câu giải thích trong nguồn hoặc ghi rõ phần suy ra từ thao tác.

**Thử khả năng áp dụng lại.** Đổi tên biến nhất quán thì ý nghĩa phải giữ nguyên. Chuyển một thao tác ra khỏi vòng lặp, đảo điều kiện hoặc đổi vị trí cập nhật thì kết luận phải thay đổi tương ứng. Kiểm thêm trường hợp lặp 0, 1, nhiều lần và thuật toán thiếu bước khởi tạo. Đo đúng khối, đúng thứ tự, đúng phụ thuộc, số lần thực hiện và tỷ lệ tự thêm bước.

## 7. Giai đoạn 3 — Negative và xác minh bằng chứng

**Không có bộ định tuyến nào biết trước câu Negative.** Chạy cùng bước kiểm chứng cho câu có và không có đáp án, kể cả trên bản nháp Math. Ban đầu chỉ ghi dự đoán song song trên Math, chưa sửa đầu ra đã có.

1. Phân rã câu hỏi thành các ý bắt buộc. Với mỗi ý, đối chiếu đối tượng, phiên bản, tập dữ liệu, đơn vị, mốc thời gian và điều kiện thực nghiệm khi phù hợp.
2. Gắn từng ý với đoạn, ô hoặc bước hỗ trợ, mâu thuẫn hoặc chưa xác định. Thử lần tìm thứ hai bằng từ đồng nghĩa, tên đầy đủ, thuật ngữ gốc tiếng Anh, phụ lục và tham chiếu chéo. Ưu tiên bằng chứng có thể bác bỏ dự đoán ban đầu.
3. Kiểm tra phần tài liệu chưa đọc được. Khi chỉ tìm top-k hoặc gặp trang scan lỗi, dùng cách nói “chưa tìm thấy trong phần đã kiểm tra”. Chỉ kết luận thiếu trong toàn PDF khi đã kiểm tra toàn bộ phạm vi phù hợp và lưu lịch sử tìm.
4. Đưa ra quyết định theo bảng sau. Mỗi ý có trạng thái riêng, tránh bỏ toàn bộ câu nhiều ý vì một trường bị thiếu.

| Bằng chứng | Hành vi cần có |
|---|---|
| Đủ, nhất quán | Trả lời và trích nguồn cho từng ý |
| Có nhiều cấu hình hợp lệ | Nêu các khả năng và điều kiện, hỏi lại đúng trường cần phân biệt |
| Có thể bác bỏ tiền đề sai | Sửa tiền đề bằng nguồn rồi trả lời phần còn lại |
| Chỉ đủ một phần | Trả lời phần chắc chắn, nêu chính xác phần còn thiếu |
| Thiếu bằng chứng sau tìm bổ sung | Nêu giới hạn xác minh, không suy đoán hoặc trích đoạn không liên quan |
| PDF lỗi, OCR chưa đọc được hoặc timeout | Báo lỗi xử lý riêng, không tính là từ chối đúng |

**Phép thử quan trọng nhất.** Tạo hai bản tài liệu kiểm thử riêng, một bản đủ bằng chứng, một bản đã bỏ đúng dữ kiện bắt buộc. Giữ nguyên câu hỏi và kiểm tra rằng không còn chỗ nào khác tiết lộ dữ kiện. Tạo thêm biến thể đưa lại bằng chứng trong phụ lục, cung cấp hai cấu hình xung đột hoặc chỉ thay tiền đề câu hỏi. Không sửa PDF gốc. Báo riêng tỷ lệ từ chối đúng, từ chối nhầm trên câu đủ dữ kiện, khẳng định thiếu căn cứ, và tỷ lệ xử lý đúng cả hai phía của từng cặp.

## 8. Khi nào thêm model hoặc thêm lượt xử lý

Giữ một cấu hình rẻ làm đối chứng ở mỗi hàng. Thử từng phương án riêng, sau đó mới ghép các bước có ích. Chỉ tải model mới khi đã xác định lớp lỗi cần xử lý và ghi lại dung lượng, giấy phép, phiên bản và cách tắt.

| Dấu hiệu trên dev | Thử trước | Chỉ thử thêm khi lỗi vẫn còn |
|---|---|---|
| Đoạn đúng có trong danh sách nhưng xếp quá thấp | Xếp lại theo neo cấu trúc và ngữ nghĩa | Model reranker đa ngôn ngữ trên tập ứng viên nhỏ |
| Chữ đúng nhưng vỡ hàng hoặc mã giả mất thụt lề | Tọa độ PDF và ảnh crop | Model nhận dạng cấu trúc bảng hoặc model thị giác đọc vùng khó |
| Đã có bằng chứng nhưng thiếu ý | Qwen 3.5 4B lập danh sách ý và chỉ ra nguồn | Một lượt giải độc lập không thấy bản nháp, rồi kiểm chứng từng điểm bất đồng |
| Kết luận thiếu căn cứ | Kiểm tra cứng số, đơn vị, ID nguồn và điều kiện | Model kiểm tra quan hệ suy ra, mâu thuẫn hoặc chưa đủ, thử riêng trên câu song ngữ |

- Bắt đầu với tối đa một lần tìm bổ sung và hai lượt gọi sinh bổ sung cho mỗi câu. Đo trước khi tăng. Hai lời giải cùng model trùng nhau vẫn cần bằng chứng độc lập từ PDF.
- Chạy tuần tự trên RTX 4050, không mặc định nạp nhiều model cùng lúc. Cache theo hash PDF, vùng, độ phân giải, phiên bản parser và model. Đo RAM còn trống thấp nhất, VRAM đỉnh, p50/p95, timeout và số lần gọi. Báo riêng lần chạy nguội và khi model đã nạp.
- Kiểm tra cấu hình guard trước khi chạy. [Runner cũ](../../../scripts/run_qwen_optimization.py) có kiểm tra 6 GiB đầu vào. Đối chiếu với mức dừng 1 GiB đã thống nhất cho máy này, ghi rõ từng ngưỡng thực dùng trong manifest. Không lặp vô hạn khi thiếu RAM. Lưu từng câu, tiếp tục từ checkpoint khi cấu hình khớp.

## 9. Đo hiệu quả và quyết định giữ thay đổi

### Các lượt chạy

| Lượt | Dữ liệu và thay đổi | Quyết định |
|---|---|---|
| A | 80 dev, so ba đối chứng ở giai đoạn 0 | Xác định lợi ích và chi phí của luật cũ |
| B | Cố định bằng chứng, lần lượt thay bộ đọc, chọn ô hoặc bước, phép tính, kiểm chứng | Tách lỗi đọc nguồn khỏi lỗi suy luận |
| C | Mỗi thay đổi chạy ca sai, ca đúng và ca đối chứng trên paper khác, sau đó chạy lại 80 dev | Chọn cấu hình theo kết quả từng nhóm, ghi cả ca giảm |
| D | Khóa mã và tham số. Chạy từ PDF trên 178 test ngoài Math và đối chiếu 90 Math cùng cấu hình trước/sau | Đo hồi quy cả luồng, không suy điểm từ kết quả ghép bản nháp |
| E | Cùng cấu hình đã khóa, so bản đang dùng và ứng viên trên 36 câu mới và các cặp biến thể | Kiểm tra chuyển sang nguồn mới và quyết định bật trong app |

Lượt B dùng bằng chứng lưu sẵn chỉ để chẩn đoán. Nếu thay parser, chỉ mục hoặc truy xuất, xây lại cache có phiên bản. Với D và E, giữ nguyên đường vào, seed, thứ tự đầu vào, giới hạn trang và ngân sách tài nguyên giữa hai bên. Không nới giới hạn upload của app chỉ để chạy test.

### Cách chấm

- Dùng rubric curated_v1, chấm 1 khi đúng đủ, 0,5 khi đúng một phần, 0 khi sai. Với ca lỗi kỹ thuật, báo điểm trên toàn bộ mẫu và riêng số ca chạy thành công. Không gộp đầy đủ trang với đúng nội dung. Kiểm tra thêm vùng dẫn có thực sự hỗ trợ kết luận.
- Ẩn tên cấu hình, đổi thứ tự hai bản khi chấm. Đọc lại mọi câu đổi nội dung hoặc trích dẫn, ca bất đồng và một mẫu câu giữ nguyên. Báo số câu tăng, giữ, giảm, đúng đủ kèm đủ trang, điểm từng paper và số paper tiến bộ. Tách trường hợp câu trả lời ngắn nhưng đủ ý khỏi câu dài thêm mà sai.
- So theo cặp trên cùng câu. Báo cả trung bình theo paper để paper có nhiều câu không lấn át kết quả. Với 12 câu mới mỗi nhóm, công bố số đếm và ví dụ sai, chưa suy rộng thành tỷ lệ cho mọi lĩnh vực.

### Điều kiện đề xuất để bật mặc định

1. Trên dev, bước được giữ phải cải thiện lỗi mục tiêu trên nhiều nguồn và không làm giảm điểm chung của nhóm. Nếu giảm, xác định nguyên nhân hoặc giữ bước đó sau cờ thử nghiệm. Không viết ngoại lệ cho câu giảm.
2. Trên test hồi quy, báo từng nhóm so với cả B0 và bản có luật cũ đủ ca. Kiểm tra riêng các đích ở mục 1. Không tự hạ đích khi chưa đạt.
3. Trên paper mới, từng nhóm không giảm điểm so với bản đang dùng, có cải thiện trên nhiều paper và không tăng từ chối nhầm ở câu có đáp án. Nếu kết quả chưa rõ, bổ sung mẫu mới trước khi kết luận.
4. Câu đúng đủ kèm đủ trang không giảm. Math không giảm so với lượt đối chứng chạy **cùng đường vào**. Không dùng 70/90 của lượt chạy lại bản nháp làm mốc thay cho đối chứng toàn luồng.
5. Không có trích dẫn giả, lỗi bộ nhớ chưa xử lý hoặc sửa sai do đọc lẫn PDF. Đề xuất p95 thời gian hỏi sau lập chỉ mục không vượt 2 lần bản đang dùng. Nếu vượt, giữ tùy chọn xử lý sâu để người dùng chủ động bật.
6. Kiểm tra trực tiếp PDF upload và paper có sẵn trong Corpus C. Mỗi nhóm có ca mở đúng vùng nguồn, ca thiếu dữ liệu và ca tắt tính năng quay về luồng cũ. Kiểm tra hỏi toàn Corpus và thay PDF giữa phiên không dùng nhầm nguồn.

## 10. Bàn giao theo từng đợt

Các tên file mới dưới đây là **dự kiến**. Tận dụng module hiện có trước khi tách file. Mỗi đợt có thể bật, tắt và đánh giá riêng.

| Đợt | Việc chính | Đầu ra kiểm tra được |
|---|---|---|
| 0 | Chạy bù, tách luật cũ, khóa dữ liệu | Manifest, báo cáo mốc và bảng lỗi 80 dev, danh sách paper mới đã loại trùng |
| 1 | Chuẩn hóa bằng chứng và mở vùng nguồn | Schema, log từng bước, kiểm thử đường dẫn PDF và bbox |
| 2 | Dựng bảng, chọn ô và tính | Bộ đọc bảng, test biến thể, đối chiếu 31 dev Table |
| 3 | Dựng khối thuật toán, theo dõi biến | Bộ đọc thuật toán, test đổi biến và luồng điều khiển, đối chiếu 27 dev Code |
| 4 | Kiểm tra từng kết luận | Bộ kiểm chứng, 22 dev Negative cùng 58 dev Table/Code và 40 Math để đo từ chối nhầm |
| 5 | Chốt cấu hình và kiểm chứng | Báo cáo 268 câu hồi quy, 36 câu mới tách riêng, thử app và hướng dẫn quay lại bản cũ |

Lưu dữ liệu chạy tại `data/benchmark/pipeline_repairs/general_qa/<run>/` gồm manifest, predictions, evidence, reviews, summary và số liệu tài nguyên. Tách quyền đọc nhãn của bước chấm khỏi bước sinh. Ghi tiến độ vào một file `docs/GENERAL_QA_PROGRESS.md` khi bắt đầu triển khai, ghi nhật ký trong AGENT_LOG.md (`../docs/AGENT_LOG.md`). Không đưa PDF, model hoặc đầu ra dữ liệu vào Git.

**Việc mở đầu khi triển khai** là kiểm tra snapshot và danh sách 34 ca thiếu, sau đó chạy đối chứng 80 dev. Chọn lỗi bảng đầu tiên theo số paper bị ảnh hưởng và đối chiếu hình ảnh, ô đã trích, phép tính và trang được mở. Chỉ chuyển sang model mới khi đã chỉ ra bước nào đang làm mất thông tin.
