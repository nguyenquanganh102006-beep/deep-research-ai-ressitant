> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu. Đã đếm lại trường cites trong 1.000 dòng gốc. Có 998 lượt có trích dẫn, gồm 463 + 450 + 44 + 41 theo bốn nhãn loại trừ nhau. Hai lượt còn lại thiếu trích dẫn.

# Kiểm thử 1.000 câu hỏi mới

Cập nhật 2026-12-16 13:37:55 (giờ máy)

Đã xử lý **1000/1000** qua pipeline với Qwen 3.5 4B. Tệp kết quả cục bộ ở `%TEMP%/dr_qa1000/results.jsonl`.

- Có trích dẫn — 463
- Khớp tên và có nguồn — 450
- Cần đối chiếu tên — 44
- Cần rà trang — 41
- Thiếu trích dẫn — 2

Đối chiếu tự động chỉ để khoanh vùng lỗi. Có trích dẫn chưa đảm bảo nội dung đúng. Tên viết tắt có thể có nhiều nghĩa.

## Tổng kết ngày 16/12/2026

Đã hoàn tất 1.000 lượt chính, 23 lượt kiểm tra bổ sung trên pipeline và 4 lượt qua Chrome với lịch sử riêng. Kiểm tra không trùng nguyên văn khi chuyển chữ thường trên cả 1.027 câu. Nhiều câu dùng chung mẫu với bài hoặc thuật ngữ khác. Mô hình Qwen 3.5 4B chạy bằng Ollama. Luồng theo bài dùng V7, toàn kho dùng nhiều nguồn. Không dùng tập test đóng băng.

| Nhóm | Số câu chính |
|---|---:|
| Thuật ngữ | 427 |
| Phương pháp, bài toán, tác giả | 210 |
| Bảng, hình, thuật toán | 80, 70, 25 |
| Kết quả, hạn chế | 90 |
| Thiếu thông tin | 50 |
| QASPER train/dev có PDF trong kho | 48 |

### Đọc kết quả

- 1.000 phản hồi, 998 có ít nhất một số nguồn hoặc trang thuộc ngữ cảnh. 2 câu thiếu trích dẫn. Số này không đo độ chính xác nội dung. Kết quả gộp nhiều vòng sửa, chưa chạy lại 1.000 câu trên phiên bản cuối.
- 44 ca lệch tên, 41 ca lệch trang so với nhãn tự tạo. Có nhiều nghĩa đúng của một chữ viết tắt và nhiều trang nhắc tới cùng bảng. Ví dụ Bảng 2 của bài LSC được nhắc ở trang 3, chú thích nằm trang 4.
- Rà lại tự động bằng văn bản PDF và đoạn đã dẫn. Trong 175 câu bảng/hình/thuật toán có 159 câu dẫn trúng ít nhất một trang có dòng nhãn tương ứng, 16 không khớp. Trong 427 câu thuật ngữ có 408 câu khớp cụm từ hoặc một phần tên trong nguồn, 19 chưa xác nhận bằng phép so chuỗi. Hai nhóm rà lại không cộng vào số cờ ban đầu. 398 câu còn lại không áp dụng hai phép rà đó. Có kiểm tra mẫu, chưa chấm thủ công toàn bộ.
- Thời gian trung bình 6,55 giây, trung vị 6,32 giây, phân vị 95 là 16,44 giây, tối đa 64,34 giây. Đo truy xuất và sinh đáp án, không tính trình duyệt.
- Các sửa đổi gồm ưu tiên cụm từ gốc kể cả từ ghép, giữ tên và nguồn riêng cho từng nghĩa, nhận diện câu hỏi dài, chuẩn hóa trích dẫn ngoặc tròn, xác định đúng nhãn bảng/hình/thuật toán, lấy cột và hàng cạnh chú thích, hạn chế suy diễn chữ viết tắt trong tiêu đề cột. Không có đáp án cố định theo từng câu.
- 23 câu mới chạy qua nhiều vòng bổ sung đều có nguồn. 17 câu theo bài đều dẫn đúng trang kỳ vọng và 6 thuật ngữ có tên gốc khi đối chiếu. Trong quá trình này có lần trả lời thiếu cột và diễn giải sai EPV, đã chỉnh tiếp và dùng câu mới kiểm tra. Hai câu cuối nêu đúng ý nghĩa dấu sao và hai mục tiêu tối ưu. Trong 4 câu Chrome, lượt đầu bỏ sót MLP. Sau sửa, hai câu cuối về MLP và BERT đều đúng tên và hiện nguồn.
- Trang chủ dễ phân biệt danh mục và kho hỏi đáp. Ba tab hiển thị vừa 360, 768, 1366 px sau khi sửa thanh trên cùng chồng lên nội dung cuộn. Chrome kiểm tra lại trên 8501 không gặp lỗi hiển thị mới. 281/281 unittest đạt.

Kết quả chi tiết giữ tại thư mục cục bộ (`../data/benchmark/local_llm_runs/qa_1000_20261216/`) được Git bỏ qua. results.jsonl là đợt chính, followup.jsonl là lượt bổ sung, ui.json là câu qua Chrome, audit.json dùng chỉ số bắt đầu từ 0. Không coi kết quả sàng lọc là kết luận cho mọi câu hỏi.
