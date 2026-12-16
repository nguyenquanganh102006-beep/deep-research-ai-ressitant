> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Thử phân loại ý định bằng Qwen 3.5 4B

Chạy lại bằng `python -m scripts.trial_intent` với Ollama local. Bảy nhóm, 53 câu độc lập do người thực hiện thử nghiệm soạn và gán nhãn. Bộ bổ sung được soạn sau khi xem một phần kết quả lượt đầu, không phải tập kiểm định độc lập. Không có lịch sử chat. Chưa đo tìm nguồn hay đáp án cuối.

| Bộ | Quy tắc | Qwen | Kết hợp mô phỏng |
|---|---:|---:|---:|
| Ban đầu | 28/33 | 30/33 | 33/33 |
| Bổ sung | 17/20 | 18/20 | 20/20 |
| Tổng | 45/53 | 48/53 | 53/53 |

Mô phỏng giữ nhãn quy tắc khi có, dùng Qwen cho 22 câu mặc định tra cứu. Trung vị một lượt Qwen 1,073 giây, lần đầu 10,921 giây. Trung bình tăng ước tính 0,442 giây mỗi câu nếu chỉ gọi cho nhóm mặc định với thời gian đã đo. Chưa tính tải lại model khi dùng thưa. Qwen tự điền lĩnh vực ở nhiều câu thiếu thông tin và nhầm 5 định nghĩa thành tra cứu. Không tự động đưa lĩnh vực suy đoán vào truy vấn. Chưa bật trên giao diện.

