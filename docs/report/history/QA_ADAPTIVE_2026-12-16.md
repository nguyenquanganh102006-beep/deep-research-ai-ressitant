> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Kiểm tra khả năng điều chỉnh độ sâu ngày 16/12/2026

Chạy Qwen 3.5 4B qua Ollama với kho cục bộ. Thử 5 lượt gọi pipeline, sau đó 15 lượt trên Chrome với Streamlit 8527, lịch sử và PDF thử tách riêng. Các lượt trải qua nhiều phiên bản trong quá trình sửa. Đây là kiểm thử chức năng theo mẫu, không phải điểm chính xác.

| Yêu cầu | Bằng chứng đã xem |
|---|---|
| Định nghĩa | CNN có ba mục về bản chất, cấu trúc và ví dụ nhận dạng chữ viết tay. |
| Giải thích | Hỏi về single target tracking trong video. Đã có mô hình hóa, phát hiện, định vị, cập nhật và hạn chế. Bản đầu lẫn theo dõi hạt, đã chỉnh ưu tiên chứng cứ cùng phương pháp. Vẫn cần đối chiếu các nhận xét về chỉ số. |
| Giải thích kỹ | Hỏi tiếp sau CNN ra sáu mục. PDF hiệu chuẩn hai trang cho h = 2x + 1 và y = h / 3, ví dụ x = 4, h = 9. Bài arXiv 1802.09883 trả lời RSUM với trang 6, 8, 9, 10. Mở được ảnh trang và lịch sử. Thuật ngữ chuyên môn có thể dịch chưa chuẩn. |
| So sánh | Một lần thiếu dòng RNN. Sau sửa Chrome kiểm tra đủ hai dòng cho CNN với RNN và LSTM với GRU. Mỗi dòng có cách làm, ưu, nhược và nguồn. Bảng cuộn trong tin nhắn ở 360 và 390 px. |
| Tổng quan | Tổng quan GNN dẫn 5 bài khác nhau. PDF riêng chỉ tổng hợp trong tài liệu đã chọn và hiện lưu ý phạm vi. |
| Tra số liệu | Hỏi độ chính xác trả 87% trang 2. Hỏi giá trị y được 3. Không tự chuyển sang bài giải dài. |

290/290 unittest đạt, gồm 9 kiểm thử mới về định tuyến, phạm vi, câu nối tiếp, kết quả thiếu, trích dẫn và bảng. Sau khởi động lại 8501, cả ba tab mở được ở 360, 768 và 1.366 px. Không gửi câu thử vào lịch sử chính.

Độ trễ Chrome ghi nhận khoảng 4,7–4,8 giây với hai câu số liệu và 7,8–26,9 giây với các câu mở, gồm thời gian khởi tạo nếu có. Chưa chạy lại bộ 1.000 câu. Kiểm tra số nguồn hợp lệ không bảo đảm mọi phát biểu được nguồn xác nhận.

## 2026-12-16 18:16 (Asia/Saigon) · Kiểm tra lại hỏi PDF và toàn kho, tối đa 7 câu

- Kiểm tra phân loại câu hỏi, tìm cụm từ, tổng hợp nhiều chủ đề và từ chối khi thiếu mã tài liệu. Chạy Qwen trên kho và Chrome với lịch sử riêng. Một số câu vẫn diễn đạt quá rộng hoặc dịch thuật ngữ nông nghiệp chưa sát.
- Lượt PDF 62–64 vào nhầm PDF trước khi chuyển tài liệu hoàn tất. Đã giữ tác vụ lập chỉ mục khi đổi tab và ngăn hỏi PDF cũ trong lúc chờ. Sau khi sửa nút xử lý bị ẩn khi khung tải lên gập, Chrome chuyển tab lúc lập chỉ mục, trở lại đúng Camera validation report, xem trang và mở chat mới thành công.
- PDF thử 2 trang, Qwen 3.5 4B trả đúng 472 ảnh, 8 camera, 11 lớp, 5 fold, 13 giờ, 93%, batch 32 trong 7 câu (10,8 giây). Câu đầu dẫn thừa trang 2. Tóm tắt 9,8 giây, hỏi số camera 4,7 giây đúng 8 trong một câu.
- 296/296 unittest đạt. Chrome kiểm tra 3 tab ở 1366, 768 và 360 px trên 8501, không tràn ngang. Chưa chạy lại 1.000 câu.
