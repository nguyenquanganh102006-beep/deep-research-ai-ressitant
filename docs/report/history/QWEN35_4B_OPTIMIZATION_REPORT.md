> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Kết quả tối ưu Qwen 3.5 4B trên RTX 4050

## Baseline B0 trên 120 câu dev

Qwen 3.5 4B Q4_K_M, seed 45, context 4096, giới hạn 220 token, temperature 0,15 và top_k 4. Đã kiểm tra đủ 120 ID duy nhất. Có 112 câu trả lời và 8 ca dừng do RAM dưới 1 GiB. Ca lỗi nhận 0 điểm.

| Nhóm | Số câu | Điểm nội dung sơ bộ |
|---|---:|---:|
| Code | 27 | 0,722 |
| Math | 40 | 0,513 |
| Table | 31 | 0,597 |
| Thiếu dữ kiện | 22 | 0,568 |
| Tổng | 120 | 0,592 |

Chấm sơ bộ bằng AI theo đáp án và rubric. Một phần ca Table và ca thiếu dữ kiện cuối được chấm với ID hiển thị. Còn thiếu duyệt chéo và xác minh đầy đủ nội dung trang trích dẫn.

Ollama đạt p50 5,58 giây và p95 15,12 giây trong 112 ca hoàn tất, gồm các lần nạp lại model. Pipeline đạt p50 5,83 giây và p95 28,40 giây với cùng tập đo. Không có câu bị cắt do hết token. Ở 92 ca có đáp án chạy thành công, 8 ca truy xuất thiếu ít nhất một trang chuẩn và 4 ca tìm đủ nhưng mất trang trong gói prompt theo telemetry.

## Thử tăng top_k từ 4 lên 6

Đo truy xuất CPU trên đủ 120 câu dev. Trong 98 câu có đáp án, số câu đủ tất cả trang chuẩn tăng từ 90 lên 96. Có 6 ca phục hồi và không mất ca nào. Lượt sinh đầu cuối trên mẫu sàng lọc 24 câu đang chạy. Mẫu này được chọn theo nhóm và ngôn ngữ với seed cố định sau khi baseline đã bắt đầu, không dùng điểm B0 để chọn.

Chưa có quyết định đổi mặc định. Chưa đánh giá lại hai tập lịch sử ngoài dev.

Lượt đầu cuối top_k 6 đã ghi đủ 24 kết quả, gồm 22 phản hồi và 2 lỗi RAM. Ca cuối trùng nguyên văn B0 và nhận cùng điểm 0,5. Tổng sơ bộ top_k 6 là 12,5/24 so với 13,5/24 của top_k 4. Lượt sàng lọc này chưa cho thấy lợi ích về điểm nội dung. Tiếp tục thử prompt kiểm tra dữ kiện với top_k 4 trên cùng 24 câu.

## Prompt kiểm tra dữ kiện

Trên cùng 24 câu, prompt bổ sung đạt 12/24 điểm sơ bộ, so với B0 đạt 13,5/24 và top_k 6 đạt 12,5/24. Mỗi lượt có 2 lỗi RAM. Chưa có tín hiệu chọn prompt để đo xác nhận trên toàn dev. Phần chấm nội dung được thực hiện trực tiếp và chưa duyệt chéo. Lượt thử dùng cùng tham số B0 và tái tạo gói bằng chứng từ pipeline, chưa khóa toàn bộ nội dung và ảnh đã gửi.

## Temperature 0

Lượt thử đạt 13,5/24 điểm, bằng B0. Cả hai có hai lỗi RAM ở các câu khác nhau. So theo từng câu có 2 thắng, 20 hòa và 2 thua. Trên 20 cặp cùng có phản hồi, temperature 0 hơn 0,5 điểm cộng dồn. Điểm sơ bộ không đủ căn cứ để chọn thay B0.

## Ưu tiên ảnh bảng và công thức

Lượt sàng lọc 24 câu đạt 14/24 điểm so với 13,5/24 của B0, với 2 câu thắng, 20 hòa và 2 thua. Cả hai có 2 lỗi RAM. Trên 20 cặp cùng có phản hồi, tổng điểm tăng 0,5. Đây là tín hiệu nhỏ để chọn chạy trên 120 câu dev, chưa đáp ứng tiêu chí đổi mặc định. Mẫu VRAM của đợt đầu thử ảnh ghi nhận tối đa 3.696 MiB, chưa có phép so VRAM cùng điều kiện với B0.