| Câu | Nhãn dự kiến | Quy tắc | Qwen | Kết hợp | Chủ đề Qwen | Lĩnh vực Qwen | Giây |
|---|---|---|---|---|---|---|---:|
| Mã giả là gì? | definition | definition | lookup | definition | Mã giả | Computer Science | 10.921 |
| DFS trong đồ thị là gì? | definition | definition | lookup | definition | DFS | Computer Science | 1.12 |
| DFS trong xử lý tín hiệu là gì? | definition | definition | lookup | definition | DFS | xử lý tín hiệu | 1.106 |
| What is a loss function? | definition | definition | definition | definition | loss function | machine learning | 1.055 |
| Cho mình biết khái niệm overfitting. | definition | definition | definition | definition | overfitting | machine learning | 1.087 |
| Mã giả của DFS là gì? | pseudocode | pseudocode | pseudocode | pseudocode | DFS | Computer Science | 1.046 |
| Viết giả mã cho BFS | pseudocode | pseudocode | pseudocode | pseudocode | BFS | Computer Science | 1.128 |
| Show me Dijkstra pseudocode | pseudocode | pseudocode | pseudocode | pseudocode | Dijkstra | Computer Science | 1.13 |
| Cho mình các dòng lệnh giả để duyệt cây theo chiều sâu | pseudocode | lookup | pseudocode | pseudocode | duyệt cây theo chiều sâu | computer science | 1.271 |
| So sánh CNN với RNN | compare | compare | compare | compare | CNN so với RNN | Machine Learning | 1.152 |
| BFS và DFS khác nhau ở đâu? | compare | compare | compare | compare | BFS và DFS | Computer Science | 1.135 |
| Contrast LSTM and GRU | compare | compare | compare | compare | LSTM and GRU | Machine Learning | 1.126 |
| Đặt BERT cạnh GPT để chỉ ra điểm giống và khác | compare | lookup | compare | compare | BERT vs GPT | NLP | 1.096 |
| Tóm tắt bài này | overview | overview | overview | overview |  |  | 0.915 |
| Tổng quan nghiên cứu về object tracking | overview | overview | overview | overview | object tracking | computer vision | 1.046 |
| Give me an overview of image segmentation | overview | overview | overview | overview | image segmentation | computer vision | 1.036 |
| Điểm qua những hướng nghiên cứu gần đây về dịch máy | overview | lookup | overview | overview | dịch máy | công nghệ thông tin | 1.131 |
| Giải thích kỹ từng bước của Adam | deep | deep | deep | deep | Adam | machine learning | 1.063 |
| Walk me through backpropagation | deep | deep | deep | deep | backpropagation | machine learning | 1.118 |
| Phân tích chuyên sâu kiến trúc Transformer | deep | deep | deep | deep | Transformer | Computer Science | 1.038 |
| Bóc tách từng giai đoạn của pipeline này thật cặn kẽ | deep | lookup | deep | deep | pipeline |  | 1.026 |
| Hạn chế của nghiên cứu là gì? | explain | explain | explain | explain | nghiên cứu |  | 1.018 |
| Các biến thể của CNN là gì? | explain | explain | explain | explain | CNN | Computer Science | 1.064 |
| Cơ chế attention hoạt động ra sao? | explain | explain | explain | explain | cơ chế attention | machine learning | 1.086 |
| Vì sao mô hình này dễ bị quá khớp? | explain | lookup | explain | explain | quá khớp | machine learning | 1.074 |
| What are the main contributions of this paper? | explain | explain | explain | explain | main contributions |  | 1.004 |
| Điều kiện dừng của DFS là gì? | lookup | lookup | lookup | lookup | DFS | Computer Science | 1.023 |
| Hàm mất mát của mô hình là gì? | lookup | lookup | lookup | lookup | Hàm mất mát | Machine Learning | 1.079 |
| What is the runtime of BFS? | lookup | lookup | lookup | lookup | BFS | computer science | 1.07 |
| Bảng 2 báo cáo F1 bao nhiêu? | lookup | lookup | lookup | lookup | F1 | Table 2 | 1.085 |
| Tác giả dùng tập nào để huấn luyện? | lookup | lookup | lookup | lookup | tập huấn luyện |  | 1.054 |
| What does PCA stand for? | lookup | lookup | lookup | lookup | PCA | Computer Science | 1.073 |
| F1 của mô hình trong bảng 3 cao hơn baseline bao nhiêu? | lookup | lookup | lookup | lookup | F1 |  | 1.007 |
| Gradient clipping là gì? | definition | definition | lookup | definition | Gradient clipping | Machine Learning | 1.334 |
| What is precision in information retrieval? | definition | definition | lookup | definition | precision | information retrieval | 1.103 |
| Viết mã giả của thuật toán Kruskal | pseudocode | pseudocode | pseudocode | pseudocode | Thuật toán Kruskal | Computer Science | 1.267 |
| Give pseudocode for merge sort | pseudocode | pseudocode | pseudocode | pseudocode | merge sort | computer science | 1.143 |
| GRU khác LSTM như thế nào? | compare | compare | compare | compare | GRU và LSTM | Machine Learning | 1.104 |
| Đối chiếu K-means và DBSCAN về cách tạo cụm | compare | lookup | compare | compare | K-means và DBSCAN | machine learning | 1.209 |
| Tóm tắt nghiên cứu này | overview | overview | overview | overview |  |  | 0.957 |
| Give a literature review of neural ranking | overview | overview | overview | overview | neural ranking | computer science | 1.113 |
| Giải thích chi tiết phép chập | deep | deep | deep | deep | phép chập |  | 1.053 |
| Break down every stage of this training procedure in depth | deep | deep | deep | deep | training procedure |  | 1.027 |
| Tại sao cần chuẩn hóa trước khi phân cụm? | explain | lookup | explain | explain | chuẩn hóa | machine learning | 1.089 |
| How does dropout work? | explain | explain | explain | explain | dropout | machine learning | 1.022 |
| Nêu những điểm yếu khi áp dụng phương pháp này vào thực tế | explain | lookup | explain | explain | phương pháp |  | 1.039 |
| Mô hình có mấy tầng? | lookup | lookup | lookup | lookup | Mô hình |  | 0.989 |
| Batch size của thí nghiệm là gì? | lookup | lookup | lookup | lookup | Batch size | machine learning | 1.046 |
| Which GPU was used? | lookup | lookup | lookup | lookup |  |  | 0.937 |
| Thí nghiệm mất bao lâu? | lookup | lookup | lookup | lookup | Thí nghiệm |  | 1.011 |
| What is the stopping condition for this loop? | lookup | lookup | lookup | lookup | stopping condition |  | 1.006 |
| Ở lần chạy thứ hai, nhóm dùng seed nào? | lookup | lookup | lookup | lookup | seed |  | 0.972 |
| Trong bài này ai là tác giả chính? | lookup | lookup | lookup | lookup | tác giả chính | academic document | 1.119 |
