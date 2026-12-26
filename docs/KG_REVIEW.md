# Đánh giá Knowledge Graph ngày 26/12/2026

## Kết quả sau khi sửa bằng quy tắc

Đã dùng các đoạn văn hiện có, không gọi Qwen. Đã xem trước 18 cạnh EVALUATED_ON, kiểm tra đoạn gốc và bổ sung vào Neo4j. Số cạnh lưu tăng từ 133 lên 151 trên 95 bài. Quét lại bằng `python -m scripts.supplement_evaluations` trả về 0 cạnh mới. Lệnh mặc định chỉ xem trước, tùy chọn `--apply` ghi bổ sung. Kiểm tra nguồn trên 122.141 cạnh không phát hiện cạnh mất nguồn. Lớp truy vấn lọc riêng các nhãn mâu thuẫn rõ với văn bản, ví dụ trò chơi bị coi là tập dữ liệu. Các cạnh gốc vẫn được giữ để đối chiếu.

Truy vấn theo tên tập tìm lại 25/25 cặp trong bảng bên dưới, trước đó chỉ có 16/25 cặp trong đồ thị. Đây là mẫu dùng để sửa lỗi, chưa đo khả năng tổng quát trên mẫu độc lập. CIFAR10 và CIFAR-10 cùng trả 14 bài, KITTI trả 2, CNN trả 7. Truy vấn đồng thời CIFAR-10 và CIFAR-100 có 5 bài, lấy hợp có 15 bài. COCO và MS COCO cùng trả 0 bài xác nhận.

Đã trích được một kết quả có đủ tên mô hình, chỉ số và giá trị. Bài arXiv 2505.18608 trang 8 ghi Max-Former đạt accuracy 97,04% trên CIFAR10 ở T=4. Chưa đủ cơ sở để xếp hạng liên bài. Chưa trích đồng loạt điểm từ các bảng PDF.

## Mốc trước khi sửa

Đồ thị có ích khi tìm bài để đọc và kiểm tra trích đoạn. Kết quả trống chưa đủ để kết luận kho không có bài phù hợp. Chưa đủ dữ liệu để xếp hạng mô hình theo kết quả thực nghiệm.

## Phạm vi kiểm tra

Đối chiếu dữ liệu Neo4j với các đoạn văn thuộc phiên bản hiện hành trong PostgreSQL. Kiểm tra 18 truy vấn qua `graph_query.parse` và `confirmed`, không chấm câu trả lời sinh bởi Qwen. Kiểm tra nguồn tự động ở lần kiểm kê trước xác nhận 122.123 quan hệ có nguồn khớp. Phép kiểm tra này không đo độ đúng ngữ nghĩa.

| Quan hệ | Số cạnh | Số bài có quan hệ |
|---|---:|---:|
| MENTIONS | 111.905 | 1.898 |
| PROPOSES | 1.238 | 677 |
| USES | 871 | 537 |
| EVALUATED_ON | 133 | 84 |
| CITES | 39 | 37 |

Chỉ 16 bài có cả quan hệ dùng một thực thể loại Model và quan hệ đánh giá trên tập dữ liệu. Hai quan hệ trong cùng bài vẫn có thể thuộc hai thí nghiệm khác nhau. Không có cạnh EVALUATED_ON nào lưu giá trị ở trường `result_value`. Các số liệu có thể vẫn nằm trong văn bản hoặc bảng của PDF.

## Đọc mẫu bằng chứng

Đọc 10 cạnh đầu theo thứ tự tăng dần của edge_id ở mỗi nhóm USES, PROPOSES, EVALUATED_ON và MENTIONS. Đây là kiểm tra mẫu bằng AI. Ví dụ, cạnh 013de0 có câu trực tiếp mô tả việc dùng focal loss. Cạnh 04d326 dẫn đúng câu đánh giá trên MultiNews. Có những trường hợp động từ phù hợp nhưng loại thực thể sai hoặc quá rộng.

| Tiền tố edge_id | Quan sát |
|---|---|
| 0039d3 | CLaS-Bench được mô tả là benchmark nhưng gắn nhãn Method. |
| 01bcff | DeepPurpose là thư viện học sâu nhưng gắn nhãn Model. |
| 0629cf | Jelly Juice là trò chơi dùng để thử mạng nhưng gắn nhãn Dataset. |
| 0001ea | Ba tác vụ ZSD, FSD và ASD bị gộp thành một thực thể. |
| 000078 | Sai số bình phương trung bình được gắn nhãn Method. |