Lượt E2 trên toàn dev đã ghi lỗi watchdog tại code-0094. Theo điều kiện 120/120 phản hồi hợp lệ, lượt hiện tại không thể vượt ngưỡng hoàn tất. Tiếp tục đo để phân tích chất lượng và chi phí trên đủ bộ dev. Kết quả chạy lại nếu có phải giữ riêng, không thay lỗi trong lượt đã ghi.

Trên đủ 22 câu thiếu dữ kiện, E2 đạt 10/22 điểm sơ bộ, giảm 2,5 điểm so với B0 (12,5/22). Trên 18 cặp mà cả hai trả được lời, E2 vẫn giảm 1,5 điểm cộng dồn. Chấm theo rubric nội dung và tính ca lỗi bằng 0. Kết quả này cho thấy điểm giảm ngay cả khi chỉ xét các cặp cùng có phản hồi.

Tại checkpoint 104/120, E2 đạt 62 điểm so với 64,5 của B0 trên cùng 104 ID, gồm 7 thắng, 88 hòa, 9 thua. Chênh lệch trung bình là −0,024 điểm/câu, CI bootstrap theo cụm PDF từ −0,097 đến +0,044. E2 có 97 phản hồi và 7 lỗi sàn RAM. Còn 16 câu Table đang chờ RAM trống đủ 6 GiB trong 60 giây liên tục. Giữ B0 vì E2 đã không đạt ngưỡng hoàn tất và điểm nhóm thiếu dữ kiện giảm quá giới hạn. Chưa mở 380 câu ngoài dev.

## Kết quả 120 câu dev và quyết định

| Nhóm | Số câu | B0 | E2 |
|---|---:|---:|---:|
| Code | 27 | 19,5 | 19,5 |
| Math | 40 | 20,5 | 22 |
| Table | 31 | 18,5 | 16,5 |
| Thiếu dữ kiện | 22 | 12,5 | 10 |
| Tổng | 120 | 71 | 68 |

Hai lượt đều ghi đủ 120 ID, mỗi lượt có 112 phản hồi và 8 lỗi sàn RAM. E2 có 11 thắng, 96 hòa và 13 thua. Chênh lệch là −0,025 điểm/câu, CI 95% theo cụm PDF từ −0,085 đến +0,029. Trên 104 cặp cùng có phản hồi, E2 vẫn giảm 3 điểm. Các điểm này là chấm nội dung sơ bộ, còn thiếu duyệt chéo, đối chiếu hỗ trợ trích dẫn và đo VRAM ghép cặp.

Giữ B0 làm mặc định. E2 không đạt mức tăng 0,05 điểm/câu, giới hạn giảm 0,03 theo nhóm và yêu cầu 120 phản hồi hợp lệ. Dừng nhánh xác nhận E2 tại dev theo mục P3. Chưa chạy seed 46/47 hay đánh giá lại 380 câu ngoài dev. Kết quả R2 mới là dò caption offline. E1 và lượt chẩn đoán với trang chuẩn chưa chạy.

## Ưu tiên theo số hiệu bảng, thuật toán và phương trình (R2)

Đo truy xuất offline trên đủ 120 câu dev, cùng top_k 4. Số câu đủ trang chuẩn tăng từ 90/98 lên 93/98. Phục hồi hai câu Code và một câu Table, không mất trường hợp nào đã đủ trang. Biến thể thêm điểm cho đoạn có caption đầu dòng khớp loại và số hiệu trong câu hỏi. Lượt sinh 24 câu đã được xếp chạy với cùng cấu hình B0 và đang chờ đủ RAM. Chưa có điểm nội dung cho R2.

R2 đưa trang chuẩn lên đoạn đầu ở 83/98 câu có đáp án, từ 70/98 với B0. MRR theo đoạn đầu tiên chứa trang chuẩn tăng từ 0,798 lên 0,887. Thứ hạng cải thiện ở 13 câu, không giảm ở câu nào. Trong mẫu 24 câu, danh sách đoạn theo thứ tự thay đổi ở 4 câu.

