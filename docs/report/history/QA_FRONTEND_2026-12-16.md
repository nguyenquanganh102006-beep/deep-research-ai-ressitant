> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Kiểm thử DeepResearch Lite ngày 16/12/2026

## Kết luận

Vòng kiểm tra cuối không phát hiện lỗi mới trong phạm vi đã thử. Bộ unittest qua 266/266. Đã mở lại cả ba tab trên cổng 8501 sau triển khai. Các câu hỏi chạy trên Chrome và Streamlit riêng ở cổng 8527 với Qwen 3.5 4B qua Ollama, kho thật, PDF thử và SQLite tách biệt. Có 27 lượt ghi vào lịch sử thử nghiệm, gồm các lần chạy lại và một lượt lỗi dấu câu trước khi sửa. Đây không phải 27 câu độc lập hay phép đo độ chính xác.

## Chức năng và cách kiểm tra lại

| Thao tác | Kết quả quan sát |
|---|---|
| Toàn kho, hỏi “MLP là gì” | Trước sửa bỏ sót “multilayer perceptron”. Sau sửa tìm được mô tả mạng truyền thẳng, lớp vào, lớp ẩn và lớp ra. Mở ảnh nguồn arXiv 1909.00489 trang 12 từ lịch sử. |
| Hỏi “CNN là gì?” rồi “Nó khác RNN như thế nào?” | Lượt đầu từng lạc sang bảng phân đoạn ảnh ở câu thứ hai. Chạy lại sau sửa, câu sau phân biệt tích chập với trạng thái hồi tiếp và dẫn riêng hai nguồn. |
| Hỏi BERT, BM25, Transformer bằng tiếng Việt hoặc Anh | Có trả lời và trích dẫn theo chủ đề. Chưa thẩm định độc lập mọi phát biểu. |
| Hỏi đội vô địch World Cup nam 2018 | Mô hình nêu không đủ chứng cứ trong các đoạn đã lấy. |
| Chỉ gửi dấu câu | Nhắc nhập chữ hoặc số. Không ghi thêm lượt lỗi như trước. |
| Tìm trống, tìm chuỗi không có kết quả, dán URL PDF arXiv có version | Có hướng dẫn, báo không tìm thấy, nhận đúng bài 1802.09883 và tải được tệp có chữ ký PDF. |
| Hỏi sai số RSUM L=3, n=10⁶, Exp(1) trong Table II | Trả về 9,1 × 10⁻¹⁸. Mở ảnh trang 9, tải lại và mở lại đúng hội thoại của bài. |
| Tải PDF lỗi, PDF tự tạo hai trang, tải lại cùng nội dung, xem trước | Từ chối tệp sai chữ ký, xử lý tệp hợp lệ, mở lại cùng tài liệu và hiển thị ảnh trang. |
| Hỏi PDF thử về số ảnh, độ chính xác và thời gian, GPU | 475 ảnh trang 1, 92% và 17 giờ trang 2. Không đoán GPU. |
| Lịch sử | Tìm theo tiêu đề, phân biệt tiêu đề trùng bằng giờ, mở lại 14 tin nhắn, mở trích dẫn rồi tạo cuộc mới trống. |

## Trải nghiệm và giao diện

Trên Chrome 1366 × 900, hai lối vào từ trang chủ rõ ràng, có thể kiểm tra nguồn mà không phải tìm lại bài. Lịch sử dài và các hộp nguồn chiếm khá nhiều chiều dọc. Đã sửa tiêu đề ngày bị che, gọn nhãn trích dẫn, dịch tên vùng nguồn và bỏ số trang trùng. Trên khung 390 × 844 trước sửa, thanh bên che nút điều hướng. Sau sửa ba tab đều bấm được, bề rộng nội dung không vượt khung.

## Phạm vi

Hỏi tiếp chỉ xử lý một số cách tham chiếu ngắn ngay sau câu định nghĩa. V7 dùng cho từng PDF, hỏi toàn kho dùng tìm kiếm đa nguồn. Không đánh giá mọi tài liệu, mọi trình duyệt, thiết bị vật lý hay tải đồng thời nhiều người. Lịch sử cũ không được tạo lại. Có thể chạy lại kiểm thử tự động bằng `python -m unittest discover -s tests` trong môi trường dự án.

## Vòng kiểm thử mở rộng sau 11 giờ

Đã chạy thêm 52 lượt hỏi thật trên cổng thử, gồm các lần lặp. Con số này không bao gồm tình huống giả lập mất tệp. Vòng cuối có 11 lượt, cả 11 có trích dẫn. Đã kiểm tra thủ công nội dung và số nguồn trong lịch sử. Đây là kiểm thử chức năng, chưa phải phép đo độ đúng trên tập độc lập.

