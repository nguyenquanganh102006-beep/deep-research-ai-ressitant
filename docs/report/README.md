# Hồ sơ viết báo cáo DeepResearch Lite

Bản tổng hợp ngày 16/12/2026. Bắt đầu với [kiến trúc và cách chạy](../../README.md), [kết quả chính thức](../FINAL_BENCHMARK.md) và [điểm từng câu](scores.csv). Mã ứng dụng được chốt tại [9c093fe](https://github.com/nguyenquanganh102006-beep/deep-research-ai-ressitant/tree/9c093fe).

## Cách sử dụng số liệu

Trong phần thực nghiệm chính, chỉ so sánh B0 với bản tối ưu cuối và mô tả các bước cải tiến. Ưu tiên FINAL_BENCHMARK.md khi các bản ghi cũ dùng cùng tên phiên bản nhưng khác phạm vi. Kế hoạch mô tả mục tiêu. Muốn kết luận đã thực hiện, cần đối chiếu nhật ký, kết quả và mã nguồn.

- **Phạm vi**. 268 câu trên 24 PDF, mỗi câu bắt đầu với lịch sử trống. Phép đo này không đại diện cho hỏi toàn kho 2.000 bài. Bộ câu đã được dùng để phân tích lỗi nên kết quả chỉ đo hồi quy.
- **Thiết lập**. Hai manifest ghi Qwen 3.5 4B Q4_K_M, ngữ cảnh 4.096 token, seed 45, top_k 4 và tối đa 6 đoạn. Nhánh phân loại và tổng hợp có thể dùng cấu hình riêng. B0 lấy từ lượt lưu trước, gồm 34 câu chạy bù. Bản cuối chạy lại đủ 268 câu, có 55 lượt thử bị ngắt do RAM.
- **Chấm điểm**. AI cho 0, 0,5 hoặc 1 điểm theo mức đáp ứng câu hỏi và đáp án tham chiếu. Tỷ lệ điểm tăng từ 140/268 (52,24%) lên 204,5/268 (76,31%). Số câu đạt trọn điểm tăng từ 97 lên 186. Số câu vừa trọn điểm vừa dẫn đủ trang tăng từ 78 lên 162.
- **Đánh đổi**. Trung vị thời gian mỗi lượt tăng từ 5,72 lên 9,29 giây. Số đo loại trừ các lượt bị ngắt và thời gian trình duyệt. Khác biệt bộ nhớ đệm cũng có thể ảnh hưởng kết quả.

### So sánh theo từng câu

| Nhóm | Tăng điểm | Giữ điểm | Giảm điểm |
|---|---:|---:|---:|
| Toán | 28 | 40 | 22 |
| Thuật toán và mã giả | 33 | 28 | 5 |
| Bảng | 24 | 31 | 3 |
| Thiếu chứng cứ | 28 | 24 | 2 |
| Tổng | 113 | 123 | 32 |

Trong 32 câu giảm điểm, 22 câu thuộc nhóm toán. Vì vậy cần trình bày cả những trường hợp suy giảm khi thảo luận kết quả. Chưa có phép đo tách riêng đóng góp của từng thay đổi.

Trong [scores.csv](scores.csv), mỗi dòng ghép hai kết quả theo id. Các cột points là điểm nội dung, pages_covered bằng 1 khi có trang tham chiếu và dẫn đủ các trang đó, seconds là thời gian xử lý. Có thể tính lại bảng bằng cách so sánh final_points với b0_points. [Mã tổng hợp](../../scripts/report_final.py) kiểm tra mã băm trước khi xuất kết quả. Git chỉ cung cấp số đo, không kèm đề, đáp án, PDF hoặc lịch sử chat. Xem [hướng dẫn tái lập](../RUNBOOK.md).

## Tài liệu theo từng phần báo cáo

| Phần | Nguồn nên đọc |
|---|---|
| Mục tiêu và thiết kế | [Phiên bản ban đầu](history/MVP_PDF_QA.md), [nhật ký khởi đầu](history/WORKLOG-2026-10-20.md), [kiểm tra pipeline](history/PIPELINE_SANITY_REPORT.md) |
| Dữ liệu | [Bộ đánh giá](../data/BENCHMARK_DATASET_SUMMARY.md), [Catalog B](../data/CATALOG_V1.md), [Corpus C](../data/CORPUS_V1.md) |
| Chọn mô hình | [Sàng lọc 22 mô hình](history/LOCAL_LLM_SCREENING_REPORT.md), [tiến độ](history/LOCAL_LLM_BENCHMARK_PROGRESS.md), [chọn ứng viên](history/BENCHMARK_CANDIDATE_SELECTION.md), [độ ổn định](history/PHASE5_REPEAT_SEED_COMPARISON.md) |
| Đọc hình và bảng | [Khảo sát](history/LOCAL_LLM_VISION_TRACK_RESEARCH.md), [đối chiếu hình và văn bản](history/TRACK_C_PAIRED_COMPARISON.md) |
| Cải tiến | [B0](history/FROZEN_B0_PROGRESS.md), [tối ưu Qwen](history/QWEN35_4B_OPTIMIZATION_REPORT.md), [bảng, thuật toán và thiếu chứng cứ](history/GENERAL_QA_PROGRESS.md), [phân loại ý định](history/INTENT_PILOT_2026-12-16.md) |
| Tích hợp và trải nghiệm | [RTX 4050](history/RTX_4050_ACCEPTANCE.md), [giao diện](history/QA_FRONTEND_2026-12-16.md), [độ sâu câu trả lời](history/QA_ADAPTIVE_2026-12-16.md), [1.000 câu hỏi](history/QA_1000_PROGRESS.md) |

Đợt 1.000 câu ghi nhận 998 lượt có trích dẫn qua nhiều vòng sửa. Chỉ số này đo sự hiện diện của trích dẫn. Không suy ra độ chính xác 99,8% hay gộp với 268 câu. Bản clone sạch trên Windows vượt qua 310 kiểm thử tự động với Python 3.11 và các mô hình đã có trên máy. Các kiểm thử này đánh giá chức năng phần mềm.

## Kế hoạch gốc


- [DeepResearch AI Research Assistant](plans/DeepResearch_Dataset_Corpus_Plan_V2.1.md)
- [KẾ HOẠCH BENCHMARK NHIỀU LOCAL LLM CHO DEEPRESEARCH AI RESEARCH ASSISTANT](plans/PLAN_BENCHMARK_LOCAL_LLM_DEEPRESEARCH.md)
- [Kế hoạch cải tiến luồng hỏi đáp PDF theo từng lỗi](plans/PLAN_CAI_TIEN_PIPELINE_THEO_LOI.md)
- [PLAN — Kiểm tra & ổn định pipeline MVP trước khi benchmark LLM](plans/PLAN_KIEM_TRA_PIPELINE_MVP.md)
- [Plan tích hợp Deep Research trên RTX 4050](plans/PLAN_TICH_HOP_DEEP_RESEARCH_RTX_4050.md)
- [Tối ưu Qwen 3.5 4B cho hỏi đáp PDF trên RTX 4050](plans/PLAN_TOI_UU_QWEN35_4B.md)
- [Kế hoạch tối ưu tổng quát Table, Code và Negative](plans/PLAN_TOI_UU_TONG_QUAT_TABLE_CODE_NEGATIVE.md)