Đã chuẩn bị chẩn đoán trang chuẩn cho 45 câu có đáp án mà B0 trả lời chưa đạt điểm tối đa, gồm 9 Code, 22 Math và 14 Table. Đã kiểm tra trích text và render đủ trang PDF cho cả 45 câu. Fixture chỉ chứa câu hỏi, PDF và số trang, chưa chạy sinh đáp án. Các ca B0 lỗi kỹ thuật nằm ngoài mẫu chẩn đoán này.

### Khả năng thử giữ cấu trúc bảng (E1)

Trên 31 câu Table dev, chỉ 4 câu có chunk dạng bảng Markdown ở trang chuẩn trong cache hiện tại. B0 lấy được chunk loại này ở 3 câu. Phép kiểm tra chỉ nhận dạng dòng có dấu phân cách cột, chưa xác nhận đầy đủ tiêu đề hoặc đơn vị. Việc giữ tiêu đề khi chia chunk chỉ tác động lên phần có bảng đã trích xuất. Cần đo khả năng dựng bảng từ bố cục PDF để xử lý các trang còn lại.
Kiểm tra thêm bằng bộ phát hiện bảng mặc định của PyMuPDF trên 22 trang chuẩn khác nhau. Chỉ 3 trang có vùng nghi là bảng từ 3 hàng và 2 cột, tương ứng 3/31 câu. Chưa đối chiếu chính xác ô và tiêu đề; phép thử này chưa đủ để chọn bộ trích xuất cho E1.

Khi căn cột bằng vị trí chữ và dùng đường kẻ ngang, bộ phát hiện PyMuPDF tìm thấy vùng ứng viên ở 16/22 trang, tương ứng 20/31 câu. Kiểm tra mẫu cho thấy vùng ứng viên có thể lấy nhầm hình minh họa, cắt chữ và trộn cột. Hai PDF mẫu có caption bảng với tọa độ rõ, có thể dùng để giới hạn vùng trước khi dựng hàng và cột. Chưa dùng các bảng tự phát hiện này làm bằng chứng cho model.

### Sàng lọc R2 trên 24 câu

R2 đạt 11,5/24 điểm nội dung sơ bộ so với 13,5/24 của B0. Cả hai có 22 phản hồi và hai lỗi RAM. So cùng ID, R2 có 21 hòa và 3 thua. Trên 20 cặp cùng có phản hồi, R2 vẫn giảm 0,5 điểm cộng dồn. Dù truy xuất trúng trang ở nhiều câu hơn, điểm sàng lọc chưa đủ để chọn R2 chạy xác nhận toàn dev. Chưa duyệt chéo phiếu nội dung.

Đã xếp lượt sinh chẩn đoán bằng trang chuẩn cho 45 câu dev sau khi R2 kết thúc. Lượt này đang chờ 6 GiB RAM trống và Ollama rảnh trong 60 giây liên tục.

Thử giới hạn vùng nhận diện ngay phía trên caption theo chiều rộng cột. Có caption trên 17/22 trang chuẩn, 6 trang cho ra vùng dạng bảng và chỉ 5/31 câu có vùng ứng viên khớp số hiệu bảng trong nhãn. Đây là phép chẩn đoán trên trang chuẩn, chưa kiểm chứng các ô. Chưa đủ độ phủ để đưa cách này vào lượt sàng lọc E1.

### Kiểm tra nguồn trích B0 trên mẫu 24 câu

Đã kiểm tra 24 ID mẫu theo trang PDF. Có 13 câu có trang trích hỗ trợ phát biểu, 3 hỗ trợ một phần, 5 không hỗ trợ, 1 phản hồi từ chối thiếu trích dẫn và 2 ca lỗi RAM. Mẫu có 21 phản hồi trích dẫn, trong đó 13 được hỗ trợ đầy đủ. Phép kiểm này đánh giá phát biểu mà model thực sự đưa ra. Độ đầy đủ của câu trả lời tiếp tục theo rubric riêng. Kết quả chưa được duyệt chéo và chưa đại diện cho toàn bộ dev.

### Phân loại sơ bộ lỗi B0 trên dev

Trong 62 ca chưa đạt điểm tối đa, có 8 lỗi kỹ thuật, 9 ca thuộc nhóm thiếu dữ kiện và 45 ca có đáp án đã sinh phản hồi. Trong 45 ca này, 5 ca thiếu ít nhất một trang chuẩn trong cả đoạn truy xuất lẫn ảnh, 3 ca mất trang ở bước đóng gói theo telemetry, còn 37 ca có đủ số trang chuẩn được ghi nhận trong prompt. Ở 37 ca cuối có 17 Math, 12 Table và 8 Code. Chỉ số trang gồm cả nguồn ảnh; trang xuất hiện trong telemetry chưa chứng minh đoạn có đủ công thức, ô bảng hay thông tin cần thiết. Lượt chẩn đoán trang chuẩn sẽ giúp phân biệt các nguyên nhân còn lại.