| Tình huống | Trước sửa | Kết quả vòng cuối |
|---|---|---|
| Mở lại trích dẫn có đường dẫn không còn tồn tại | Ngoại lệ, mất ô hỏi | Thông báo theo trang, vẫn hỏi tiếp được |
| MLP, số lớp ẩn, tên hàm kích hoạt | Lạc sang một thí nghiệm, có lúc chép sai công thức | Giữ nguồn trang 12, trả lời một hoặc nhiều lớp ẩn, ReLU và tanh |
| So sánh SVM và PCA | Có thể ghép chung trích dẫn | Hai nguồn riêng |
| LSTM | Sao chép số tài liệu tham khảo nội bộ | Dẫn đúng số nguồn của ứng dụng |
| What is BERT? rồi How does it differ from CNN? | Lạc sang ConvLSTM | Đúng cặp BERT và CNN, hai nguồn |
| PDF riêng, PDF của kho | Kiểm tra hồi quy | Tải lại, xem trước, số liệu, thiếu thông tin GPU, tải bài, mở trang 9, tải lại lịch sử đều đạt |

Kiểm tra trên Chrome ở chiều rộng 1366 và 390 px. Ba tab không tràn ngang ở 390 px. Câu hỏi dài có thể bị rút gọn trong thanh bên, xem toàn bộ trong hội thoại. Trên máy tính, nguồn dài vẫn chiếm nhiều diện tích nhưng có thể thu gọn. Lần cuối qua 271/271 unittest và mở được ba tab trên 8501. Không phát hiện thêm lỗi trong các ca cuối.

Giữ ngữ cảnh chỉ áp dụng với cách hỏi tiếp được nhận diện. Các hội thoại cũ thiếu đoạn nguồn lưu kèm có thể cần hỏi lại câu định nghĩa. Không xác nhận độ chính xác cho mọi câu hỏi và mọi PDF.

## Vòng mở rộng từ 11h24 ngày 16/12/2026

Chrome thật với Qwen 3.5 4B, kho đang có và lịch sử thử riêng trên 8527. Ghi nhận 33 câu khác nhau, 32 lượt có phản hồi và 1 lượt bị ngắt khi thử gửi liên tiếp trước sửa. Đây là số lượt thao tác, không phải điểm đúng. Hai lần chạy script chọn bài đọc nhầm thư mục lịch sử và một lần chờ nhầm lượt mới nhất khi có phiên khác ghi xen vào. Kiểm tra lại bằng SQLite, mở lại hội thoại và chạy riêng với câu mới.

| Khu vực | Phát hiện và kết quả sau sửa |
| --- | --- |
| Tìm bài | “neural networks” ban đầu có 0/20 kết quả hỏi được. Sau ưu tiên tiêu đề đã lập chỉ mục có 20/20. Link arXiv kèm tham số và số trang tìm đúng bài. Thử thêm ô trống, không khớp và tải PDF. |
| Toàn kho | F1 từng bị lẫn với kết quả riêng của một nghiên cứu. Câu mới cho đúng trung bình điều hòa precision và recall. MLP có định nghĩa và nguồn. CNN có mô tả các lớp nhưng ví dụ vẫn thiên về ứng dụng của bài được trích. Đã thử thêm GRU, LSTM, TF-IDF, GAN, VAE, NDCG, BLEU, ROUGE và câu thiếu chứng cứ. |
| PDF riêng | Từ chối tệp hỏng, thử nạp hai lần, xem trang. Xác nhận 816 ảnh, 6 camera, 29 giờ, 87%, 2 người kiểm tra và không bịa số lõi CPU. Kiểm tra dấu câu và chuỗi 2.001 ký tự. |
| V7 chọn bài | arXiv 1802.09883 từng tìm sai trang 8. Sau ưu tiên khối đầu bài, xác nhận tiêu đề, Ingo Müller, Torsten Hoefler và Gustavo Alonso ở trang 1. Sửa cách đọc ký tự ghép sau lần ghi sai họ Hoefler. Thử mở ảnh trang, tải xuống và tải lại lịch sử. |
| Hội thoại | Quan sát từ cửa sổ khác thấy trạng thái chờ và kết quả tự cập nhật. Tìm LÕI CPU ra hội thoại bắt đầu bằng câu tiếng Anh. Trò chuyện mới xóa bộ lọc. Hai vùng cùng trang nằm trong một mục. |

Giao diện có phân cấp rõ, ba tab vừa màn hình 390 px và 1366 px. Trên điện thoại, phần nguồn vẫn chiếm nhiều chiều dọc nên gộp các vùng cùng loại theo trang. Kiểm tra bản chạy 8501 sau khởi động lại, cả ba tab mở được và không tràn ngang. 275/275 kiểm thử tự động đạt. Vòng cuối chưa thấy lỗi mới trong các ca trên. Thời gian có thể dao động khi tải mô hình hoặc chạy song song. Chưa đo độ chính xác toàn kho hoặc độ ổn định dưới tải dài.