## Đối chiếu các phát biểu đánh giá trên tập dữ liệu

Tìm trong các đoạn ngoài danh mục tham khảo có tác giả trực tiếp mô tả việc thử nghiệm bằng tiếng Anh. Chuẩn hóa khoảng trắng và dấu nhấn Markdown. Tìm các cụm bắt đầu bằng “we” kèm động từ đánh giá, thử nghiệm hoặc báo cáo kết quả, theo sau trong khoảng 105 ký tự bởi “on” và tên tập dữ liệu. Danh sách dò gồm ImageNet, CIFAR-10, CIFAR-100, KITTI, COCO, SQuAD, MNIST, GLUE, BEIR, Flickr30k, MS MARCO, Cityscapes và Pascal VOC. Mỗi cặp bài và tập dữ liệu chỉ tính một lần. Đọc lại đoạn trích, gộp cách viết CIFAR có và không có dấu gạch nối, giữ riêng ImageNet-1K.

| arXiv | Trang trong chỉ mục | Có EVALUATED_ON | Thiếu EVALUATED_ON |
|---|---:|---|---|
| 1901.06852 | 5 | — | MNIST |
| 1906.06310 | 7 | KITTI | — |
| 1910.04112 | 4 | MNIST | — |
| 1910.09024 | 5 | CIFAR-10 | — |
| 1912.11316 | 9 | MNIST | — |
| 2002.07520 | 1 | — | CIFAR-10 |
| 2003.14348 | 8 | CIFAR-100, ImageNet | — |
| 2006.05720 | 6 | — | CIFAR-10 |
| 2012.02818 | 13 | CIFAR-10 | — |
| 2012.03420 | 8 | CIFAR-10 | — |
| 2012.04837 | 8 | CIFAR-10 | — |
| 2101.06742 | 7 | — | KITTI |
| 2306.06581 | 33 | — | MNIST |
| 2502.07783 | 8 | — | CIFAR-10 |
| 2507.14625 | 10 | CIFAR-10 | — |
| 2510.05014 | 12 | Flickr30k | — |
| 2510.17303 | 7 | — | MNIST |
| 2512.21011 | 4 | — | CIFAR-10 |
| 2512.21011 | 5 | CIFAR-100, ImageNet-1K | — |
| 2601.02307 | 8 | GLUE | — |
| 2601.03258 | 2 | BEIR | — |
| 2601.11864 | 6 | — | GLUE |
| 2601.17500 | 8 | BEIR | — |

Đồ thị lưu được 16/25 cặp trong mẫu (64%). Mẫu ưu tiên câu tường minh, chỉ lấy tập khớp đầu tiên của mỗi phát biểu và không đại diện cho mọi cách diễn đạt. Không dùng tỷ lệ này làm độ chính xác chung hay độ bao phủ toàn kho.

## Khả năng truy vấn và thứ tự sửa

1. Chuẩn hóa tên và giải quyết trường hợp trùng tên theo loại thực thể. Hỏi CIFAR-10 trả 5 bài. Hỏi CIFAR10 bị đánh dấu mơ hồ dù có 2 bài khác lưu theo tên này. CNN và MS COCO cũng mơ hồ. Cần giữ riêng các biến thể thực sự khác nhau.
2. Cải thiện nhận diện quan hệ đánh giá. Bài 2101.06742 trang 7 có câu trực tiếp đánh giá trên KITTI nhưng chỉ lưu MENTIONS. Chạy lại 25 cặp trên và thêm đối chứng âm, đặc biệt các câu chỉ trích dẫn kết quả của nghiên cứu khác.
3. Phân biệt truy vấn tìm bài với truy vấn xếp hạng. Câu “Mô hình nào tốt nhất trên CIFAR-10?” được phân tích thành điều kiện EVALUATED_ON duy nhất. Cần liên kết mô hình, tập, tập con, chỉ số, giá trị, điều kiện và nguồn trong cùng thí nghiệm trước khi xếp hạng.

Câu hỏi tiếng Việt và tiếng Anh về BERT đều trả 5 bài, Adam đều trả 17 bài. Kết hợp USES BERT với EVALUATED_ON SQuAD trả 0 bài khi lấy giao và 5 bài khi lấy hợp. Đây là kết quả chức năng ở thời điểm kiểm tra, chưa xác nhận tìm đủ mọi bài liên quan.