### Thời gian và trang được đóng gói của E2

Trên 104 ca cùng hoàn tất, p95 pipeline của B0 là 28,40 giây và E2 là 26,72 giây. Trên 82 ca có thời gian nạp model dưới 0,10 giây ở cả hai lượt, p95 lần lượt là 7,34 và 6,86 giây. Đây là ước lượng theo telemetry nạp model, chưa phải lượt đo cache ấm được kiểm soát. Trong 92 ca có đáp án hoàn tất ở mỗi lượt, số ca lấy đủ trang ở bước truy xuất nhưng thiếu trang trong prompt tăng từ 4 ở B0 lên 7 ở E2. Hai tập 92 ca có ID không hoàn toàn trùng nhau.

Ở nhóm tiếng Việt, E2 đạt 50/90 so với 55/90 của B0, giảm 0,056 điểm mỗi câu và vượt mức giảm cho phép 0,03. Ở nhóm tiếng Anh, E2 đạt 18/30 so với 16/30 của B0. Toàn bộ câu tiếng Anh thuộc nhóm Math, nên kết quả nhóm này chưa thể suy rộng sang Code hoặc Table.

### Kết quả chẩn đoán bằng trang chuẩn

Đã ghi đủ 45 câu có đáp án mà B0 trả lời chưa đạt tối đa. Có 43 phản hồi và 2 ca chạm sàn RAM, được tính 0 điểm trong phép so. Tổng điểm nội dung sơ bộ tăng từ 11,5 lên 26,5 trên 45 câu. Có 24 câu cải thiện, 18 hòa, 3 giảm và 14 đạt điểm tối đa.

| Nhóm | Số câu | B0 | Trang chuẩn | Câu đạt tối đa |
|---|---:|---:|---:|---:|
| Code | 9 | 2,5 | 4,5 | 2 |
| Math | 22 | 6,5 | 13 | 5 |
| Table | 14 | 2,5 | 9 | 7 |

Cải thiện ở 4/5 ca từng thiếu trang ở retrieval/ảnh và 3/3 ca mất trang khi đóng gói. Trong 37 ca B0 đã ghi nhận đủ số trang chuẩn, 17 ca vẫn cải thiện khi được cấp text và ảnh nguyên trang. Do phép thử đổi cả cách cấp text và ảnh, kết quả chưa cô lập được hiệu ứng của riêng truy xuất. Các lỗi còn lại có nhầm cột bảng, nhầm mẫu số, sai phép tính và thiếu ý theo rubric. Điểm chưa duyệt chéo. Chẩn đoán dùng nhãn trang và không tham gia chọn cấu hình app.

Đã thêm biến thể E1 cho bảng Markdown còn đủ dòng tiêu đề và cột nhất quán. Khi câu hỏi nhắc bảng, biến thể ghi lại tiêu đề cột bên cạnh giá trị từng hàng, giữ nguyên đơn vị trong tiêu đề và gắn caption nếu nằm sát bảng trong chunk. Kiểm tra offline trên đoạn B0 truy xuất cho thấy thay đổi đầu vào ở 8/120 câu, gồm 1/24 câu trong mẫu sàng lọc. Thử nghiệm sinh trên mẫu 24 câu đang chạy. Độ phủ thấp giới hạn kết luận từ mẫu này.

Rà soát nội dung E1 phát hiện đầu vào tưởng là bảng hợp lệ có các ô gộp nhiều hàng bằng thẻ xuống dòng. Phiên bản đầu có thể gắn nhầm tiêu đề cho giá trị ở những ô này. Đã dừng lượt sàng lọc trước khi có bản ghi và thêm điều kiện bỏ qua toàn bộ bảng có dấu hiệu ô gộp. Sau sửa, chỉ 1/120 câu đổi chunk và 0/24 câu mẫu đổi chunk. Ca duy nhất cũng không đổi text sau đóng gói theo ảnh và giới hạn ký tự của B0. Do biến thể không đổi prompt trên fixture hiện tại, chưa có phép so đầu cuối E1 có ý nghĩa. Cần nguồn bảng đã tách hàng và cột chính xác để đánh giá tiếp.

