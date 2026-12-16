# Kết quả hỏi đáp trên PDF · B0 và bản tối ưu cuối

Đánh giá hồi quy trên 268 câu thuộc 24 PDF, cùng Qwen 3.5 4B, ngữ cảnh 4.096 token và cùng dữ liệu nguồn. Mỗi câu bắt đầu một hội thoại mới. Chỉ dùng câu hỏi và PDF khi sinh đáp án. Đáp án tham chiếu dùng ở bước chấm.

## Các bước cải tiến

1. Trên nền tìm kiếm BM25 và E5 của B0, điều chỉnh xếp hạng, bổ sung ngữ cảnh lân cận và giữ số trang.
2. Đọc riêng vùng công thức, bảng và mã giả. Đối chiếu ký hiệu, hàng cột và thứ tự thao tác với PDF.
3. Kiểm tra bằng chứng theo từng ý. Khi thiếu dữ kiện, tìm thêm đoạn liên quan và giới hạn kết luận theo nguồn.
4. Nhận diện ý định bằng quy tắc và gọi Qwen khi chưa rõ. Phân biệt tra cứu ngắn, giải thích, so sánh và mã giả. Gắn trích dẫn theo đoạn.

## Kết quả

| Nhóm | Số câu | Điểm B0 | Điểm cuối | B0 (%) | Cuối (%) | Chênh lệch (điểm %) |
|---|---:|---:|---:|---:|---:|---:|
| Toán | 90 | 50.5 | 56 | 56.11 | 62.22 | +6.11 |
| Thuật toán và mã giả | 66 | 29.5 | 49 | 44.70 | 74.24 | +29.55 |
| Bảng | 58 | 33 | 53.5 | 56.90 | 92.24 | +35.34 |
| Thiếu chứng cứ | 54 | 27 | 46 | 50.00 | 85.19 | +35.19 |
| Tổng | 268 | 140 | 204.5 | 52.24 | 76.31 | +24.07 |

| Chỉ số | B0 | Bản cuối |
|---|---:|---:|
| Câu hoàn tất | 268 | 268 |
| Đủ điểm | 97 | 186 |
| Đúng một phần | 86 | 37 |
| Không đạt | 85 | 45 |
| Dẫn đủ trang tham chiếu | 174 | 214 |
| Đủ điểm và dẫn đủ trang | 78 | 162 |
| Trung vị giây/lượt | 5.72 | 9.29 |

## Cách đọc kết quả

- Chấm bằng AI theo thang 1 cho câu đủ ý, 0,5 cho câu đúng một phần và 0 cho câu sai, thiếu ý cốt lõi hoặc lỗi. Tỷ lệ điểm gồm điểm một phần. Đủ trang chỉ xét các trang tham chiếu có trong danh sách trích dẫn.
- B0 dùng kết quả lịch sử đã chấm và chạy bù 34 ca vượt giới hạn 50 trang. Bản cuối chạy mới với trần 200 trang như lượt bù, dùng lại chỉ mục PDF. Không tính thời gian trình duyệt. Khác biệt bộ nhớ đệm và lần thử lại có thể ảnh hưởng thời gian.
- Bản cuối có 55 lượt bị ngắt vì RAM trống xuống dưới 1 GiB. Mỗi câu chỉ tính kết quả hoàn tất. Trung vị loại trừ thời gian của các lượt bị ngắt.
- Đã dùng bộ câu này trong quá trình phân tích lỗi. Kết quả phản ánh hồi quy khi hỏi từng PDF, chưa đo khả năng tổng quát hóa trên bài mới hoặc hỏi toàn kho. Các bước thay đổi được đánh giá chung, không tách riêng mức đóng góp.

Xem [hướng dẫn tái lập](RUNBOOK.md).