### Kiểm tra ảnh nguyên trang với cùng trang B0

Các ô gộp trong cache có số mảnh giữa các cột khác nhau, kèm tiêu đề tổng hợp và chữ bị cắt. Tách theo dấu xuống dòng chưa khôi phục được quan hệ hàng và cột đáng tin cậy. Từ kết quả chẩn đoán, thử riêng thay ảnh B0 bằng ảnh nguyên trang của cùng số trang, giữ nguyên truy xuất, text, điều kiện gửi ảnh và tham số sinh. Trong mẫu 24 câu, B0 có ảnh ở 15 phản hồi hoàn tất. Lượt sàng lọc ảnh nguyên trang đang chạy, chưa có kết quả chất lượng.

Tái dựng 29 ảnh từ 15 phản hồi mẫu B0 có ảnh. Cách render nguyên trang cho ảnh khác ở cả 29 trường hợp và giữ cùng tập số trang. Telemetry cũ lưu số trang đã sắp xếp, nên chỉ xác minh được tập trang. Manifest lịch sử của B0 và lượt mới khác hash runner, LLM, parser và retriever. So điểm với B0 lịch sử chỉ là tham chiếu sàng lọc. Cần đối chứng cùng mã hiện tại để quy chênh lệch riêng cho ảnh.

Ở checkpoint 10/24, ảnh nguyên trang tạo một lỗi input 4.104 token vượt context 4.096 và một lỗi sàn RAM. Lượt thử đã không đạt yêu cầu hoàn tất. Giữ các bản ghi lỗi, tiếp tục lấy dữ liệu chẩn đoán trên phần mẫu còn lại.

### Điều kiện mở vòng fine-tune

Lượt chẩn đoán có 29/43 phản hồi chưa đạt tối đa dù đã cấp trang chuẩn. Có thể mở vòng fine-tune riêng sau khi xác minh trên các gói bằng chứng này rằng ô, công thức hoặc bước cần thiết thực sự hiện diện và đọc được. Ưu tiên lỗi đọc đúng hàng/cột, phép tính từ dữ kiện và trả lời đủ ý. Tạo tập huấn luyện từ paper mới, chia theo paper trước khi viết câu hỏi, loại trùng bản arXiv và toàn văn với bộ 500 câu. Giữ bộ 500 câu cho đánh giá. So cùng gói bằng chứng và cùng runtime trước khi đo đầu cuối. Cần đo tài nguyên huấn luyện riêng trước khi quyết định dùng RTX 4050 để huấn luyện.

### Kết quả sàng lọc ảnh nguyên trang

Lượt chạy kết thúc với 24/24 bản ghi, 20 phản hồi, hai lỗi vượt context (4.104 và 4.111 token trên giới hạn 4.096) và hai lỗi RAM. Điểm sơ bộ 10/24 so với 13,5/24 của B0 lịch sử, gồm 2 thắng, 16 hòa và 6 thua. Trên 18 cặp cùng có phản hồi, biến thể giảm 0,5 điểm cộng dồn. Chưa chạy đối chứng cùng hash mã, nên chênh lệch với B0 lịch sử chỉ dùng để sàng lọc. Với hai lỗi context đã quan sát và điểm giảm, không chọn biến thể này để xác nhận toàn dev.

| Sàng lọc trên mẫu 24 câu | Điểm sơ bộ | Điều kiện chính |
|---|---:|---|
| B0 lịch sử | 13,5 | Mốc so sánh |
| R1 top_k 6 | 12,5 | Độ phủ trang offline tăng |
| R2 số hiệu caption | 11,5 | Độ phủ trang offline tăng |
| E1 giữ hàng và cột | Chưa đo | Prompt mẫu không đổi sau khi bỏ bảng lỗi |
| E2 ưu tiên ảnh | 14 | Đo toàn dev đạt 68/120, B0 đạt 71/120 |
| G1 prompt kiểm chứng | 12 | Điểm mẫu giảm |
| G2 tăng giới hạn sinh | Chưa kích hoạt | Không quan sát hết ngân sách sinh |
| G3 temperature 0 | 13,5 | Điểm mẫu hòa |
| Ảnh nguyên trang | 10 | Hai lỗi context và hai lỗi RAM |
