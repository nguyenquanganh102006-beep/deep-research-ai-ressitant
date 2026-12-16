> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Kế hoạch cải tiến luồng hỏi đáp PDF theo từng lỗi

**Mục tiêu:** Khi người dùng nhận câu trả lời sai, xác định được bước đầu tiên làm sai hoặc làm mất thông tin, sửa bước đó và chứng minh kết quả trên cùng đầu vào. Đơn vị bàn giao là một nhóm lỗi đã sửa, kèm ví dụ trước/sau mở được trong app. Dùng Qwen 3.5 4B với cấu hình hiện hành (B0) làm mốc khi sửa các bước xung quanh model.

## 1. Điểm xuất phát và việc làm đầu tiên

Trong 45 câu dev có đáp án mà B0 trả lời chưa đủ điểm, có 5 câu thiếu trang chuẩn ở truy xuất/ảnh, 3 câu đã tìm được trang nhưng mất khi đóng gói, và 37 câu có số trang chuẩn trong prompt. Cấp trực tiếp text và ảnh trang chuẩn giúp 24/45 câu cải thiện. Do đã thay cả text và ảnh, cần kiểm tra từng yếu tố riêng. Có thêm 9 ca thiếu dữ kiện trả lời chưa đạt và 8 ca lỗi kỹ thuật trong 62 ca cần phân tích. Đây là kết quả chấm sơ bộ. [Báo cáo vòng trước](../history/QWEN35_4B_OPTIMIZATION_REPORT.md)

**Lát sửa đầu tiên là một lỗi đọc ô bảng.** Dùng `table-0014` với PDF RoBERTa. B0 đã dẫn trang 7 nhưng dùng 88,7 của hàng 300K. Hai giá trị cần cho phép so là 87,3 và 89,4 ở điều kiện được hỏi, chênh 2,1 điểm. Đây là ca có thể nhìn trực tiếp vào bảng để phân biệt lỗi chọn hàng với lỗi tính toán.

1. Mở trang 7, đánh dấu caption, hai hàng, cột và vị trí của số thứ hai trong mỗi ô SQuAD. Lưu vùng ảnh cùng tọa độ gắn với hash PDF. Lấy thêm một câu đang đúng trên bảng khác để kiểm tra hồi quy.
2. Chạy lại bằng câu hỏi và PDF. Lưu đúng chuỗi text, ảnh và thứ tự ảnh gửi đến Ollama. Kiểm tra 89,4 và nhãn hàng 500K còn gắn với nhau ở từng bước.
3. Nếu parser làm vỡ hàng, thử trích lại vùng bảng từ PDF. Nếu chunk đúng nhưng prompt mất nhãn, sửa đóng gói. Nếu prompt đã rõ, giữ nguyên gói và thử tách bước chọn ô khỏi phép trừ. Mỗi lần chỉ đổi một yếu tố.
4. Bàn giao khi có bằng chứng chọn đúng hai ô, tính ra 2,1 và mở đúng trang từ app. Thử lại trên một bảng khác có nhiều hàng gần giống và một câu đang đúng. Nếu chỉ sửa được ví dụ RoBERTa, giữ thay đổi ở trạng thái thử nghiệm.

## 2. Quy trình dùng lại cho mỗi lỗi

| Bước | Thao tác | Bằng chứng cần lưu |
|---|---|---|
| Tái hiện | Chọn một ca sai, một ca đúng dễ bị ảnh hưởng và một ca cùng kiểu trên PDF khác. Chạy đường vào gây lỗi với cùng model, cấu hình, index và cache. | Câu hỏi, đường vào, hash PDF, phiên bản parser/index, đầu ra cũ và hành vi mong đợi. |
| Tìm điểm sai đầu tiên | Đối chiếu lần lượt PDF gốc → kết quả parse → chunk → danh sách truy xuất → text/ảnh trong request → câu trả lời → nguồn mở trong UI. | Trang PDF tính từ 1, vùng hoặc đoạn đúng, đầu ra đầu tiên sai, lỗi thứ cấp nếu có. Chưa đủ bằng chứng thì ghi “chưa xác định”. |
| Thử nguyên nhân | Thay đúng một đầu vào trung gian bằng bản đã kiểm tra, ví dụ bản chép công thức đúng. Chạy lại các bước sau với cùng tham số. | Cặp đầu vào/đầu ra và phần khác biệt. Nếu lỗi còn, mở tiếp phiếu cho bước sau. |
| Sửa và kiểm | Thay một quy tắc hoặc một thành phần. So kết quả trên cùng ca trước/sau, cả ca không kích hoạt nhánh mới. | Số ca được sửa/tổng ca đã thử, ca thoái lui, lỗi còn lại, thời gian và bộ nhớ tăng thêm nếu có. |
| Đưa vào app | Chạy lại đường dùng thật. Thay đổi parser/chunker cần cache mới có phiên bản và cách quay về bản trước. | Ví dụ mở được đến vùng/trang nguồn, kết quả trên PDF khác, cấu hình bật/tắt và quyết định giữ, sửa tiếp hoặc bỏ. |

Lấy các ID ban đầu từ `data/benchmark/qwen35_4b_optimization/b0_failure_triage_v1.jsonl`. Dữ liệu tham chiếu, trang đánh dấu và đáp án chỉ dùng khi điều tra hoặc kiểm kết quả. Luồng người dùng phải tự tìm nguồn từ câu hỏi và tài liệu. Lưu ảnh, request và phiếu chi tiết local. Ghi kết luận và vị trí kết quả trong nhật ký agent (`../docs/AGENT_LOG.md`).

## 3. Các nhánh sửa theo nguyên nhân

### A. Trích xuất PDF, công thức và mã giả

- **Phân biệt lỗi trích chữ với lỗi suy luận.** Với `math-0137`, kiểm tra biểu thức trên trang 9 từ ảnh gốc đến Markdown và prompt. Nếu prompt đã thể hiện đúng tích ma trận nhưng Qwen viết sai ký hiệu, chuyển sang nhánh D. Nếu parser làm mất chuyển vị, xử lý ở đây.
- **Thử bộ đọc công thức chuyên biệt khi có bằng chứng mất ký hiệu.** Chọn một số vùng có phân số, căn, chỉ số, mũ, ma trận và một vùng văn bản thường. Chép chuẩn từng vùng từ PDF. So text native, bộ đọc hiện hành và một ứng viên ảnh→LaTeX như pix2tex trên cùng vùng cắt. Kiểm tra riêng cả lỗi cắt thiếu ký hiệu. Chỉ bỏ khác biệt trình bày khi so LaTeX, giữ dấu, phạm vi căn, ngoặc và chỉ số.
- **Quyết định áp dụng.** Ghi số công thức khớp hoàn toàn, số lỗi làm đổi nghĩa, số vùng đọc thất bại và thời gian/RAM/VRAM trên RTX 4050. Chỉ gọi bộ đọc phụ ở vùng công thức mà đường hiện hành có dấu hiệu hỏng và thử được quy tắc này trên PDF khác. Cache theo hash PDF, trang, tọa độ, phiên bản bộ đọc. Khi kết quả mơ hồ, giữ ảnh vùng gốc cho người dùng kiểm tra.
- **Mã giả và PDF nhiều cột.** Kiểm tra thứ tự dòng, thụt lề, phạm vi vòng lặp và chú thích xen vào mã. Với `code-0040`, đối chiếu vòng lặp ngoài theo `r`, vòng qua các node và độ dài walk `l`. Kiểm bằng cách đọc lại đúng các bước trên trang.
- **Điểm sửa:** `src/parser.py`, `src/representations.py`, `src/chunker.py`, `src/ingest.py`. Nếu lỗi xuất hiện với PDF scan, thêm ca scan vào phiếu và kiểm đường dự phòng OCR riêng.

### B. Bảng và bố cục

- Nếu text giữ đủ hàng/cột, mang theo caption, nhóm hàng, tiêu đề nhiều tầng, đơn vị và chú thích khi chia chunk. Nếu PDF có ô gộp, dùng tọa độ chữ/đường kẻ để thử dựng ô hoặc gửi vùng ảnh có cả tiêu đề. Kiểm tra thủ công ánh xạ trước khi dùng. Dấu xuống dòng trong một ô chưa đủ để ghép các giá trị giữa hai cột.
- Với bảng kéo qua trang, kiểm tra tiêu đề lặp và liên kết sang trang kế. Với bảng cạnh hình, kiểm vùng phát hiện có lấy nhầm chú giải hình. Chạy trên bảng có kẻ, bảng ít đường kẻ và bảng nhiều mức tiêu đề.
- **Đo ngay sau bước sửa:** đối chiếu bộ (bảng, hàng, cột, đơn vị, giá trị, trang) với ô gốc. Báo cả số bảng đọc được và số ô sai trong bảng đã đọc. Sau đó kiểm đúng bộ giá trị này có nằm trong request đã đóng gói. Nếu chỉ một trong hai ô cần so còn hiện, sửa ở bước đóng gói.

### C. Tìm paper, tìm đoạn và đưa đoạn vào prompt

- **Sai paper:** trong Catalog B thử truy vấn theo tiêu đề, arXiv ID có phiên bản và DOI. Kiểm kết quả người dùng chọn có nối đúng PDF ở Corpus C. Với hỏi trên một paper, kiểm bộ lọc `paper_id` trước khi xếp hạng. Với hỏi toàn Corpus, kiểm từng đoạn giữ đúng paper và trang gốc. Điểm sửa ở `src/library.py`, `src/corpus/index.py` và `app.py`.
- **Đúng paper, sai đoạn:** mở ca `table-0032` và các ca thiếu trang trong phiếu lỗi. Xem từng kết quả đầu của BM25, embedding và kết quả gộp. Xác định mất ở bước tạo ứng viên hay bước xếp hạng. Thử riêng khớp caption đúng số hiệu, khớp tên hàng/cột hoặc thêm đoạn lân cận, tùy lỗi đã thấy. Kiểm cả ca nhắc bảng trong thân bài và ca dễ nhầm Table 1 với Table 10. Điểm sửa ở `src/retriever.py` cho upload và đường tìm Corpus tương ứng.
- **Đúng đoạn nhưng mất khi đóng gói:** lưu thứ hạng, chunk, ảnh và text sau khi cắt. Kiểm cả hai đoạn khi câu hỏi yêu cầu so sánh. Nếu lọc theo trang ảnh làm rơi bằng chứng chữ, thử giữ đoạn cần so trong ngân sách hoặc thu nhỏ vùng ảnh. Điểm sửa ở `src/llm.py` và `src/parser.py`.
- **Đo riêng:** đúng paper, vị trí đầu tiên có đúng đoạn/vùng, số ca giữ đủ bằng chứng sau đóng gói và số ca trước đúng nay mất. Ví dụ R2 đã cải thiện thứ hạng trang. Muốn giữ thay đổi này cần chỉ ra đoạn mới có chứa đúng dữ kiện và dữ kiện còn đến được Qwen.

### D. Suy luận, phép tính, từ chối và trích dẫn

- Khi gói đầu vào đã được xác minh, khóa chính gói đó. Với câu tính toán, kiểm tuần tự hai giá trị nguồn, phép toán, kết quả và đơn vị. Ví dụ `math-0123` cần phân biệt lập đúng tổng có trọng số với cộng sai kết quả. Nếu lỗi lặp lại ở phép tính, thử tính xác định trên các toán hạng đã trích được, rồi kiểm cả toán hạng lẫn kết quả.
- Với công thức hoặc mã giả, so bản đọc trực tiếp từ nguồn trước khi yêu cầu giải thích. Với câu nhiều ý, kiểm từng ý rõ trong câu hỏi. Mỗi thử nghiệm prompt dùng cùng text, cùng byte ảnh, cùng seed và phiên bản mã.
- Với câu thiếu dữ kiện, thử một cặp gần nhau, một câu nguồn đủ và một câu thiếu đúng trường cần hỏi. Ghi riêng câu tự thêm thông tin và câu từ chối nhầm dù đã có nguồn. Với `negative-code-0016`, kiểm model có tự đặt điều kiện dừng hay số lần thử không.
- Với trích dẫn, tách câu trả lời thành các phát biểu kiểm được. Mở link từ UI và đối chiếu từng phát biểu với đúng paper, trang và vùng. Nếu số trang đúng nhưng nội dung mâu thuẫn, xem lại bước sinh hoặc gắn nguồn. Nếu phát biểu đúng mà UI mở nhầm PDF, sửa ánh xạ trong `src/library.py` hoặc `app.py`. Báo số phát biểu được hỗ trợ đầy đủ, một phần, sai nguồn và thiếu nguồn.

### E. Lỗi tài nguyên và vận hành

- Phân loại lỗi parse, thiếu model, timeout, chạm sàn RAM và vượt context từ log thực tế. Tái hiện bằng đúng kích thước ảnh và prompt cũ. Hai request ảnh nguyên trang từng cần 4.104 và 4.111 token trong context 4.096.
- Với lỗi context, so lần lượt crop đúng vùng, kích thước render và text lặp. Kiểm sau mỗi thay đổi rằng ký hiệu nhỏ, nhãn bảng và cả hai ô cần so vẫn đọc được. Với lỗi RAM, đo theo giai đoạn nạp encoder, render, nạp model và sinh để tìm phần chiếm đỉnh. Giữ ngưỡng vận hành hiện hành khi thử.
- Đạt khi ca lỗi ban đầu chạy được với bằng chứng đầy đủ, retry tiếp tục đúng checkpoint và giao diện báo đúng nguyên nhân nếu tài nguyên vẫn thiếu. Ghi thời gian lạnh/ấm và đỉnh RAM/VRAM cho đúng thiết bị, phân biệt phép đo thực với số liệu chưa thu được.

## 4. Thứ tự thực hiện và quyết định sau mỗi vòng

1. **Vòng đầu:** hoàn thành phiếu `table-0014` từ PDF tới UI. Sản phẩm là cặp trước/sau cùng ảnh đánh dấu, bước sai đã xác minh và bản sửa nhỏ nhất giải quyết được lỗi.
2. **Vòng kế:** lấy một ca thiếu đoạn và một ca mất đoạn khi đóng gói từ phiếu dev. Sửa tầng gây lỗi của từng ca. Song song chuẩn bị một công thức và một đoạn mã giả có bản chép đối chiếu. Chỉ thử OCR chuyên dụng khi kiểm tra cho thấy lỗi xuất hiện trước bước sinh.
3. **Các vòng sau:** ưu tiên lỗi lặp trên nhiều PDF, lỗi làm sai nghĩa và lỗi chặn người dùng. Ca sai đơn lẻ chưa rõ nguyên nhân tiếp tục nằm trong danh sách điều tra. Mỗi bản sửa có ví dụ thành công, ví dụ còn sai và chi phí thực tế.
4. **Khi tích hợp:** chạy các ca hồi quy đã tích lũy qua upload PDF, hỏi paper từ Catalog/Corpus và mở trích dẫn. Kiểm cả cache cũ và index mới nếu đã đổi parser. Có thể giữ một cải tiến cục bộ khi tầng đó tốt lên và các ca bảo vệ qua kiểm tra. Chỉ dùng lượt đánh giá rộng khi cần quyết định phát hành.

## 5. Phiếu thực thi ngày 14/12/2026

### Đọc đúng hàng và đúng thành phần của ô

Qwen 3.5 4B seed 45 tái hiện lỗi RoBERTa. Text sau đóng gói chứa cả dòng 100K/16GB với 93,6/87,3 và dòng 500K/160GB với 94,6/89,4. Ảnh cũng chứa trang 7. Bước sai quan sát được đầu tiên là model chọn 88,7 từ hàng 300K. Khi chỉ thay phần text bằng bố cục từ vùng bảng, model chọn được hai hàng đúng nhưng lấy số thứ nhất của hai ô. Bản sửa tiếp theo ghi rõ thứ tự của hai giá trị trong ô khi câu hỏi nhắc giá trị thứ nhất hoặc thứ hai.

| Ca | Trước | Sau |
|---|---|---|
| RoBERTa `table-0014` | Dùng 87,3 và 88,7, trả 1,4 | Dùng 87,3 và 89,4, trả 2,1 điểm, dẫn trang 7 |
| Chinchilla `table-0074` | Trả tăng 17,5% | Trả tăng 0,5 điểm phần trăm, dẫn trang 14 |
| Chinchilla `table-0071` | Đúng 1,5 triệu và 3 triệu token | Giữ đúng hai giá trị và nêu tỷ lệ một nửa |
| ALBERT `table-0098` | Đúng, tăng 34,5 điểm phần trăm | Giữ đúng chênh lệch và hai giá trị nguồn |
| ALBERT `table-0097` | Nhầm hàng và số tham số | Sửa được Avg 81,6 → 81,7, vẫn lấy nhầm 38M thay vì 64M |

Streamlit AppTest với Ollama thật và PDF đã lập chỉ mục xác nhận câu RoBERTa trả 2,1 và hiển thị ảnh crop trong mục **Bảng nguồn · Trang 7**. Luồng Corpus một paper đã được nối với cùng hàm nhưng còn cần kiểm thử trực tiếp. Bật thử bằng biến môi trường `DEEPRESEARCH_TABLE_LAYOUT_EVIDENCE=1`. Tạm để tùy chọn này tắt khi khởi động bình thường vì còn lỗi bảng nhiều nhóm như ALBERT. Bản sửa đọc PDF và index hiện có. Ảnh khoanh bảng, tọa độ theo hash PDF, request gốc và các lượt đối chứng nằm local ở `data/benchmark/pipeline_repairs/`.

### Định danh công thức và định lý bằng tiếng Việt

Ở `math-0131`, truy xuất đã có trang 8 nhưng bộ chọn ảnh chỉ nhận tên tiếng Anh nên gửi trang 14 và 12. Bổ sung tên tiếng Việt cho cơ chế tìm nhãn tương ứng trên PDF. Với cùng danh sách đoạn, cùng seed và model, bản mới gửi vùng định lý trang 8 và trả đúng biểu thức **2n + d**, thay vì trả giới hạn tiệm cận của hệ quả trang 14. Câu trả lời còn dùng chữ “cần”, trong khi định lý khẳng định tồn tại mạng với từng ấy trọng số. Giữ ca này để kiểm riêng cách diễn đạt điều kiện đủ.

### Các ca tiếp tục xử lý

- `table-0063` cần giá trị FID 1,50 ở trang 9. Cả truy xuất mặc định lẫn thử tăng điểm số hiệu đều không đưa trang 9 vào kết quả. Cần kiểm luồng tạo ứng viên theo caption trước khi đánh giá đóng gói.
- `math-0137` có biểu thức trong text nhưng bị tách kiểu Markdown ở dấu chuyển vị và không có ảnh trong lượt gốc. Cần cố định vùng PDF và so bản chép công thức với text, ảnh và bộ đọc chuyên dụng.
- `math-0091` mất trang chứa softmax vì chỉ giữ text theo trang ảnh. `code-0040` mất phần vòng lặp ngoài khi cắt bằng chứng. Hai ca này cần kiểm trực tiếp request sau khi sửa cách chọn và cắt đoạn.

### Khôi phục nguồn khi kết quả truy xuất thiếu bảng

Ở `table-0063`, chunk chứa số 1,50 và chunk chứa caption Table 7 nằm riêng trên cùng trang 9. Tăng điểm chunk chứa caption vẫn không đưa trang 9 vào top kết quả. Đường xử lý bảng thử nghiệm giờ dò caption đúng số trong PDF đang hỏi khi các trang truy xuất thiếu caption. Nếu chỉ có một caption khớp và vùng trên caption đủ dòng số để đọc, dùng text theo bố cục của vùng đó và trả vị trí để app mở ảnh. Trường hợp có nhiều caption cùng số tiếp tục dùng bằng chứng thường.

Đối chiếu cùng danh sách chunk, seed 45 và model trên máy local. `table-0063` đổi từ FID 2,4, dẫn trang 8 sang FID **1,50, dẫn trang 9**. Ba câu bảo vệ `table-0033`, `table-0060` và `table-0035` giữ đúng giá trị và trang đã trả trước đó. Ca mở paper **Optimally-Weighted Herding is Bayesian Quadrature** từ Catalog B qua Corpus C trả đúng độ phức tạp SBQ là O(N³), mở ảnh nguồn trang 9. AppTest ca Corpus này kiểm nhánh thông thường vì bảng không đạt điều kiện trích vùng. Chức năng dò caption bổ sung đi cùng tùy chọn thử nghiệm đã có.

### Cô lập mất công thức và sai phép tính

Với `math-0091`, trang 3 chứa định nghĩa softmax, còn hai ảnh gốc từ trang 4 và 7. Text có trang 3 bị loại. Giữ nguyên hai ảnh và khôi phục đoạn định nghĩa giúp model tính đúng phân số 1/6, 3/6 và 2/6 trong một lần thử, nhưng vẫn dẫn công thức trang 4 và mở đầu bằng “Sai”. Khi đưa ảnh vùng công thức trang 3, model dẫn đúng trang nhưng trả các hệ số không có tổng bằng 1. Thêm nhắc tính từng số mũ và mẫu số vẫn không giải quyết được lỗi. Cần giữ đồng thời bằng chứng đúng vùng và kiểm riêng phép tính. Chưa đưa thay đổi thử của ca này vào app.

Với `math-0137`, ảnh vùng cung cấp đúng biểu thức XXᵀα = y. Qwen đọc đúng biểu thức nhưng bỏ phần giải thích ma trận Gram được yêu cầu. Kiểm trực tiếp glyph PDF cho thấy ký tự T có cờ superscript và nằm cao hơn đường cơ sở của XX, trong khi Markdown làm mất quan hệ này. Có thể kiểm hướng khôi phục từ tọa độ glyph trên PDF có lớp chữ trước khi thử bộ đọc ảnh chuyên dụng cho trường hợp scan hoặc glyph lỗi.

Đầu ra, cấu hình request và vùng ảnh thử có trong `data/benchmark/pipeline_repairs/caption_recovery/`, `softmax_packaging/` và `formula_crops/`.

AppTest luồng PDF upload đã xác nhận ca Latent Diffusion trả FID 1,50 và mở ảnh vùng bảng ở "Bảng nguồn · Trang 9" với Ollama thật.

### Giữ trọn thủ tục mã giả qua các chunk

Ở `code-0040`, nguồn gốc nằm ở trang 5. Chữ của vòng ngoài và vòng duyệt node bị tách giữa các chunk. Qwen lấy nhầm giới hạn `l` từ thủ tục `node2vecWalk`. Chỉ thu ảnh vào vùng `LearnFeatures` giúp đọc đúng giới hạn `r` nhưng model vẫn ghép vòng `l` từ phần text cũ. Chỉ cấp text đã nối giúp đọc đúng `r` nhưng bỏ vòng qua mọi node. Khi ghép text theo tọa độ từ chữ ký thủ tục đến dòng return và dùng ảnh cùng vùng, Qwen trả đúng vòng ngoài chạy từ 1 đến r và vòng trong duyệt mọi node.

AppTest với Ollama thật đã xác nhận đáp án trên và ảnh **Mã giả nguồn · Trang 5**. Hai câu bảo vệ `code-0041` và `code-0042` giữ đúng cách lấy `curr`, `GetNeighbors` và `AliasSample`. Ca `code-0038` vẫn thiếu tên hai tham số p và q. Một PDF tổng hợp độc lập kiểm được vùng qua nhiều block, bỏ cột bên cạnh và dừng trước thủ tục sau. Thử nghiệm bật qua `DEEPRESEARCH_PROCEDURE_EVIDENCE=1` vì các đối chứng Qwen hiện cùng paper. Đã nối cho upload và Corpus theo một paper. Đầu ra và ảnh vùng nằm trong `data/benchmark/pipeline_repairs/procedure_regions/`.

### Phục hồi request vượt context vì ảnh

Tái hiện đúng hai lỗi Ollama 4.104 và 4.111 token trên context 4.096. Hạ mỗi chiều ảnh còn 78% trên đúng các trang, giữ nguyên text và tham số sinh rồi thử lại một lần. Chỉ kích hoạt với phản hồi HTTP 400 báo vượt context và request có ảnh. Nếu tiếp tục vượt giới hạn hoặc request chỉ có text, app báo cụ thể lỗi context.

| Ca | Trước | Sau khi thử lại |
|---|---|---|
| `code-0063` | 4.104 token, lỗi | 3.234 token, trả điều kiện KL tối đa và dẫn trang 3 |
| `negative-0029` | 4.111 token, lỗi | 3.241 token, trả lời rằng đoạn nguồn chưa nêu giấy phép và dẫn trang 6 |

Cả hai đã chạy lại qua hàm Ollama thật với ảnh nguyên kích thước đầu vào. Telemetry lưu cờ thử lại và cùng tập trang ảnh. Chi tiết nằm trong `data/benchmark/pipeline_repairs/context_images/`. Cần đo thêm độ đọc được của ký hiệu nhỏ nếu lỗi context xuất hiện ở các ảnh crop có mật độ cao. Nhánh này xử lý giới hạn token. Những ca chạm RAM và phép tính softmax vẫn đang được điều tra riêng.

Ở lượt cố định code-0040, số token đầu vào giảm từ 2.900 xuống 811 khi gửi text và ảnh cùng vùng thủ tục. Thời gian 13,59 giây của lượt gốc gồm nạp model, nên không dùng trực tiếp để suy ra mức tăng tốc.

### Tính softmax từ logit có sẵn

Sửa phần phép tính của `math-0091` ở luồng hỏi một PDF. Nhánh thử nghiệm chỉ nhận yêu cầu tính các hệ số softmax với danh sách logit tường minh và một trang truy xuất có định nghĩa kèm biểu thức số mũ. Python lấy logit từ đề bài, tính tổng và chuẩn hóa. Với số lớn, phép tính dịch các logit theo giá trị lớn nhất trước khi lấy mũ. Ca có temperature, masking hoặc chỉ hỏi lớp dự đoán đi theo luồng Qwen hiện hành.

AppTest trên PDF Graph Attention Networks xác nhận app trả **1/6, 1/2, 1/3**, dẫn trang 3 và hiển thị **Công thức nguồn · Trang 3**. Đã kiểm thêm logit thực lớn, thiếu nguồn, nguồn mâu thuẫn và yêu cầu có temperature. Cách nhận dạng định nghĩa hiện có bằng chứng chạy thật trên một paper. Để thử, bật `DEEPRESEARCH_EXACT_CALCULATION=1`. Lưu bằng chứng UI trong `data/benchmark/pipeline_repairs/softmax_packaging/ui-exact-softmax.json`.

### Giữ chỉ số trên và kiểm bộ OCR công thức riêng

Với `math-0137`, Markdown B0 biến cấu trúc chuyển vị thành các mảnh rời, Qwen trả ký hiệu sai. PDF gốc còn cờ chữ trên dòng, kiểu chữ nhỏ và độ lệch đường cơ sở của T. Nhánh thử nghiệm dùng đẳng thức trích trong câu hỏi để tìm phần suy ra trong các trang đã truy xuất, rồi giữ chữ trên dòng từ glyph của phương trình một dòng. Khi có nhiều đẳng thức, vùng không rõ hoặc phương trình dạng phân số bị tách dòng, tiếp tục dùng bằng chứng thường.

Chỉ đổi gói nguồn, lượt text có glyph trả đúng XXᵀα = y, lượt kết hợp thêm ảnh giải thích được phép thế từ w = Xᵀα và Xw = y. AppTest với Ollama thật hiển thị đáp án và ảnh vùng trang 9. Câu trả lời còn thiếu tên ma trận Gram theo rubric. Đã kiểm nhánh từ chối đoán khi vế phải còn “+ c” bằng PDF tổng hợp. Bật thử qua `DEEPRESEARCH_FORMULA_EVIDENCE=1`.

So Qwen 3.5 4B và RapidLaTeXOCR 0.0.9 trên cùng ba ảnh crop mức 3× từ ba paper, đối chiếu thủ công theo ý nghĩa ký hiệu. RapidLaTeXOCR là bản chạy ONNX của LaTeX-OCR. Bộ thử cài ở thư mục local tách khỏi môi trường app. [RapidLaTeXOCR](https://github.com/RapidAI/RapidLaTeXOCR)

| Vùng | Qwen | RapidLaTeXOCR 3× |
|---|---|---|
| Chuyển vị XXᵀα = y | Đúng | Đúng |
| Phân số softmax lân cận | Đúng | Đổi α thành Q và xáo trộn cụm chỉ số của tổng |
| Batch Normalization với căn | Giữ đúng phép gán, tử số và ε trong căn | Giữ phạm vi căn chứa ε, đọc sai phép gán và μ ở tử số |

Thử lại ở 2× và 4× cho thấy OCR đổi đầu ra theo kích thước. Riêng softmax đúng ở 2×, còn Batch Normalization vẫn sai ở cả hai mức. Giữ OCR ở mức thử nghiệm. CPU OCR mất khoảng 0,47–2,28 giây mỗi ảnh 3× sau khi nạp và có RSS tiến trình đỉnh khoảng 0,27 GiB. Qwen mất khoảng 0,99–2,27 giây trong phiên đã nạp model, không có đo VRAM ghép cặp ở lượt này. Kết quả trên ba vùng dùng để quyết định cách xử lý các lỗi này. Ảnh, tọa độ, bản đối chiếu và đầu ra các lượt lưu local trong `data/benchmark/pipeline_repairs/formula_readers/`.

### Mở đúng nguồn trích và kiểm tra trường hợp thiếu dữ kiện

Luồng upload trước đây hiển thị đoạn chữ và có bộ chọn trang PDF riêng. Nay câu trả lời mở được ảnh trang trích dẫn ngay bên dưới. Khi hỏi toàn Corpus C, chỉ mở những nguồn được dẫn và xuất hiện trong gói bằng chứng. Đoạn trắng bị loại trước khi tính tập trang có thể trích dẫn. Khi model dẫn ngoài gói bằng chứng, giao diện cảnh báo và bỏ liên kết tới số đó.

Đã kiểm một lượt Streamlit với Qwen thật. Câu về batch size Chinchilla trả đúng 1,5 triệu và 3 triệu token, mở được PDF trang 9. Một lượt kiểm giao diện có kiểm soát đưa đồng thời trích dẫn hợp lệ và số 999. Upload mở trang 7 và giữ ảnh sau rerun. Corpus có hai paper trong kết quả và chỉ mở paper đúng với `[Nguồn 2]` tại trang 24. Những phép kiểm này xác nhận ánh xạ và dữ liệu đã gửi. Mức độ nguồn hỗ trợ từng phát biểu vẫn cần kiểm riêng.

| Phép thử nội dung trên 6 ca | Kết quả |
|---|---|
| Thêm yêu cầu đối chiếu chi tiết vào prompt, cùng gói chữ/ảnh và seed | Chưa sửa hai lỗi thiếu dữ kiện. Ca `negative-0038` còn bịa tên ví dụ. Ca `negative-code-0016` tiếp tục thêm điều kiện dừng line search. |
| Qwen 4B đọc bản nháp và kiểm lại theo các đoạn chữ đã gửi | 2 phản hồi cắt trước khi hoàn thành JSON. Ở các phản hồi đọc được, bộ kiểm bác nhầm một câu từ chối đúng, còn 3 phán quyết hỗ trợ không đưa được đoạn trích nguyên văn kiểm được bằng đối chiếu chuỗi. |

Giữ hai phép thử nội dung ngoài app. Đặc biệt, bản nháp về prompt MMLU dẫn đúng trang báo cáo điểm tổng mà trang đó không liệt kê năm ví dụ và thứ tự. Kiểm số trang hợp lệ vẫn cần thiết nhưng không thể xử lý lỗi này. Lưu request, kết quả và biên bản kiểm giao diện trong `data/benchmark/pipeline_repairs/evidence_sufficiency/`.

### Đo tải lạnh, tải ấm và báo lỗi RAM

Đo trên RTX 4050 với Qwen 3.5 4B, seed 45 và sàn RAM 1 GiB. Khởi động lượt lạnh khi còn 7,85 GiB RAM. Lúc nạp E5 và truy xuất lần đầu, tiến trình tăng từ 0,07 lên 1,19 GiB RSS. RAM trống thấp nhất ở giai đoạn này là 6,97 GiB. Giai đoạn dựng ảnh đầu tiên mất 0,407 giây và còn ít nhất 6,99 GiB RAM.

| Giai đoạn | Lạnh | Ấm |
|---|---:|---:|
| Truy xuất | 12,250 giây | 0,079 và 0,094 giây |
| Nạp Qwen, tính trong tổng thời gian Ollama | 8,931 giây | Khoảng 0,008 giây |
| Tổng thời gian Ollama | 12,532 giây | 4,688 và 5,062 giây |

RAM trống thấp nhất khi gọi Ollama là 3,64 GiB. Đỉnh VRAM lấy mẫu là 3.687 MiB. Hai ca từng chạm sàn, code-0094 và table-0073, cùng ca đối chứng table-0071 đều hoàn thành. Điều kiện tải máy của lượt trước chưa được tái tạo nên phép đo chỉ khoanh vùng chi phí hiện tại. Code-0094 trả được ước lượng A-hat. Table-0073 qua được lỗi tài nguyên nhưng từ chối dù đã lấy được bảng ở trang 13. Giữ cùng kết quả truy xuất và bật gói bằng chứng bảng giúp ca đó trả đúng 23,2 điểm phần trăm, dẫn trang 13.

Upload PDF ghi thêm bước xảy ra lỗi, thời gian dựng ảnh và RAM còn trống trước lượt hỏi và lúc lỗi. Lỗi Ollama phân loại riêng thiếu RAM/VRAM, timeout, kết nối, thiếu model và vượt context. AppTest với PDF thật và phản hồi thiếu bộ nhớ mô phỏng xác nhận app hiện đúng thông báo, giữ nguyên lý do khi dựng lại giao diện và log ghi stage answer cùng số RAM còn trống. Chi tiết phép đo và biên bản UI nằm trong data/benchmark/pipeline_repairs/resource_timing/.

Đã sửa fixture RAM của bộ kiểm thử runner để bài kiểm tra đơn vị dùng trạng thái RAM có kiểm soát. Bài kiểm tra khóa manifest dùng bản sao tạm để thử thay đổi hash. Chạy đủ 99 kiểm thử. Lỗi xác định đủ chứng cứ về mặt nội dung, bảng nhiều nhóm cột và kiểm thử tích hợp còn theo các mục trên.

### Giữ nhãn nhóm của bảng và kiểm đường hỏi qua Corpus

Table 4 của ALBERT có hai nhóm hàng dùng chung tiêu đề. PDF giữ nhãn nhóm ở một block bên trái và các hàng số ở block bên phải. Khi làm phẳng theo từng dòng, nhãn nhóm trôi vào các hàng kế cận. Nhánh bảng hiện chỉ dựng lại nhãn khi tìm được các block số cùng cấu trúc và tập hàng lặp, đồng thời mỗi block có nhãn độc lập nằm bên trái trong đúng phạm vi chiều dọc. Dạng mơ hồ tiếp tục giữ cách đọc bố cục trước đó.

Với table-0097, chỉ thay cách trình bày text, giữ cùng PDF, ảnh, danh sách truy xuất và seed 45. Lượt đối chứng mới chọn đúng 64M và 89M nhưng lấy Avg 80,1 từ hàng all-shared. Lượt có nhãn đi kèm từng hàng trả đúng **89M → 64M và Avg 81,6 → 81,7**, dẫn trang 7. AppTest trên luồng upload với Ollama thật mở cả ảnh Bảng nguồn và ảnh trích dẫn trang 7. Xác nhận gói bằng chứng của ba ca đối chứng RoBERTa table-0014, Chinchilla table-0074 và ALBERT table-0098 giống trước. Lượt này chỉ có một bảng PDF thật kích hoạt được quy tắc nhóm, nên giữ nút bật thử hiện tại. Biên bản nằm trong data/benchmark/pipeline_repairs/table_group_rows/.

Kiểm Catalog B bằng tên đầy đủ, arXiv ID có phiên bản và URL DOI. Hai paper đối chiếu đều trỏ đúng PDF trong Corpus C. Với Attentive CutMix, BM25, embedding và kết quả gộp đều xếp đoạn chứa Table 2 ở vị trí đầu trong phạm vi paper. AppTest thật trên Corpus một paper lấy đúng **68,32%, 70,03% và chênh 1,71 điểm phần trăm** ở cả hai lượt. Khi bật gói bảng, số token đầu vào giảm từ 3.385 còn 1.065; UI mở ảnh vùng Table 2 cùng ảnh trang 5. Gói bảng có hai ô cần so và không lẫn ô cùng hàng ở Table 1. Biên bản nằm trong data/benchmark/pipeline_repairs/corpus_integration/. Các lượt này dùng index có sẵn. Thay đổi đọc nhóm bảng ở bước trả lời nên không cần xây lại index để áp dụng. Bộ kiểm thử chạy đủ 100 bài.

### Phần còn cần điều tra

- Kiểm xem vì sao nguồn có đoạn đúng nhưng Qwen vẫn thêm chi tiết chưa được chứng minh. Hai thử nghiệm prompt/audit đã ghi ở trên chưa đủ để đưa vào luồng hỏi đáp.
- Kiểm thêm PDF có nhiều nhóm hàng độc lập, bảng qua trang và trường hợp nhiều caption cùng số. Các tùy chọn bảng, công thức, mã giả và tính softmax vẫn cần bật thử.
- Làm rõ các điểm còn thiếu trong câu trả lời API/UI đã đo, gồm cách phát biểu điều kiện đủ của math-0131, tên tham số của code-0038 và tên ma trận Gram trong math-0137.

### Đối chiếu từng phát biểu với nội dung nguồn

Rà thủ công 12 phát biểu thuộc 6 câu đối chứng. Có 8 phát biểu được hỗ trợ đầy đủ, 1 chỉ được hỗ trợ một phần, 2 dẫn nhầm trang và 1 thêm thông tin thiếu căn cứ. MMLU có điểm 5-shot và danh sách môn mẫu, thiếu nội dung và thứ tự năm ví dụ. Với TRPO, trang 14 mô tả cách thu nhỏ β đến khi objective cải thiện, trang 4 được câu trả lời dẫn lại không chứa đoạn này. Bản nháp còn tự thêm một ngưỡng tăng trưởng tối đa. Biên bản lưu ở data/benchmark/pipeline_repairs/evidence_sufficiency/manual_claim_audit.json.

| Phép thử trên gói bằng chứng cũ | Kết quả |
|---|---|
| Yêu cầu chép trích đoạn trước khi trả lời, cùng seed và byte ảnh | Ba câu thiếu dữ kiện nhận được lời từ chối phù hợp về nội dung, nhưng không trả đúng cấu trúc khi thiếu nguồn. Chỉ một trong ba câu đủ dữ kiện có trích đoạn khớp theo chuỗi đã chuẩn hóa. Một câu bị cắt giữa JSON, câu công thức đổi sang ký pháp khác. |
| Cho phép trả duy nhất UNKNOWN khi thiếu trường được hỏi | TRPO bỏ phần ngưỡng tự thêm ở một ca nhưng vẫn dẫn trang 4. MMLU vẫn suy đoán về cách dùng danh sách ví dụ. Lượt thử dừng sau 4 ca vì RAM chạm mức kiểm tra 1 GiB. |
| Phân loại đủ/thiếu riêng với schema Ollama | Cả 6 ca bị gắn thiếu, gồm 3 ca đủ chứng cứ. Đổi thứ tự hai lựa chọn trên một cặp vẫn bác nhầm ca bảng đúng. Mỗi lượt lạnh khoảng 12–13 giây, trong đó nạp model khoảng 8–9 giây. |

Giữ các phương án trên ngoài app. Lượt thử tách token tiếng Việt nguyên từ đưa trang chuẩn vào nhóm đầu ở code-0060 nhưng chưa tìm được phần line search ở negative-code-0016. Với ca này, BM25 đã xếp đoạn p0014-c002 cao theo điểm thô nhưng kết quả gộp đẩy trang 14 ra khỏi 4 đoạn chính. Tăng điểm theo cụm chữ thêm đưa trang 5 lên đầu, vẫn thiếu đoạn giải thích ở trang 14 và còn làm câu bảo vệ negative-code-0015 trả nhầm hệ số 1/2. Giữ cấu hình truy xuất hiện tại. Trace các phép thử nằm cùng thư mục evidence_sufficiency/.

### Trùng số hiệu bảng ngoài danh sách truy xuất

Khi dò bảng theo PDF, kiểm số hiệu trên toàn tài liệu trước khi chọn vùng. Nếu Table 10 xuất hiện hai lần ở hai trang và truy xuất chỉ đưa về một trang, app giữ gói nguồn thường để Qwen còn thấy ngữ cảnh. Kiểm thử PDF có caption trùng xác nhận nhánh tập trung lùi về luồng thường. Bốn phép đối chiếu với RoBERTa, ALBERT, Chinchilla và Attentive CutMix giữ cùng vùng nguồn. Dò toàn PDF tốn khoảng 39–415 ms trong lượt nhỏ này. Nhánh vẫn nằm trong tùy chọn bảng thử nghiệm.

### Tách truy xuất khỏi phép tính ở ECE

Ở math-0123, truy xuất có trang 3 nhưng lấy đoạn nói về kiến trúc, trong khi định nghĩa ECE nằm ở p0003-c001. B0 trả 0,14 và dẫn trang 2. Khi đã cấp trang 3, Qwen lập đúng biểu thức tổng có trọng số nhưng tính thành 10%. Ba hạng tử đóng góp 5, 3 và 1 điểm phần trăm, tổng đúng **9%**. Đã lưu trace văn bản và phép tính đối chiếu trong data/benchmark/pipeline_repairs/calibration_error/source_trace.json. Cần sửa riêng cách lấy đoạn định nghĩa và phần tính tổng.

### Tính ECE từ các nhóm có đủ dữ liệu

Nhánh tính trực tiếp nhận số mẫu, độ chính xác và độ tin cậy trung bình cho từng nhóm khi ba danh sách đã ghi rõ và có cùng số phần tử. Tìm định nghĩa ECE chuẩn trong PDF của paper đang hỏi trước khi tính. Kiểm cả trường hợp đoạn truy xuất không chứa phương trình. Chỉ trả kết quả khi định nghĩa phù hợp có đúng một trang. Câu hỏi yêu cầu gộp nhóm, có số liệu không hợp lệ hoặc thiếu định nghĩa tiếp tục qua đường hỏi đáp hiện có.

| Đường dùng | Kết quả | Trang mở trong app |
|---|---|---|
| PDF đã lưu, math-0123 | Tính đúng 9%, trước đó B0 trả 0,14 và phép thử có trang chuẩn trả 10% | 3 |
| Một paper từ Catalog B qua Corpus C, arXiv:1901.06852 | Tính đúng 13% với hai nhóm và toán hạng viết dạng phần trăm | 2 |

Cả hai lượt AppTest truy xuất trên index thật rồi mở trang công thức. Riêng đoạn tìm định nghĩa và tính toán mất khoảng 0,09 và 0,19 giây. Phép đo này không bao gồm truy xuất, nạp E5 hay render giao diện. Hai lượt tính không gọi sinh câu trả lời từ Ollama. Nhánh dùng tùy chọn đang có DEEPRESEARCH_EXACT_CALCULATION=1. Các đầu vào công thức khác và câu hỏi toàn Corpus C không thuộc phạm vi của nhánh tính này. Biên bản nằm trong data/benchmark/pipeline_repairs/calibration_error/live_app_ece.json.

### Tên tham số trong khai báo mã giả

Ở code-0038, vùng cắt đã đúng và khai báo chứa cả Return p, In-out q. Qwen đọc phần thân rồi chỉ nói p và q được truyền vào một hàm khác. Tách riêng dòng khai báo vẫn cho kết quả đó ở phép thử cùng ảnh. Tách các cặp ký hiệu và nhãn nguyên văn thành từng dòng, giữ nguyên thân và ảnh, cho kết quả đúng **p là Return, q là In-out**.

Thay đổi chỉ bổ sung cặp ký hiệu và nhãn cho câu hỏi gọi tên tham số, khi nhãn xuất hiện rõ trong khai báo của một thủ tục xác định. Kiểm AppTest với PDF và Qwen thật xác nhận câu trả lời và ảnh vùng mã giả trang 5. Ba câu hỏi về vòng lặp và các lời gọi bên trong trên cùng paper giữ nguyên gói bằng chứng. Kiểm thử PDF tổng hợp kiểm cả dấu phẩy bên trong tham số dạng bộ và nhãn khác paper kiểm thử. Nhánh dùng tùy chọn đang có DEEPRESEARCH_PROCEDURE_EVIDENCE=1. Biên bản nằm trong data/benchmark/pipeline_repairs/procedure_regions/ui-code-0038.json. Bộ kiểm thử sau hai thay đổi đạt 104/104.

### Trả lời đủ phép thế và tên ma trận trong hệ suy ra

Với math-0137, cả phép thế và tên Gram đã có trong cùng vùng PDF. Thử nhắc ở system prompt hoặc đưa dòng mô tả Gram lên trước vẫn thiếu ý. Chỉ dẫn cuối của luồng công thức trước đó yêu cầu ghi công thức rồi dừng. Với nhánh đã trích được phương trình suy ra, thay chỉ dẫn này bằng yêu cầu trình bày phép thế, phương trình và tên ma trận khi nguồn gọi tên nó. Trên cùng PDF, vùng ảnh và seed, Qwen trả đủ w = Xᵀα, phép thế vào Xw = y, hệ XXᵀα = y và tên Gram/kernel. AppTest với Qwen thật mở đúng vùng trang 9. PDF đối chứng chỉ chứa hệ BBᵀz = d không có tên ma trận vẫn trả đúng hệ, cùng ma trận hệ số BBᵀ. Nhánh dùng tùy chọn DEEPRESEARCH_FORMULA_EVIDENCE=1. Chi tiết ở data/benchmark/pipeline_repairs/derived_formula/ui-math-0137-with-matrix-name.json. Bộ kiểm thử đạt 104/104.

Ở math-0131, thử riêng chỉ dẫn giữ lượng từ, trích riêng phát biểu định lý và nhắc lại yêu cầu ở cuối prompt. Cả ba vẫn dùng cách nói “cần” dù nguồn phát biểu tồn tại. Ca GAN giữ đúng “khi và chỉ khi”. Một ca bổ đề vẫn đọc sai trị riêng khi tăng chỉ dẫn trong system prompt. Chỉ dẫn ở cuối user prompt đọc đúng trị riêng nhưng tự mở đầu bằng “Sai” trong một câu hỏi trung tính. Giữ các thử nghiệm định lý ngoài app. Dấu vết đầu vào và kết quả nằm trong data/benchmark/pipeline_repairs/theorem_anchors/.

### Giữ cột và trang nguồn khi bảng kéo dài qua nhiều trang

Tái hiện trên Table 6 của Optimal Survival Trees. Câu hỏi yêu cầu hai điểm Brier tại mức censoring 0,8. Hai ô cần đọc nằm ở trang 30 và 32. Truy xuất Corpus cũ lấy các trang 20, 41, 13, 16 và 21. Gói gửi ảnh chỉ còn trang 20 và 41 nên Qwen trả thiếu dữ kiện. Giữ nguyên danh sách truy xuất và bỏ ảnh thôi vẫn không cung cấp hai ô cần đọc. Lượt đối chứng đó trả lời chung về phương pháp và tự khẳng định OST luôn đạt điểm cao nhất.

Nhánh bảng thử nhận caption tiếp nối khi có cùng số hiệu ở các trang liên tiếp, mỗi phần có cùng tiêu đề và phát hiện được lưới bảng. Dùng ranh giới caption kế tiếp để giữ Table 6 tách khỏi Table 7 cùng trang 32. Đọc các ô trong nhóm hàng được nhắc đích danh và giữ trang riêng cho từng phần. Với ô gộp chứa nhiều dòng, chỉ ghép khi các cột có cùng số dòng. Nếu chuỗi hoặc tiêu đề không nhất quán, tiếp tục dùng bằng chứng truy xuất thường. Các yêu cầu tổng hợp toàn bảng đi theo luồng thường.

| Bảng | Hàng 1, cột 0,8 | Hàng 2, cột 0,8 |
|---|---|---|
| Table 6 | 3D Spatial Network, OST, 0,48, trang 30 | Servo, OST, −0,12, trang 32 |
| Table 7 | 3D Spatial Network, OST, 0,87, trang 32 | Real Estate 1, OST, 0,84, trang 34 |
| Table 8 | 3D Spatial Network, OST, 0,84, trang 34 | Online Video Characteristics, OST, 0,94, trang 36 |
| Table 9 | 3D Spatial Network, OST, 0,09, trang 36 | AutoMPG, OST, 0,34, trang 37 |

Đọc đúng 8/8 ô điều tra trong bốn bảng trên cùng paper. Table 10 của paper này thiếu tiêu đề hoàn chỉnh trong lưới phát hiện ở trang cuối. Bảng chữ trong một PDF khác có dấu “continued” nhưng bộ phát hiện theo chữ tách vỡ cột. Hai trường hợp đều rơi về luồng cũ. Chi phí đọc bảng ở bốn lượt đo là khoảng 0,82–0,85 giây. Lượt Qwen Table 6 với cùng kết quả truy xuất, model và seed giảm đầu vào từ 2.885 xuống 763 token. Lượt Corpus C thật và lượt hỏi trên PDF lập chỉ mục mới đều trả đúng hai ô, dẫn đúng từng trang và mở được cả hai vùng ảnh. Lượt đầu vào PDF dùng cache thử mới, 41 trang, mất khoảng 50 giây để parse và lập chỉ mục trên CPU. Các phép đo chỉ mô tả ca này. Nhánh tiếp tục bật thử bằng DEEPRESEARCH_TABLE_LAYOUT_EVIDENCE=1.

Kiểm thử PDF tổng hợp xác nhận nối từ trang 1 tới trang 3, giữ tên cột và từ chối ghép khi cột lặp đổi. Bộ kiểm thử đạt 105/105. Biên bản và bảng ô nằm trong data/benchmark/pipeline_repairs/continued_tables/.

### Tìm đúng bảng, giữ đơn vị và loại chú giải hình

Ở table-0032 của CLIP, đoạn có ô thật nằm ở trang 7, đứng hạng 12 trong BM25 và hạng 27 trong embedding. Hợp nhất mặc định lấy đoạn đứng đầu ở trang 47 và trang 6 đứng thứ hai. Trang 6 nhắc Table 1 và ghi lại điểm ImageNet, đủ để Qwen trả 76,2%, còn ô thật ở trang 7 không vào bốn đoạn chính. Kiểm riêng tăng điểm caption đưa đoạn trang 7 lên đầu, cùng trang với vùng bảng đã xác định bằng PDF. Giữ thay đổi ở bước đóng gói theo caption; chưa đổi thứ hạng mặc định toàn hệ thống.

Khi chỉ đưa ô gốc, Qwen trả 76,2 và dẫn trang 7, mất đơn vị phần trăm. Giữ đoạn xác nhận tỉ lệ ở trang 6 khi đoạn nhắc đúng số bảng và có giá trị phần trăm trùng với hàng được hỏi. Quy tắc cũng yêu cầu ít nhất hai giá trị của bảng khớp để hạn chế ghép nhầm. Biên bản riêng Table 1 và Table 10 xác nhận khớp đúng số. Ảnh cắt giữ cả phần caption bị chia block sau dấu gạch nối. AppTest thực tế trả **76,2%**, mở Table 1 trang 7 và phần xác nhận ở trang 6.

Ở Table 7 của Chinchilla, vùng cắt cũ nối lên cả Figure 6 nên gói chữ chứa chú thích và nhãn trục MMLU. Dừng vùng khi chạm caption hình ở phía trên. Ảnh mới chỉ còn tiêu đề cột, bảng và chú thích Table 7. Cùng câu hỏi, nguồn truy xuất và seed, Qwen giữ đúng **82,3 và 71,6**; token đầu vào giảm từ 1.119 còn 806 trong phép so chỉ đổi vùng bảng. Lượt thử đầu nếu chỉ khớp số theo toàn bảng thì kéo nhầm đoạn LAMBADA ở trang 11 vào câu RACE-h. Ràng buộc khớp hàng người dùng hỏi loại đoạn đó khỏi lượt cuối. App mở đúng vùng trang 12. Ba ca kiểm tra lại RoBERTa, ALBERT, Chinchilla Table 9 tiếp tục đọc được bảng và không tự gắn thêm đoạn phần trăm.

Nhánh tiếp tục dùng DEEPRESEARCH_TABLE_LAYOUT_EVIDENCE=1. Các phép đo trên hai câu dùng để xác nhận từng lỗi, chưa đo lại điểm tổng. Lưu thứ hạng, gói nguồn, ảnh và biên bản AppTest trong data/benchmark/pipeline_repairs/clip_table/. Đủ 106 kiểm thử qua.

### So cặp có và thiếu trường thông tin trên cùng đoạn TRPO

Tách đúng đoạn p0014-c002 rồi hỏi về giới hạn số lần thử, hệ số co giảm, điều kiện dừng và hai mục tiêu của line search. Trên cùng đoạn, Qwen trả đúng hai câu có đáp án và dẫn trang 14. Với câu giới hạn, model đã dẫn trang 14 nhưng thêm điều kiện dừng theo quan hệ “hoặc”. Với câu hệ số, model vẫn biến ví dụ 1/2 trong đề thành giá trị của paper. Nhắc kiểm giá trị cụ thể ở cuối prompt sửa câu hệ số khi chỉ gửi đoạn trọng tâm. Khi trả đoạn này vào gói đầy đủ cùng ảnh gốc, lỗi hệ số xuất hiện lại, cả có và không có lời nhắc. Ca batch size Chinchilla giữ đúng hai số.

Thử chọn số thứ tự câu có thông tin trong gói ngắn. Ba câu đối chứng có đáp án chọn đúng dòng, nhưng ba câu thiếu thông tin cũng chọn một dòng gần nghĩa. Trong cặp MMLU, cả câu hỏi về điểm và câu hỏi về năm ví dụ có thứ tự đều chọn cùng dòng 67,6%. Chưa đưa các thử nghiệm này vào app.

Log upload ghi thêm ID đoạn thực gửi, trang, số ký tự sau khi cắt, cờ cắt và SHA-256 của phần chữ đã gửi. Kiểm hợp lệ trích dẫn dùng danh sách đoạn đã đóng gói cùng trang ảnh. AppTest dùng PDF thật, kết quả truy xuất cố định và Ollama thật xác nhận lượt TRPO lấy được các trang 1, 4, 5, 6 nhưng thực gửi chữ từ trang 1 và 4. Đối chiếu hash của cả bốn đoạn với nội dung request. Chạy đủ 106 kiểm thử. Lưu kết quả từng cặp, đầu vào và receipt trong data/benchmark/pipeline_repairs/evidence_sufficiency/scoped_source/.

### Giữ đúng nhóm mẫu khi hai nhóm bảng có số hàng khác nhau

Thử giữ thêm một đoạn chữ ngoài trang ảnh bằng điểm khớp từ khóa, giữ ảnh và seed như cũ. Ca softmax math-0091 tính được các phân số đúng nhưng vẫn dẫn trang 4 và mở đầu bằng “Sai”. Ca table-0096 đọc đúng 334M và 18M, còn gắn sai số layer và trang. Hai ca bảo vệ math-0096 và negative-code-0015 bị suy diễn sai. Giữ cách thêm đoạn chung ngoài app.

Với table-0096, nhánh đã khôi phục được Table 1 ở trang 5. Bản chữ phẳng trộn nhãn ALBERT vào hàng xlarge. Bộ đọc nhóm trước chỉ nhận hai nhóm cùng danh sách hàng và cột số. Mở rộng khi nhóm có thêm hàng ở cuối nhưng giữ cùng các nhãn đầu, và mỗi cột có cùng kiểu số hoặc Boolean. Bảng sau sửa giữ riêng BERT-large **334M, 24 layer** và ALBERT-large **18M, 24 layer**. Trên cùng PDF, ảnh, kết quả truy xuất và seed, Qwen đổi từ 1,8 lần và “khác nhau” thành khoảng 18,5 lần và cùng 24 layer. Thương số 334/18 xấp xỉ 18,56. Ca bảo vệ table-0097 giữ 64M, 89M, 81,6 và 81,7.

AppTest dùng Ollama và PDF thật, phát lại danh sách đoạn đã lưu để giữ nguyên đầu vào truy xuất. Giao diện mở vùng bảng và trang trích dẫn 5. Kiểm thử tổng hợp bảo vệ trường hợp hai nhóm có số hàng khác nhau và trường hợp một cột trộn số với Boolean. 107/107 kiểm thử qua. Nhánh vẫn bật thử bằng DEEPRESEARCH_TABLE_LAYOUT_EVIDENCE=1. Lưu đối chứng và biên bản trong data/benchmark/pipeline_repairs/visual_text_budget/.

### Kiểm tra các nhánh khi bật cùng lúc

Bật đồng thời bốn tùy chọn bảng, thủ tục, phương trình và tính trực tiếp. AppTest trên luồng upload dùng PDF thật, kết quả truy xuất phát lại từ các đoạn đã lưu và seed 45. Cả năm ca hiển thị đúng kết quả và ảnh nguồn.

| Ca | Kết quả trên giao diện | Trang |
|---|---|---:|
| RoBERTa, table-0014 | Tăng 2,1 điểm từ 87,3 lên 89,4 | 7 |
| node2vec, code-0038 | p là Return, q là In-out | 5 |
| Hệ tuyến tính, math-0137 | XXᵀα = y và tên ma trận Gram | 9 |
| Softmax, math-0091 | 1/6, 1/2 và 1/3 | 3 |
| ECE, math-0123 | 9% | 3 |

Trên Catalog B → Corpus C, dùng tìm kiếm và chỉ mục thật từ đầu tới cuối. Hai ca nữa qua kiểm tra: ECE 13% mở trang 2, Attentive CutMix chênh 1,71 điểm phần trăm mở trang 5. Kết quả 7/7 là kiểm tra các ca sửa và trích dẫn khi chạy chung, không dùng làm điểm tổng. Lưu biên bản trong data/benchmark/pipeline_repairs/combined_ui/. README đã có cách bật và tắt các nhánh.

Với câu TRPO hỏi tỉ lệ co giảm, giữ nguyên byte ảnh, các đoạn nguồn và seed, chỉ đổi ví dụ trong câu hỏi. Bản gốc có “ví dụ 1/2” trả rằng nguồn không nêu hệ số. Bỏ ví dụ thì model suy đoán hệ số 2. Đổi ví dụ thành 0,9 thì model lại báo thiếu dữ kiện. Bằng chứng không ủng hộ bỏ ví dụ khỏi prompt. Giữ nguyên câu hỏi người dùng và lưu phép thử trong evidence_sufficiency/example_values/source-locked-trpo.json.

### Ưu tiên trang in định lý và giữ phần công thức đi kèm

Bộ chọn ảnh cũ có thể chọn trang nhắc “Theorem 1” sớm hơn trang in phát biểu. Sửa nhận diện nhãn chính xác, ưu tiên nhãn in đậm ở đầu dòng và không ghép Theorem 1 với Theorem 1.2. Khi nhãn mơ hồ, quay về các trang truy xuất. Nếu thấy đoạn mở đầu phần chứng minh ngay trong cùng cột, vùng cắt giữ các dòng công thức và kết luận đứng trước đó. Kiểm tra các tình huống nhắc trong văn bản, trùng nhãn, số phân cấp và công thức ở block riêng bằng PDF tổng hợp.

| PDF trong Corpus C | Trang bộ chọn cũ → mới | Kiểm tra trên app |
|---|---|---|
| Test-Time Training, arXiv:1909.13231 | 7 → 8 | Đổi điều kiện “tích vô hướng dương” thành **lớn hơn ε**, dẫn trang 8. Vùng gửi Qwen có cả (10), (11) và dòng mô tả một bước cập nhật. |
| Strong Convergence of Riesz Logarithmic Means, arXiv:2002.04642 | 3 → 7 | Trả đúng **0 < p < 1/2**, dẫn trang 7. Vùng gửi Qwen giữ bất đẳng thức (8) cùng câu định nghĩa. |

Dùng Catalog B, Corpus C, PDF, chỉ mục và Ollama thật. App mở đúng trang trích dẫn của cả hai. Các ảnh crop và biên bản nằm trong data/benchmark/pipeline_repairs/theorem_anchors/. Bộ kiểm thử đủ 108 bài qua; sau khi thêm đối chiếu ảnh không lấn sang phần chứng minh, chạy lại module pipeline cũng qua.

Ở ca ReLU math-0131, thu vùng cắt về đúng đoạn phát biểu vẫn chưa sửa được chữ “cần”. Viết lại câu hỏi thành dạng “với bao nhiêu trọng số thì có thể” cho đáp án đúng mức khẳng định khi giữ nguyên ảnh cũ, nhưng với câu yêu cầu đích danh số tối thiểu Qwen vẫn trả 2n+d. Giữ nguyên câu hỏi trong app. Hai lỗi hiện đã phân biệt được: chọn nhầm trang/vùng đã sửa, còn diễn đạt điều kiện đủ cần xử lý ở bước trả lời.

### Giữ mức khẳng định của phát biểu tồn tại

Hai câu hỏi trên cùng PDF ReLU được kiểm riêng. Câu hỏi số lượng chỉ cần nêu cấu hình định lý chứng minh tồn tại. Câu hỏi số tối thiểu cần nói rõ phát biểu chưa xác lập cận đó. Nhánh mới đọc số lượng trực tiếp từ phát biểu in đậm có số hiệu duy nhất vào đúng đơn vị câu hỏi. Nhánh chỉ áp dụng cho phát biểu tồn tại một câu với một số lượng khớp. Các phát biểu có tối ưu, cận dưới, nhiều câu hoặc câu hỏi thêm điều kiện sử dụng luồng hỏi đáp thường.

| Câu hỏi | Kết quả trên app |
|---|---|
| Cần bao nhiêu trọng số theo Định lý 1 | Khẳng định tồn tại cấu hình với **2n+d** trọng số |
| Cần tối thiểu bao nhiêu trọng số | Cho thấy **2n+d** là đủ cho cấu hình nêu trong định lý, chưa xác lập số tối thiểu |

Bật thử bằng DEEPRESEARCH_FORMULA_EVIDENCE=1. AppTest trên PDF thật với các đoạn truy xuất phát lại xác nhận cả hai câu mở đúng phát biểu và ảnh trích dẫn trang 8. Lượt trả lời trực tiếp không gọi sinh qua Ollama. PDF tổng hợp kiểm công thức tham số độc lập, sai đơn vị, hỏi thêm ý và từ tối ưu. Lượt dò thêm 25 paper trong Corpus không tìm được phát biểu thứ hai phù hợp bộ nhận diện này, nên bằng chứng PDF thật hiện giới hạn ở paper ReLU. Bộ kiểm thử qua 109/109. Biên bản trong data/benchmark/pipeline_repairs/theorem_anchors/. Nhánh chưa giải quyết các lỗi thiếu dữ kiện ngoài kiểu câu hỏi này.

### Tiếp tục đúng ca sau khi chạm sàn RAM

Runner tối ưu trước đây ghi ca bị ngắt bởi sàn RAM vào file dự đoán. Lệnh --resume coi các ID trong file đó là đã xử lý. Bản sửa ghi lần ngắt vào file .ram-errors.jsonl và dừng, để lần chạy kế tiếp tiếp tục đúng ID còn thiếu. Kiểm RAM ngay trước sinh bằng cửa kiểm sẵn có. Manifest vẫn ràng buộc dữ liệu đầu vào, model và mã nguồn của lượt chạy.

Xác minh trên hai ca Chinchilla bằng Qwen 4B thật và ngưỡng khởi động 6 GiB trong 60 giây ở cả hai lượt. Hoàn thành table-0071 trước, rồi mô phỏng mẫu 512 MiB ngay trước sinh ở table-0072. File dự đoán lúc dừng chỉ có table-0071, còn log lỗi có table-0072. Lượt resume chạy đúng table-0072, giữ byte của bản ghi đầu. Gọi resume lần cuối không sinh thêm dòng. Hai câu trả đúng số và nguồn trang 9, 11. RAM trống thấp nhất lấy mẫu ở hai lượt sinh là 4,40 và 4,42 GiB. Riêng mẫu 512 MiB là giá trị mô phỏng. Biên bản tại data/benchmark/pipeline_repairs/resource_timing/resume-20261214T171926/receipt.json. Bộ kiểm thử đạt 110/110.

### Thử thu ảnh vừa đủ khi request vượt nhẹ context

Phát lại hai bộ chữ và ảnh đã từng vượt context, cùng Qwen 4B và seed 45. Ở code-0063, thu ảnh còn 78% phục hồi request nhưng lượt hiện tại làm rơi ký hiệu max trong ràng buộc KL. Ảnh 90% giữ được ký hiệu này, dù cách viết chỉ số LaTeX vẫn chưa đúng hoàn toàn. Crop thủ công quanh phương trình ở trang 3 giữ được ký hiệu với ít token hơn; phép thử này dùng tọa độ đối chiếu và chưa tự chọn vùng trong app.

| Ca | Ảnh 78% | Ảnh 90% | Crop tập trung |
|---|---:|---:|---:|
| code-0063 | 3.234 token, mất max trong lượt thử | 3.674 token, có max, trang 3 | 3.119 token, có max, trang 3 |
| negative-0029 | 3.241 token, nhận ra thiếu giấy phép | 3.681 token, nhận ra thiếu giấy phép, trang 6 | Chưa thử |

Cập nhật retry trong src/llm.py. Khi thông báo chứa số token và chỉ vượt tối đa 1% context, thử 90% trước. Nếu máy chủ vẫn báo vượt context, thử 78% từ ảnh gốc. Request vượt nhiều hoặc thiếu số đo trong thông báo dùng 78%. Các mức giữ nguyên văn bản, thứ tự trang và tham số sinh. Đã phát lại cả hai lỗi từ ảnh nguyên kích thước qua hàm sau sửa, đều phục hồi ở bước 90%. Kiểm thử mô phỏng xác nhận khi mức 90% tiếp tục lỗi thì mức 78% vẫn được dùng.

Với crop bảng RoBERTa, ở câu gốc kèm chữ theo bố cục, cả hai mức giữ được hai ô **87,3 và 89,4**, chênh **2,1 điểm**, dẫn trang 7. Khi chỉ đưa ảnh hoặc đổi cách hỏi thành liệt kê hai ô, Qwen vẫn có lượt lấy nhầm hoặc thiếu ô. Do đó chỉ coi đây là phép kiểm giữ khả năng đọc trên gói nguồn đã xử lý. 110/110 kiểm thử qua. Lưu các phép so và ảnh trong data/benchmark/pipeline_repairs/context_images/quality/.

### Đọc hệ số và giới hạn số lần thử từ đoạn mô tả line search

Tách phép đối chiếu hai thiết lập khỏi bước sinh tự do. Nhánh đọc trực tiếp nhận câu hỏi nói rõ line search hoặc backtracking và hỏi một trong hai trường, hệ số nhân hoặc số lần thử tối đa. Nó nối ký hiệu được định nghĩa trong thủ tục với giá trị cấu hình ghi trong đoạn về backtracking. Nếu gặp giá trị mâu thuẫn hoặc ký hiệu chưa gắn được với số, trả về luồng thường. Với đoạn duy nhất nói rõ giảm bước theo hàm mũ cho đến khi thỏa điều kiện nhưng thiếu đúng trường được hỏi, câu trả lời giới hạn ở nội dung của đoạn đó và dẫn trang nguồn.

| Ca kiểm AppTest | Kết quả | Trang mở |
|---|---|---|
| TRPO, hỏi hệ số nhân kèm ví dụ 1/2 | Đoạn nguồn chưa nêu hệ số cụ thể | 14 |
| TRPO, hỏi số lần thử tối đa | Đoạn nguồn chưa nêu giới hạn cụ thể | 14 |
| Shape Analysis of Functional Data, arXiv:2105.08604 | Hệ số τ = 0,5 trong cấu hình mô tả | 7 và 9 |
| Range Penalization, arXiv:2606.10916 | Giới hạn 6 lần tìm kiếm mỗi vòng trong thiết lập mô tả | 33 |

Bốn ca dùng PDF và truy xuất thật trên upload hoặc Catalog B → Corpus C. UI mở đúng đoạn, gồm cả trang định nghĩa và trang gán giá trị khi tách nhau. Nhánh không gọi sinh Ollama trong bốn lượt, dùng tùy chọn DEEPRESEARCH_PROCEDURE_EVIDENCE=1. Kiểm thử tổng hợp có hệ số và giới hạn khác, ví dụ trong câu hỏi, thiết lập không liên quan và câu hỏi điều kiện dừng đi theo luồng thường. 111 kiểm thử qua. Biên bản nằm trong data/benchmark/pipeline_repairs/evidence_sufficiency/settings_from_pdf/. Câu thiếu dữ kiện ở các dạng khác, như yêu cầu danh sách prompt MMLU đầy đủ, vẫn cần kiểm riêng.

### Phân biệt bảng điểm MMLU với nguyên văn prompt

Ca negative-0038 hỏi prompt đầy đủ và thứ tự năm ví dụ. Nhánh đọc trực tiếp xác định caption báo kết quả cùng benchmark và mức 5-shot, rồi báo đúng phạm vi thiếu dữ kiện của đoạn nguồn. App mở trang 11 với hàng điểm và caption. Câu đối chứng hỏi điểm MMLU vẫn qua Qwen và trả đúng **67,6%**, trang 11.

Khi người dùng hỏi nguyên văn prompt trong một hình có số hiệu, nhánh chỉ trích khi nhận diện được caption prompt và khung chữ trên PDF. Kiểm trên SciArena arXiv:2507.01001, Hình 12. App chép phần System Prompt và User Prompt theo thứ tự trong khung, giữ placeholder và mở ảnh vùng trang 29. Kiểm thử tổng hợp kiểm thứ tự hai ví dụ, tách riêng system prompt khi được yêu cầu và phân biệt Hình 2 với Hình 20. Nếu nguồn có dấu hiệu chứa prompt liên quan nhưng không tách được khung rõ, câu hỏi vẫn dùng luồng hỏi đáp thường.

Ba AppTest sử dụng PDF và chỉ mục thật. Hai lượt đọc trực tiếp không gọi sinh qua Ollama. Giữ nhánh trong tùy chọn DEEPRESEARCH_PROCEDURE_EVIDENCE=1. Bộ kiểm thử đạt 113/113 và chạy lại test prompt sau khi bổ sung chọn vai trò. Biên bản nằm trong data/benchmark/pipeline_repairs/evidence_sufficiency/prompt_from_pdf/. Phạm vi là prompt có khung rõ hoặc báo cáo điểm có định danh; các dạng thiếu thông tin khác cần kiểm riêng.

### Giữ hai giá trị tham số và phạm vi dấu căn trong đoạn nguồn

Với `math-0064`, B0 dẫn đúng trang 3 nhưng chỉ nêu công thức biến đổi tổng quát. Khi phát lại các ID chunk và trang ảnh đã lưu với seed 45, Qwen nêu hai giá trị nhưng bỏ dấu căn của phương sai. Trang 3 có đủ lời giải thích và hai phép gán ở đầu cột phải. Text native tách dấu căn thành một dòng `p`. Thay riêng ảnh trang 3 bằng ảnh vùng gán giúp đọc được dấu căn, nhưng lượt đó thiếu lý do. Ghép cả chữ và ảnh đúng vùng giúp một lượt trả đủ hai ý. AppTest với crop và chữ chưa phục hồi vẫn có lượt trả thiếu công thức khi dùng cấu hình sinh của app.

Nhánh `DEEPRESEARCH_FORMULA_EVIDENCE=1` tìm hai phép gán cho cặp ký hiệu được hỏi, trong các trang truy xuất và cùng vùng văn bản. Vùng chọn giữ đoạn giải thích ngay trước các phép gán. Khi dấu căn Computer Modern bị tách dòng, tọa độ thanh ngang và ký tự phía dưới xác định đối số để ghi lại dưới dạng `sqrt(...)`. Tài liệu thiếu thanh, có nhiều phép gán cho cùng một ký hiệu hoặc tách hai phép gán sang cột khác sẽ giữ cách đọc thông thường. Nhánh dùng ký hiệu và bố cục, có thể dùng cho PDF khác.

| Ca kiểm | Kết quả |
|---|---|
| Batch Normalization, upload lập chỉ mục mới | Nêu lý do khôi phục sức biểu diễn, γ = căn phương sai và β = kỳ vọng, mở vùng trang 3 |
| Batch Normalization, phát lại nguồn với seed 45, 46, 47 | 3/3 đủ hai giá trị và lý do, khoảng 1,53–1,58 giây suy luận với model đã nạp |
| EfficientNet, PDF `1905.11946v5`, cố định trang đầu vào | α = 1,2 và β = 1,1, mở nguồn trang 5 |
| Distillation, PDF `2012.12877v2`, cố định trang đầu vào | τ = 3,0 và λ = 0,1, mở nguồn trang 15 |

Kiểm thử tổng hợp giữ ε trong hoặc ngoài căn theo chiều dài thanh và giữ chuỗi gốc khi thiếu thanh. 115/115 kiểm thử qua. Các phép đo ở đây kiểm nhóm lỗi này, gồm một lượt upload và hai PDF với bằng chứng trang cố định. Biên bản lưu trong `data/benchmark/pipeline_repairs/formula_readers/identity_recovery/`.

Đối chứng hai dòng văn bản thường trên cùng trang 3 với ảnh 3×. Text native giữ đủ từ và thừa glyph `p` từ dòng công thức gần đó. Qwen chép đúng hai dòng trong 1,27 giây. RapidLaTeXOCR biến đoạn văn thành LaTeX và đổi hoặc thiếu từ, mất 2,32 giây sau nạp. Giữ bộ OCR chuyên dụng ở mức thử nghiệm. Chưa đo đỉnh RAM/VRAM ghép cặp cho lượt này hoặc đối chiếu ma trận lớn và PDF scan.

### Lập chỉ mục PDF scan và kiểm phần ký hiệu còn mất

Raster hóa trang 5 của EfficientNet thành PDF một trang để giữ nguyên nội dung in và bỏ lớp chữ. Parser ban đầu tạo 0 chunk. Bản hỗn hợp gồm trang chữ gốc, trang scan và trang chỉ có folio. OCR dự phòng của PyMuPDF đọc trang chủ yếu là ảnh khi lớp chữ rỗng hoặc chỉ có folio. Nhánh bật qua `DEEPRESEARCH_SCAN_OCR_TESSDATA` trong luồng upload, chạy CPU đến 200 DPI với giới hạn kích thước ảnh, gắn cờ đoạn OCR và ưu tiên ảnh trang đó trong prompt. Chỉ mục tính fingerprint theo ngôn ngữ và hash gói nhận dạng. Lỗi thiếu gói được báo theo trang và lần tải lại có thể thử lại. [OCR trong PyMuPDF](https://pymupdf.readthedocs.io/en/latest/ocr/index.html)

- **Upload bản scan một trang.** Tạo 4 chunk, dùng lại được chỉ mục, trả đúng FLOPS mục tiêu **400M** và mở trang 1. Lượt parse khoảng 2,18 giây. Trang chữ và trang chỉ có folio của bản hỗn hợp giữ nguyên chunk và các dòng có nội dung so với mốc trước.
- **PDF hỗn hợp, hỏi ba hệ số.** Qwen dẫn đúng trang 2 nhưng nhầm β thành 1,15 và γ thành 1,7. OCR toàn trang ghép chữ hai cột, rồi ngân sách prompt cắt mất dòng có ba giá trị. Với cùng câu hỏi và seed 45, thay ảnh bằng crop vùng hệ số giúp đọc đúng giá trị nhưng lại dẫn nhầm trang 3. Thay riêng văn bản bằng OCR của crop giữ đúng giá trị và trang 2. Ghép chữ OCR cùng ảnh crop trả **α = 1,2, β = 1,1, γ = 1,15**, dẫn trang 2. Các crop dùng tọa độ đối chiếu thủ công trong phép thử này. Còn phải tìm vùng bằng bố cục và truy vấn trong luồng app.
- **Đối chứng tiếng Việt.** `vie` và `eng+vie` giữ đúng chữ có dấu và số 137 trên mẫu hai dòng, còn dính hai khoảng trắng. `eng` làm sai một số dấu. Thiếu gói nhận dạng sinh cảnh báo riêng và trang có lớp chữ trong PDF vẫn được lập chỉ mục.

116/116 kiểm thử qua. Biên bản và ảnh đối chiếu nằm trong `data/benchmark/pipeline_repairs/scan_ocr/`. Chưa đo đỉnh RAM/VRAM ghép cặp của OCR và hỏi đáp. Công thức, bảng scan và PDF có nhiều cột vẫn cần đối chiếu ảnh.

### Tự chọn vùng OCR cho trang hai cột

Trên hai trang scan EfficientNet và Batch Normalization, OCR đã giữ tọa độ từng ký tự ngay cả khi ghép chữ từ hai cột vào cùng một block. Nhánh upload dùng tọa độ đó để khôi phục thứ tự cột khi nhận diện được khoảng cách giữa chúng, và lưu hộp giới hạn từng đoạn vào index. Sau truy xuất, nhánh chọn vùng khớp từ khóa rõ nhất để gửi cả chữ và ảnh cùng vùng. Nếu đoạn mở đầu kết thúc bằng dấu hai chấm, giữ cả đoạn kề ngay dưới trong cùng cột, ví dụ phương trình theo sau định nghĩa. Khi không phân biệt được cột hoặc kết quả tìm vùng sát nhau, tiếp tục dùng thứ tự nhận dạng hoặc ảnh nguyên trang tương ứng. Index OCR đổi fingerprint và được cập nhật khi tải lại PDF.

| Kiểm qua upload, Qwen 3.5 4B | Kết quả sau tích hợp | Trang mở |
|---|---|---|
| EfficientNet, bản scan một trang | Giữ đúng 400M FLOPS | 1 |
| EfficientNet, PDF hỗn hợp | Tự chọn vùng và trả α = 1,2, β = 1,1, γ = 1,15. Prompt giảm từ 2.664 xuống 2.239 token | 2 |
| Batch Normalization, bản scan từ paper khác | Giữ hai ký hiệu γ và β, nêu rõ scale, shift và phương trình biến đổi | 1 |

App hiển thị ảnh vùng OCR và trích dẫn trang gốc trong cả ba ca. Parse gồm OCR mất 1,95–2,38 giây. Lấy mẫu trong ba lượt hỏi, RAM trống thấp nhất 2,79 GiB và GPU dùng cao nhất 3.687 MiB trên RTX 4050. Số liệu GPU là mức dùng toàn card tại các lần lấy mẫu. Các lần hỏi đều dùng model đã nạp, khoảng 1,07–3,70 giây theo thời gian Ollama. Lưu trước/sau, prompt, ảnh vùng và mẫu tài nguyên trong `data/benchmark/pipeline_repairs/scan_ocr/`.

Cách hỏi tiếng Việt về ba hệ số chưa khớp đủ từ với trang OCR tiếng Anh. Thử xếp riêng bằng embedding đa ngôn ngữ trên các đoạn của trang này đưa tiêu đề lên trên đoạn ba hệ số, nên giữ fallback ảnh nguyên trang cho ca đó. Các bảng scan nhiều tầng và bố cục có nhiều đoạn xuyên cột vẫn cần kiểm riêng.

### Tìm vùng scan tiếng Anh từ câu hỏi tiếng Việt

Với cùng chunk, ảnh và seed 45, EfficientNet trả đủ ba số bằng ảnh nguyên trang nhưng chỉ mở cả trang 2. Batch Normalization đưa đúng phương trình nhưng dẫn trang 3 dù bản scan kiểm thử chỉ có một trang. Ở bước chọn vùng, câu tiếng Việt chưa đủ từ khớp với đoạn OCR tiếng Anh. Dịch câu hỏi bằng Qwen local giúp tìm đúng vùng trong cả hai PDF. Lượt thử ban đầu còn chọn nhầm vùng cho câu hỏi thiên văn do hệ thống tính nhiều phần của tên `EfficientNet` là nhiều từ khớp.

Khi chưa tìm trực tiếp được vùng rõ cho câu có dấu tiếng Việt và OCR được cấu hình tiếng Anh, app thử dịch truy vấn qua Ollama trong một lượt ngắn. Vùng chọn phải khớp nhiều từ độc lập, trong đó tên model chỉ tính một lần. Nếu lượt dịch quá hạn, làm đổi số trong đề, hoặc vẫn chưa có vùng khớp rõ, app dùng nguồn nhìn được theo luồng thường. Lượt sinh cuối giữ câu hỏi tiếng Việt và bằng chứng trích từ PDF.

| Ca qua upload | Trước trên cùng gói nguồn, seed 45 | Sau qua UI |
|---|---|---|
| EfficientNet, ba hệ số | Đúng ba số, mở trang 2 nguyên trang, 2.796 token | Đúng từng hệ số, mở vùng trang 2, 2.318 token |
| Batch Normalization, hai tham số và phép biến đổi | Đúng phương trình, dẫn trang 3 ngoài nguồn, 2.029 token | Đúng phương trình, mở vùng trang 1, 1.308 token |
| EfficientNet, hỏi kính viễn vọng | Báo thiếu dữ kiện | Giữ ảnh nguyên trang và báo thiếu dữ kiện |
| EfficientNet, hỏi FLOPS bằng tiếng Anh | Trả đúng 400M trong lượt trước | Tìm vùng bằng truy vấn gốc, trả đúng 400M và dẫn trang 2 |

Phát lại cùng seed xác nhận hai vùng và trích dẫn trước khi chạy AppTest với cấu hình thật của app. Dịch truy vấn mất 0,83–1,50 giây trong ba ca AppTest có gọi dịch. Biên bản trong `data/benchmark/pipeline_repairs/scan_ocr/cross_language_*.json`. Phạm vi đo gồm hai PDF dùng tiếng Anh với truy vấn tiếng Việt có dấu. Bảng scan nhiều tầng và các ngôn ngữ khác vẫn cần kiểm riêng.

### Tách lỗi nhầm ma trận đường chéo và ma trận đối xứng

Phát lại `math-0127` với Qwen 4B seed 45, cùng danh sách chunk và trang ảnh của B0. Prompt đã có câu nguồn giới hạn W là ma trận đường chéo, nhưng model gọi W là ma trận đối xứng và trả 55 thay vì 10. Giữ nguyên các chunk, thay riêng ảnh trang 6 bằng ảnh vùng định nghĩa, rồi phát lại. Qwen gọi đúng hai dạng ma trận và trả **100 và 10**, dẫn trang 6. Khi thu cả chữ lẫn ảnh xuống cùng vùng, Qwen vẫn cho đúng hai số nhưng lẫn tên đối xứng với đường chéo. Vùng tác động đã xác định được trên ca này. Cần kiểm cách chọn vùng theo câu hỏi trên PDF khác trước khi tích hợp. Biên bản trong `data/benchmark/pipeline_repairs/matrix_parameter_counts/first_trace.json`.

### Đếm hệ số hiệu chuẩn từ định nghĩa trong paper

Thêm cách tính trực tiếp cho câu hỏi có số lớp nguyên dương và phạm vi chỉ đếm hệ số co giãn. Với matrix scaling, PDF phải có biến đổi tuyến tính trên logits, quy mô bậc hai theo số lớp và định nghĩa liên hệ tới W đường chéo của vector scaling. Vector scaling cũng có thể được xác định từ mô tả một hệ số cho mỗi lớp. Temperature scaling cần phát biểu về một hệ số chung. Nhánh đọc định nghĩa trong PDF, lấy vùng nguồn và dùng (K^2), (K) hoặc 1 tương ứng. Câu hỏi về cả bias hoặc mô tả W có ràng buộc đối xứng tiếp tục qua luồng hỏi đáp thường. Bật thử nhánh qua `DEEPRESEARCH_EXACT_CALCULATION=1`.

| Kiểm qua app | Trước | Sau |
|---|---|---|
| Upload PDF Guo và cộng sự, `math-0127`, 10 lớp | 100 và 55, trang 6 | **100 và 10**, mở vùng định nghĩa trang 6 |
| Catalog B → Corpus C, arXiv:1901.06852, 7 lớp | 1 và 7, dẫn trang kết quả 3 | **1 và 7**, mở vùng định nghĩa trang 2 |

Hai lượt dùng truy xuất thật với tùy chọn tính trực tiếp. Phần tìm định nghĩa và tính số mất khoảng 0,074–0,077 giây sau truy xuất và render ảnh ban đầu. Lượt hỏi cuối trả thẳng từ phép tính, nên ảnh vùng là bằng chứng để người dùng đối chiếu. Biên bản và ảnh mở từ UI nằm trong `data/benchmark/pipeline_repairs/matrix_parameter_counts/scaling_ui.json` và các ảnh cùng thư mục.

### Kiểm đọc ma trận số theo từng hàng

Thử thêm một ma trận số kiểm soát **6×5** có cả số âm và số 0, cùng mảng kích thước bộ lọc ba dòng in ở trang 14 của `1603.05027v3`. Dùng ảnh cùng vùng ở mức 3× cho Qwen 4B seed 45 và RapidLaTeXOCR 0.0.9. Text native giữ đủ 30 số của ma trận kiểm soát theo thứ tự đọc nhưng tách từng ô thành dòng riêng. Với mảng ResNet, text native còn giữ thứ tự ba dòng và có ký tự riêng cho dấu ngoặc.

| Vùng | Qwen | RapidLaTeXOCR |
|---|---|---|
| Ma trận 6×5 | Chỉ dẫn đầu làm model sinh mỗi ô thành một đối tượng, chạm giới hạn cả ở 160 và 220 token. Đổi riêng định dạng thành mảng lồng nhau, giữ giới hạn 160, trả đủ 30/30 số đúng vị trí với 122 token | Giữ đúng ba dòng đầu rồi đổi dấu hoặc giá trị và lặp dòng, tạo bảy dòng |
| Mảng ResNet | Đọc đủ ba cặp kích thước và số bộ lọc nhưng gộp sai số dòng ở cả hai cách hỏi | Giữ đúng ba cặp và thứ tự dòng, có dấu phân cột LaTeX không nhất quán |

Lượt Qwen định dạng gọn trên ma trận 6×5 mất 3,49 giây theo Ollama. RapidLaTeXOCR mất 9,75 giây ở ma trận 6×5 và 1,05 giây ở mảng ResNet sau khi nạp. RAM tiến trình đỉnh lấy mẫu của lượt chạy Rapid khoảng 309 MiB. VRAM toàn card khoảng 3.703 MiB trong phiên có Ollama đã nạp, chưa tách được phần GPU theo bộ đọc. Giữ OCR công thức chuyên dụng ở mức thử nghiệm. Các ảnh, bản chép chuẩn và trace nằm trong `data/benchmark/pipeline_repairs/matrix_parameter_counts/printed_matrix_*.json` và ảnh cùng thư mục.

### Đọc hàng, nhóm và tiêu đề cột trong bảng scan

Raster hóa trang nguồn của RoBERTa, ALBERT và Attentive CutMix thành ba PDF một trang để tái hiện OCR. Cắt riêng ảnh bảng, giữ nguyên chữ và seed 45, vẫn trả sai cặp SQuAD của RoBERTa và sai hàng đối chiếu ở ALBERT. Giữ vị trí từng từ OCR, kết hợp đường kẻ ngang và caption đánh số để xác định vùng bảng. Hai nhóm có cùng danh sách hàng được gắn lại nhãn từ cột bên trái theo đường phân cách. Nhánh upload áp dụng với bảng có đường kẻ và caption phía dưới, bật qua cấu hình OCR và `DEEPRESEARCH_TABLE_LAYOUT_EVIDENCE=1`.

| Câu hỏi trên bản scan | Trước | Sau qua app |
|---|---|---|
| RoBERTa, ID gốc `table-0014` | Toàn trang lấy nhầm điểm, cắt riêng ảnh lấy nhầm giá trị thứ nhất | 87,3 → 89,4, tăng 2,1 điểm |
| ALBERT, ID gốc `table-0097` | Nhầm nhóm hoặc nhầm hàng đối chiếu | E=128, 89M → 64M, Avg 81,6 → 81,7 |
| Attentive CutMix, ResNet-34 | 68,32% và 70,03%, chênh 1,71 điểm phần trăm | Giữ đúng kết quả |
| CutMix, EfficientNet-B7 | OCR toàn trang đọc 71,57%; bản ghép hàng đầu tiên lấy nhầm cột và trả 78,52% | 77,57%, đúng cột CutMix |

Đối chiếu tọa độ từ OCR toàn trang với các ô số trên PDF gốc cho kết quả 40/42 ở RoBERTa, 56/56 ở ALBERT và 47/48 ở CutMix. Hai lượt OCR vùng bảng ở 200 và 280 DPI cùng đọc 77,57 tại ô sai. Đọc lại từng tiêu đề trong cột có đường kẻ đứng khôi phục chuỗi Baseline, Mixup, CutMix và Attentive CutMix. Mọi lượt scan xác minh mở ảnh vùng và trang 1 của bản scan. PDF ALBERT có lớp chữ vẫn trả đúng và mở trang 7.

121/121 kiểm thử qua. Lưu bảng chữ, ảnh gốc, ánh xạ ô và AppTest trong `data/benchmark/pipeline_repairs/scan_tables/`. Bảng scan không kẻ, caption phía trên và bảng scan qua trang vẫn chưa được xác minh ở nhánh này. [Danh sách các câu dev đã sửa](../../data/BENCHMARK_DATASET_SUMMARY.md)

### Tìm định nghĩa tổng NLL và tính bằng xác suất trong đề

Với `math-0125`, lượt chạy bằng truy xuất hiện tại vẫn chỉ tìm trang 2 và 5. Qwen 4B seed 45 lặp lỗi B0, nhân thêm 0,8 và 0,25 vào hai log rồi dẫn trang 2. Phương trình (6) thực tế ở trang 3. Khi người dùng hỏi tổng NLL và cho xác suất của lớp đúng, nhánh `DEEPRESEARCH_EXACT_CALCULATION=1` tìm phát biểu định nghĩa và biểu thức tổng log âm trên PDF rồi tính. App trả **−ln(0,8) − ln(0,25) ≈ 1,60944 nats** và mở crop phương trình ở trang 3. Thử thêm bộ xác suất 0,1, 1 và 50% trên cùng paper được 2,99573 nats. Với paper arXiv:2003.10033 mô tả tối ưu NLL trung bình, nhánh tính tổng chuyển về luồng thường. Tính trực tiếp mất khoảng 0,10 giây ở lượt AppTest. Lưu biên bản app (`../data/benchmark/pipeline_repairs/summed_nll/app_receipt.json`) và cùng thư mục là ảnh phương trình.

### Chạy chung các bản sửa cùng ca đối chứng

Chạy lại 16 ID đã xác minh trước vòng NLL và 9 ca đối chứng bằng tải PDF, truy xuất và hàm trả lời của app. Bật đồng thời bảng, mã giả, bằng chứng công thức và tính trực tiếp. Qwen 3.5 4B seed 45, manifest ghi hash PDF và mã nguồn. **16/16** ca đã sửa trước đó giữ đúng ý chính và trích dẫn. Với 9 ca đối chứng, 8 phản hồi ngay trong lượt chính. Câu `table-0072` vẫn thiếu mức chênh 4,2 điểm phần trăm. `negative-0029` chạm sàn RAM 1 GiB ở lượt chính, chạy lại trả lời thiếu dữ kiện như mong đợi và vẫn thiếu trích dẫn. Không gộp hai ca đó vào số sửa được. Kết quả từng câu nằm trong lượt chạy chung (`../data/benchmark/pipeline_repairs/current_combined/20261214-193807/results.jsonl`) và lượt chạy lại hai ca (`../data/benchmark/pipeline_repairs/current_combined/20261214-194254/results.jsonl`).

### Hoàn tất chênh lệch bảng và gắn nguồn cho câu thiếu dữ kiện

Phát lại `table-0072` với bảng trang 11 và seed 45 xác nhận Qwen vẫn chỉ nêu chiều so sánh, kể cả khi thêm chỉ dẫn tính chênh lệch. Nhánh tính trực tiếp của bảng kiểm cả nhãn hàng và giá trị của hai tỷ lệ trước khi so sánh. App mở đúng vùng hai ô **63,4%** và **67,6%**, trả **chênh 4,2 điểm phần trăm**. Thử đối chứng nhãn tháng, mức shot, tỷ lệ sai, hàng mơ hồ và nguồn OCR. Câu thay đổi các chi tiết này tiếp tục dùng luồng thường khi không còn xác minh được hai ô.

Phát lại `negative-0029` với đoạn nguồn trang 7 cho thấy mô hình có thể tự nêu giấy phép không xuất hiện trong đoạn. Tìm trực tiếp đoạn dùng dữ liệu hoặc caption mô tả thành phần theo đúng tên dataset. Khi có một đoạn thích hợp và văn bản PDF không có dấu hiệu nêu điều khoản cấp phép, nhánh mô tả dữ liệu trả lời trong phạm vi đoạn đó và mở đúng nguồn. PDF có dấu hiệu nêu giấy phép tiếp tục dùng luồng hỏi đáp thường. `negative-0029` giữ kết luận thiếu dữ kiện và dẫn trang 7. `negative-0035` chuyển từ liệt kê tỷ lệ lấy mẫu sang trả lời rằng bảng MassiveText thiếu giấy phép cho từng tập con, dẫn trang 22.

Ba AppTest dùng truy xuất thật với các tùy chọn cải tiến bật cùng lúc. Các kết quả trực tiếp mất khoảng 0,15–0,42 giây tại bước trả lời. Bộ kiểm thử đạt 124/124. Biên bản, ảnh vùng và các lượt phát lại (`../data/benchmark/pipeline_repairs/comparison_and_citation/`)

### Tìm phép gán bị bỏ sót và giữ đúng số hạng cộng

Với `code-0060`, truy xuất gốc bỏ trang 3. Thay bộ tách Unicode trong phép thử thứ hạng đưa đoạn trên trang 3 lên hạng 2. Khi cấp đúng cả trang 3, Qwen vẫn lấy nhầm số hạng KL từ biểu thức tối ưu phía trên. Ảnh chỉ chứa dòng phép gán, chữ neo đến dấu cộng và yêu cầu chép đúng số hạng sau dấu cộng cho kết quả đủ cả hai dấu tổng và các trọng số.

Nhánh `DEEPRESEARCH_FORMULA_EVIDENCE=1` dò tên hàm trong PDF và yêu cầu một phép gán phù hợp duy nhất. Vùng ảnh đi theo tọa độ các phần của dòng công thức, gồm chỉ số nằm ngoài đường cơ sở. AppTest truy xuất thật với bốn tùy chọn bật cùng lúc trả **∑ₛ ρπᵢ(s) ∑ₐ π(a|s) Aπᵢ(s,a)** và mở công thức trang 3. Đối chứng `math-0064` và `code-0040` giữ đủ nội dung và trang. PDF tổng hợp kiểm trang ngoài danh sách truy xuất, ký hiệu khác, nhiều phép gán và cột sát bên. 125/125 kiểm thử qua. Lượt đối chiếu và AppTest (`../data/benchmark/pipeline_repairs/missing_gold_pages/`)

Phép thử cùng kỳ ghi nhận hai ca thiếu trang với nguyên nhân sau truy xuất khác nhau. Với `math-0140`, dịch truy vấn đưa đoạn đúng trang 5 lên đầu, nhưng khi gửi cả danh sách mới Qwen vẫn chọn trang 4. Gửi riêng đoạn đứng đầu, với hoặc không kèm ảnh, cho kết quả train error luôn bằng 0 và test error tiến tới 90%. Cần kiểm cách ưu tiên đoạn đúng trên câu đối chứng có nhiều trang trước khi đổi truy xuất hoặc đóng gói chung. Với `math-0062`, cấp đúng trang 2 giúp sửa trích dẫn nhưng Qwen vẫn chỉ nói đạo hàm xấp xỉ 0, thiếu giá trị khoảng 0,000335.

### Tính đạo hàm sigmoid và giữ đoạn giải thích gradient

B0 của `math-0062` thiếu trang 2 và làm tròn kết quả về 0. Giữ nguyên chữ, ảnh trang 2 và seed 45, khi tắt tính trực tiếp Qwen vẫn chỉ nói gần 0. Bật tính trực tiếp trả **0,000335238** cùng phần giải thích. Nhánh `DEEPRESEARCH_EXACT_CALCULATION=1` lấy điểm cần tính từ câu hỏi, xác minh định nghĩa sigmoid logistic trong PDF và dùng công thức tương đương với `exp(-abs(x))` để tránh triệt tiêu ở đuôi dương. Khi hỏi lý do, nhánh cần đoạn nêu độ dốc tiến về 0, gradient tiêu biến và học chậm trước khi trả lời. Nếu công thức dùng hệ số khác, ký hiệu mơ hồ hoặc PDF thiếu đoạn giải thích được hỏi, app chuyển sang luồng thường. Lượt tắt tính trực tiếp (`../data/benchmark/pipeline_repairs/sigmoid_derivative/fixed-evidence-False.json`). Lượt bật tính trực tiếp (`../data/benchmark/pipeline_repairs/sigmoid_derivative/fixed-evidence-True.json`).

Upload Batch Normalization dùng truy xuất thật. Các đoạn trả về thuộc trang 3, 4 và 7. App tự tìm trang 2 và trả **0,000335238** kèm lý do, đồng thời mở vùng công thức và đoạn giải thích. Bước trả lời tính trực tiếp mất 0,087 giây. Lượt upload lạnh mất khoảng 62,5 giây, trong đó 61,7 giây ở truy xuất và nạp encoder. Trên một paper khác qua Catalog B → Corpus C, app trả **0,00192302** tại −6,25 và mở đúng định nghĩa trang 21. Hai lượt ghi nhận 0 lần gọi sinh. Kiểm hồi quy tại 0, ±40, nguồn chỉ nhắc sigmoid, công thức biến thể và yêu cầu lý do khi PDF thiếu nguồn. Biên bản upload (`../data/benchmark/pipeline_repairs/sigmoid_derivative/upload-math-0062.json`). Biên bản Corpus (`../data/benchmark/pipeline_repairs/sigmoid_derivative/corpus-sigmoid.json`).

### Phục hồi ứng viên embedding và giữ trọn đoạn văn

Ở `math-0140`, `p0005-c001` đứng hạng 2 theo embedding của câu hỏi gốc và bị rơi khỏi kết quả gộp. Thử giữ lại đoạn này nhưng giữ cách cắt chữ cũ chỉ sửa được trang trích dẫn. Gói chữ dừng ở 1.347 ký tự, trước câu nêu test/generalization error tiến tới 90%. Thử giữ nguyên danh sách với truy vấn dịch và chỉ thay cách cắt đoạn cũng cho Qwen đọc được 90%. Bốn lượt đối chiếu cùng seed (`../data/benchmark/pipeline_repairs/prose_focus/math-0140-experiments.json`).

`DEEPRESEARCH_PROSE_EVIDENCE=1` dùng một chỗ của đoạn lân cận để giữ ứng viên embedding xếp cao nếu các kết quả chính là đoạn văn và ứng viên chứa một đoạn khớp câu hỏi. Khi phải cắt một chunk văn bản, app ưu tiên nguyên đoạn có nhiều từ khóa chung nhất và giữ các nguồn khác trong danh sách. Câu hỏi so sánh có đoạn được rút gọn được nhắc nêu đủ các giá trị và đơn vị nếu nguồn có ghi. Luồng hỏi dùng câu gốc, chỉ mục cũ và số lượng kết quả thường dùng.

Hai ca upload xác nhận kết quả. `math-0140` trả **train error luôn bằng 0, test/generalization error tiến tới 90%** và mở trang 5. `math-0139` giữ hai đoạn nguồn, trả **chuẩn L2 khoảng 220 → 390, test error 1,2% → 0,6%**, nêu kết luận về giới hạn của chuẩn nhỏ nhất và mở trang 9. Với `math-0139`, gói chữ đã có cả hai tỷ lệ sau khi sửa cắt đoạn. Lượt đầu model chỉ nêu giảm một nửa, nên bổ sung yêu cầu nêu hai giá trị cho câu so sánh. Số token đầu vào trong hai cặp AppTest giảm **2.621 → 2.518** và **2.937 → 2.502**. Đây là số đo từng lượt, chưa suy ra mức tăng tốc chung. Biên bản CIFAR10 (`../data/benchmark/pipeline_repairs/prose_focus/math-0140-app-on.json`). Biên bản MNIST (`../data/benchmark/pipeline_repairs/prose_focus/math-0139-app-on.json`).

Đối chứng `math-0134` giữ cách diễn giải khả năng khớp nhãn ngẫu nhiên và giá trị xấp xỉ 1. `math-0061` giữ nguyên tên hiện tượng và cùng trang 2 trước/sau. `code-0040` tiếp tục mở vùng mã giả và trả đúng hai vòng lặp. Kiểm tổng hợp giữ nguồn từ hai trang và thứ tự các kết quả chính, 129/129 kiểm thử qua. Phần thêm ứng viên mới đã kiểm trên upload. Việc xếp hạng của Corpus C chưa đổi. Chưa mở rộng phép đo sang bộ câu hỏi nhiều paper.

### Giữ định nghĩa ký hiệu và tính chất dùng để giải thích công thức

Ở `math-0138`, chữ thực gửi có công thức Hessian và câu nói nó độc lập với lựa chọn w. Qwen chép được biểu thức chính nhưng thiếu định nghĩa βᵢ và dùng tính suy biến thay cho quan hệ với w để giải thích. Giữ nguyên chữ và ảnh rồi chỉ đổi chỉ dẫn giúp thêm định nghĩa βᵢ, nhưng vẫn bỏ quan hệ với w. Dùng ảnh vùng công thức giúp đọc cả phân số và điểm đánh giá z = yᵢ. Khi gói vùng có câu trước, biểu thức, định nghĩa ký hiệu và câu nêu tính chất sau công thức, nêu rõ câu nguồn đó trong yêu cầu giúp Qwen trả đủ ba ý. Lượt gốc (`../data/benchmark/pipeline_repairs/formula_implications/math-0138-plain.json`). Lượt chỉ đổi chỉ dẫn (`../data/benchmark/pipeline_repairs/formula_implications/math-0138-full_with_instruction.json`). Lượt AppTest (`../data/benchmark/pipeline_repairs/formula_implications/math-0138-app-final.json`).

Ca `math-0069` trên Batch Normalization neo theo biểu thức `BN(Wu)` trong câu hỏi. Ảnh vùng rộng còn chứa đạo hàm theo trọng số nên Qwen lẫn kết luận về đầu ra với kết luận về gradient. Ảnh dừng ở phép đẳng thức được hỏi. App giữ hai giả thiết **a > 0 và bỏ qua epsilon**, trả **BN((aW)u) = BN(Wu)** và mở trang 5. B0 chạm sàn RAM. Lượt AppTest chạy chung đầu tiên cũng chạm sàn 1 GiB ở câu này, sau đó chạy lại riêng với cùng ngưỡng và mức RAM trống thấp nhất lấy mẫu là 4,16 GiB. Biên bản chạy riêng (`../data/benchmark/pipeline_repairs/formula_implications/math-0069-app-guarded.json`).

Nhánh thử nghiệm dùng `DEEPRESEARCH_FORMULA_EVIDENCE=1`. Nguồn được chọn trên các trang truy xuất dựa vào một đại lượng được gọi tên hoặc một biểu thức xuất hiện rõ ở vế trái của phép đẳng thức. Nếu không xác định được một vùng duy nhất, app dùng luồng thường. Có ảnh vùng và đối chiếu trước/sau cho hai PDF upload. Ở ca Hessian, prompt thu từ 2.718 còn 1.206 token trong hai lượt có cấu hình gói nguồn khác nhau.

Ở đối chứng `math-0137`, app có lượt đảo XXᵀ thành XᵀX dù phần trích chữ đã đúng. Giữ nguyên chữ và ảnh rồi chỉ đổi yêu cầu để chép dòng phương trình hiển thị trước khi giải thích. Ba seed phát lại giữ đúng thứ tự thừa số, phép thế và tên ma trận Gram. AppTest cuối mở vùng trang 9 và trả **XXᵀα = y**. Kiểm tổng hợp thêm trường hợp hai trang có vùng giống nhau, câu chỉ hỏi ý nghĩa và phương trình khác nằm kế bên. Đối chứng phát hiện lỗi (`../data/benchmark/pipeline_repairs/formula_implications/math-0137-control-app.json`). Đối chứng sau sửa (`../data/benchmark/pipeline_repairs/formula_implications/math-0137-control-final.json`).

### Giữ đủ các ràng buộc trong phát biểu được gọi theo số hiệu

Ở `math-0133`, văn bản gửi cho Qwen đã có cả `O(n+d)` trọng số. B0 chỉ nêu độ sâu và độ rộng. Thay riêng chỉ dẫn khi giữ nguyên toàn bộ nguồn vẫn thiếu số trọng số. Chỉ gửi phần chữ hoặc chữ kèm ảnh của Hệ quả 1 cũng còn thiếu. Khi giới hạn vùng vào đúng phát biểu và yêu cầu diễn đạt trọn các điều kiện cùng các giới hạn được nêu, ba lượt thử trả đủ. AppTest upload với `DEEPRESEARCH_FORMULA_EVIDENCE=1` trả **với mọi k ≥ 2, tồn tại mạng ReLU có độ sâu k, độ rộng O(n/k), O(n+d) trọng số, biểu diễn được mọi hàm trên mẫu n điểm trong d chiều**, và mở trang 14. Số token đầu vào của lượt đối chiếu ban đầu là 2.554, của lượt AppTest là 770. Lượt chỉ cắt vùng (`../data/benchmark/pipeline_repairs/math_statements/math-0133-crop_and_text.json`). Biên bản AppTest (`../data/benchmark/pipeline_repairs/math_statements/math-0133-app.json`).

App nhận diện thêm nhãn Hệ quả/Corollary, dùng số hiệu để lấy phát biểu trong PDF. Khi câu hỏi cần lập luận, vùng nguồn có thể gồm chứng minh ngay sau phát biểu trong cùng cột và dừng tại điểm kết thúc nhận diện được. Câu hỏi nhiều số hiệu và nguồn có các ứng viên trùng nhau dùng luồng thường. Chưa xác minh nhánh ghép chứng minh nhiều trang. Đối chứng qua Catalog B → Corpus C trên một paper độc lập trả đủ hai kết luận của Hệ quả 4.6 về nhóm T(ϕ) và mở đúng phát biểu trang 10. Biên bản Corpus (`../data/benchmark/pipeline_repairs/math_statements/corpus-corollary-app.json`).

Ở đối chứng `math-0132`, chỉ mở rộng vùng đến hết chứng minh vẫn có lượt đảo chiều chỉ số. Nhánh này lấy nguyên câu nguồn nêu tam giác dưới và `i < j` thì phần tử bằng 0 để giữ quan hệ ngay trong yêu cầu. AppTest sau sửa nêu đủ `Aᵢⱼ = max{xᵢ − bⱼ, 0}`, phần tử phía trên đường chéo bằng 0, đường chéo dương và lý do hạng đầy đủ, dẫn trang 13. Câu này đã đạt điểm B0 nên được dùng làm đối chứng. Kiểm lại `math-0131` vẫn đọc được cận tồn tại `2n+d` qua nhánh hiện có. Lượt phát hiện sai chiều (`../data/benchmark/pipeline_repairs/math_statements/math-0132-app.json`). Lượt xác minh sau sửa (`../data/benchmark/pipeline_repairs/math_statements/math-0132-proof-verified-app.json`).

### Tính độ lệch và xác suất từ định nghĩa hiệu chuẩn

Phát lại cùng câu hỏi và seed 45. Với `math-0124`, gói nguồn hiện hành chỉ cho đáp án dạng định nghĩa, còn vùng MCE trang 3 giúp Qwen xác định đúng 0,09 và nhóm thứ hai. Với `math-0128`, gói nguồn hiện hành trả xấp xỉ 0,88, còn crop trang 6 chỉ đọc lại công thức. Với `math-0129`, cấp đúng vùng định nghĩa trang 6 vẫn cho vectơ `[0,375, 0,1875, 0,1875]` có tổng 0,75. Hai ca xác suất còn lỗi ở bước tính dù đã xác minh được định nghĩa. Biên bản đối chiếu cùng nguồn (`../data/benchmark/pipeline_repairs/calibration_numeric/`).

Với `DEEPRESEARCH_EXACT_CALCULATION=1`, app kiểm định nghĩa trong PDF trước khi tính từ số liệu đề bài. MCE lấy độ lệch lớn nhất và giữ mọi nhóm đồng hạng. Temperature scaling chia logit cho T dương và trừ logit lớn nhất trước phép mũ để tránh tràn số. Chuẩn hóa one-versus-all chia điểm từng lớp cho tổng điểm. Nếu đề bài thiếu dữ kiện hoặc PDF chỉ nhắc tên phương pháp, app dùng luồng thường.

AppTest trên PDF upload trả đúng **0,09 ở nhóm 2**, **0,73105858 và giữ lớp dự đoán**, cùng **[0,50, 0,25, 0,25] và độ tin cậy 0,50**. Ba ca mở vùng công thức trang **3, 6 và 6** tương ứng. Bước tìm định nghĩa và tính mất khoảng 0,09–0,14 giây mỗi ca, với 0 token sinh. Kết quả này đo riêng bước trả lời. Biên bản MCE (`../data/benchmark/pipeline_repairs/calibration_numeric/math-0124-app.json`). Biên bản temperature scaling (`../data/benchmark/pipeline_repairs/calibration_numeric/math-0128-app.json`). Biên bản one-versus-all (`../data/benchmark/pipeline_repairs/calibration_numeric/math-0129-app.json`).

Đối chứng trên một paper khác đi qua Catalog B → Corpus C và đọc được công thức MCE bị tách thành hai block trên trang 13. App trả 0,08 ở cả nhóm 1 và 3. Kiểm thử giữ các nhóm đồng hạng, tránh tràn số với logit lớn, từ chối đầu vào có nhiệt độ không dương hoặc tổng điểm bằng 0, và giữ hành vi ECE. 134/134 kiểm thử qua. Biên bản Corpus (`../data/benchmark/pipeline_repairs/calibration_numeric/corpus-mce-app.json`).

### Tính thống kê lô và đếm tham số trong Batch Normalization

Phát lại hai câu với Qwen 4B và seed 45. Ở `math-0065`, gói truy xuất hiện hành cho phương sai `4/3`, còn khi chỉ đưa vùng Algorithm 1 trang 3 thì Qwen trả phương sai `4`. Phần mẫu số và phép thay số vẫn là lỗi dù đã đưa đúng vùng. Ở `math-0068`, gói nguồn rộng dẫn đến 9 cặp γ, β. Cắt riêng đoạn trang 5 giúp Qwen phân biệt một cặp trên toàn bộ bản đồ đặc trưng với 288 giá trị dùng để tính thống kê. Phát lại phương sai (`../data/benchmark/pipeline_repairs/batch_normalization_numeric/math-0065-fixed_source.json`). Phát lại cách đếm (`../data/benchmark/pipeline_repairs/batch_normalization_numeric/math-0068-fixed_source.json`).

Với `DEEPRESEARCH_EXACT_CALCULATION=1`, app xác minh phương sai dùng mẫu số m và epsilon nằm dưới căn trong thuật toán, sau đó tính từ các giá trị đề bài. Với tích chập, app kiểm hai phát biểu trong cùng đoạn nguồn về việc gom tất cả vị trí trong lô và học một cặp tham số trên mỗi bản đồ. AppTest upload trả **3, 8/3 và khoảng 1,224745** ở trang 3, cùng **288 giá trị và một cặp γ, β** ở trang 5. Hai lượt mở đúng vùng nguồn và chạy phép tính trực tiếp. Kiểm thử thêm lô hằng, epsilon dương, phương sai mẫu làm đối chứng, bản đồ chữ nhật và điều kiện mỗi vị trí dùng tham số riêng. Bản sửa đã được kiểm đầu cuối trên PDF gốc và kiểm logic trên PDF tổng hợp. Biên bản thống kê lô (`../data/benchmark/pipeline_repairs/batch_normalization_numeric/math-0065-app.json`). Biên bản bản đồ đặc trưng (`../data/benchmark/pipeline_repairs/batch_normalization_numeric/math-0068-app.json`).

### Tính điểm, kích thước và độ phức tạp của graph attention

Phát lại với Qwen 4B seed 45. Cấp vùng LeakyReLU trang 3 giúp câu `math-0093` chuyển từ cộng hệ số sang nhận ra phép nhân, nhưng kết quả vẫn sai dấu. Ở `math-0096`, cả gói truy xuất thường và gói trang 4 đều nhầm lấy trung bình với nối các head. `math-0097` từng chạm sàn RAM ở B0. Lượt phát lại có gói truy xuất hiện hành lập được hai số hạng và bỏ bước cộng. Lượt cấp riêng vùng trang 5 bỏ mất số hạng theo cạnh. Biên bản phát lại (`../data/benchmark/pipeline_repairs/attention_numeric/`).

App xác minh phép kích hoạt trước hàm mũ, hai quy tắc gộp head hoặc biểu thức cận trong PDF rồi mới tính từ toán hạng câu hỏi. Nếu câu hỏi quy hệ số LeakyReLU cho paper, app cần tìm giá trị đó trong nguồn. Với hệ số nêu rõ là giả định, app dùng số của đề bài và kiểm vị trí LeakyReLU trong công thức. Với `DEEPRESEARCH_EXACT_CALCULATION=1`, ba lượt upload cho **−0,4 ở trang 3**, **3 điểm khi lấy trung bình và 12 điểm khi nối ở trang 4**, và **152.000 trong biểu thức cận một head ở trang 5**. Đối chứng `math-0095` giữ đúng 15 đặc trưng. Các lượt này mở vùng công thức và không gọi sinh. Biên bản điểm attention (`../data/benchmark/pipeline_repairs/attention_numeric/math-0093-app.json`). Biên bản kích thước (`../data/benchmark/pipeline_repairs/attention_numeric/math-0096-app.json`). Biên bản độ phức tạp (`../data/benchmark/pipeline_repairs/attention_numeric/math-0097-app.json`).

Đối chứng Catalog B → Corpus C trên GraphFusionSBR mở công thức ở trang 18 và tính **−4 × 0,15 = −0,6** với hệ số giả định từ câu hỏi. Kiểm thử thêm đầu vào dương, nguồn dùng hệ số khác, tầng cuối dùng phép nối, đồ thị không có cạnh và cận có công thức khác. 141/141 kiểm thử qua. Biên bản Corpus (`../data/benchmark/pipeline_repairs/attention_numeric/corpus-leaky-attention-app.json`).

### Đối chiếu tỷ lệ khảo sát với phương pháp thu thập

Giữ Qwen 4B và seed 45 khi phát lại hai câu trên Bảng 4 của Latent Diffusion. Ở `negative-0025`, gói nguồn hiện hành đưa đến số **50 lượt trả lời** không có trong nguồn. Chỉ gửi bảng giúp model thừa nhận thiếu số lượng. Thêm đoạn E.3.6 trang 27 xác định được phương pháp chọn bắt buộc giữa hai ảnh. `table-0062` đọc đúng **70,6%** ở Task 2 ngay với đường đọc bảng hiện hành. Các lượt phát lại (`../data/benchmark/pipeline_repairs/study_protocol/`)

Với `DEEPRESEARCH_TABLE_LAYOUT_EVIDENCE=1`, khi câu hỏi yêu cầu số người hoặc số lượt, app theo số mục trong chú thích bảng và kiểm phương pháp có dẫn lại đúng bảng. Nếu đoạn phương pháp xác nhận cách chọn mà nguồn chưa ghi số lượng, app nêu giới hạn của bảng và đoạn đó. Khi tìm thấy số lượng, app đưa đoạn liên quan vào gói nguồn để Qwen trả lời. Nếu tham chiếu mơ hồ, app dùng đường đọc bảng hiện có.

AppTest PDF upload xác nhận câu thiếu dữ kiện mở đúng hai vùng trang **8 và 27**. Bước trả lời mất khoảng 0,34 giây và dùng 0 token sinh. Câu hỏi về tỷ lệ vẫn trả **70,6%** và mở bảng trang **8** với Qwen. Bản PDF tổng hợp có số lượt in ở một trang khác trả đúng **180 phiếu** và dẫn trang **3**. 144/144 kiểm thử qua, gồm PDF có ghi số lượt trong phương pháp và phương pháp dẫn sang bảng khác. Chưa kiểm trên một paper khảo sát độc lập qua Corpus C. Câu hỏi về số lượt (`../data/benchmark/pipeline_repairs/study_protocol/negative-0025-app.json`) · Câu hỏi về tỷ lệ (`../data/benchmark/pipeline_repairs/study_protocol/table-0062-app.json`) · Đối chứng có số lượt (`../data/benchmark/pipeline_repairs/study_protocol/synthetic-survey-count-v2-app.json`)

### Giữ hai dòng mã giả liên quan và câu mô tả thứ tự thực thi

Phát lại bốn câu node2vec với Qwen 4B và seed 45. Gói nguồn cũ có trang 5 nhưng đã cắt hai phép gán đầu của `LearnFeatures` ở `code-0039`. Cấp riêng đúng hai dòng cho kết quả đầy đủ. Ở `code-0044`, chữ cũ có lời gọi SGD nhưng model bỏ đối số và dòng trả về. Cấp đúng hai dòng giúp giữ lời gọi và đối số, còn diễn đạt dòng trả về vẫn thiếu tên biến ở lượt thử. Ở `code-0045`, gói cũ đảo thứ tự hai pha đầu. Ở `code-0046`, gói cũ bỏ cơ chế alias sampling và cận thời gian. Cấp riêng đúng câu mô tả cho hai câu cuối giữ được các dữ kiện cần hỏi. Prompt, ảnh và các lượt trước/sau (`../data/benchmark/pipeline_repairs/node2vec_phases/`)

Với `DEEPRESEARCH_PROCEDURE_EVIDENCE=1`, app dùng cấu trúc dòng để đọc hai phép gán liền nhau nếu phép thứ nhất dùng đúng cặp tham số và kết quả được phép thứ hai sử dụng. Với câu hỏi về lời gọi sau thu thập, app kiểm lời gọi dùng đúng tập đã tích lũy và giá trị được trả về. Câu hỏi thứ tự pha hoặc lý do tính trước dùng đoạn văn độc nhất khớp quan hệ được hỏi. Nếu câu hỏi nêu đồng thời tên thủ tục và thứ tự pha, app ưu tiên phát biểu ghi rõ thứ tự trong PDF.

AppTest xác minh **hai phép gán**, **lời gọi SGD đủ đối số và dòng `return f`**, **thứ tự tiền xử lý → mô phỏng random walk → tối ưu SGD**, và **alias sampling O(1)**. Cả bốn mở đúng vùng trang 5. Hai ca đọc mã giả dùng 0 token sinh. Đối chứng giữ cách trả lời về vòng lặp và khởi tạo walk. PDF tổng hợp khác tên biến và thuật toán xác nhận app chọn đúng cặp phép gán và phát biểu thứ tự. Câu hỏi thiếu quy tắc chọn bước đầu `negative-code-0012` vẫn còn suy diễn. Chưa xác minh nhánh mới qua Catalog B → Corpus C. Đối chứng trên PDF độc lập (`../data/benchmark/pipeline_repairs/node2vec_phases/independent-order-after-app.json`)

### Giữ đủ các thành phần loss và kiểm giới hạn thông tin của mã giả PPO

Phát lại cùng Qwen 4B, seed 45. App ban đầu nhận trang đúng nhưng `code-0101` chỉ nêu entropy bonus. Đoạn chữ tập trung giúp đọc thêm sai số value function. Việc giới hạn nguồn vào Algorithm 1, với hoặc không có ảnh, vẫn dẫn Qwen tới kết luận thiếu căn cứ ở hai câu về bootstrap và chuẩn hóa. Giữ nguyên đoạn chữ rồi yêu cầu chỉ nêu một quy tắc khi nguồn mô tả điều kiện và cách thực hiện giúp cả hai ca thừa nhận thiếu dữ kiện. Ở `code-0100`, nối định nghĩa với chú thích hình và yêu cầu nêu cả quan hệ tử/mẫu cùng ý nghĩa của điểm xuất phát giúp trả đủ ý. Gói nguồn và các lượt đối chiếu (`../data/benchmark/pipeline_repairs/ppo_ratio_and_loss/`)

Nhánh thử nghiệm dùng `DEEPRESEARCH_PROCEDURE_EVIDENCE=1`. App giữ phát biểu về loss dùng chung tham số. Khi câu hỏi yêu cầu chi tiết rollout, app định vị mã giả mang tên thuật toán, kiểm có bước tính advantage và tối ưu surrogate, rồi tìm thêm các đoạn có khả năng ghi đúng quy tắc được hỏi. Với tỷ lệ tại tham số cũ, hai vùng PDF tách riêng định nghĩa và chú thích hình để người dùng mở từng phần.

AppTest upload xác nhận `code-0100` trả **r = 1, tử và mẫu bằng nhau tại điểm bắt đầu tối ưu**, `code-0101` nêu **policy surrogate, sai số value function và entropy bonus tùy chọn**, và hai câu thiếu dữ kiện dẫn đúng Algorithm 1 trang 5. `code-0097` từng lỗi kỹ thuật ở B0 và đã chạy đúng tỷ lệ mới/cũ ngay khi phát lại đường hiện hành. Tổng số token prompt trên bốn ca sửa giảm từ **11.396 xuống 2.853** ở các lượt đã lưu. Một lượt `negative-code-0018` chạm sàn RAM 1 GiB. Lượt chạy riêng giữ cùng sàn, đạt RAM trống thấp nhất khoảng 2,55 GiB và trả đủ ý. PDF tổng hợp công bố cách chuẩn hóa và bootstrap ở hai trang khác nhau. App dùng đúng quy tắc và dẫn trang tương ứng. Chưa kiểm trên một paper actor–critic độc lập qua Corpus C. Đối chứng phạm vi chuẩn hóa (`../data/benchmark/pipeline_repairs/ppo_ratio_and_loss/known-normalization-after-app.json`) · Đối chứng bootstrap (`../data/benchmark/pipeline_repairs/ppo_ratio_and_loss/known-cutoff-after-app.json`)

### Khớp ô theo tọa độ trước khi tính chênh lệch bảng điểm

Phát lại bảy ca bảng còn lại với Qwen 4B seed 45. Bốn ca đã đúng bằng nhánh đọc bảng hiện hành. Ba ca còn sai có đủ ô trong chữ gửi cho model. `table-0013` lấy **94,0 và 94,6** từ cột SQuAD thay vì MNLI-m. `table-0099` đọc đúng **77,3 và 82,5** nhưng báo chênh 4,8. `table-0100` đọc số EM **77,1 và 76,3** khi câu hỏi cần F1. Phép thử tách các ô và gắn tên cột sửa được hai ca đầu. Ca cuối đã đọc đúng F1 khi đổi gói nguồn nhưng vẫn có lượt bỏ thay đổi của Avg, kể cả khi đưa sẵn hai phép trừ. Các lượt phát lại cùng đầu vào (`../data/benchmark/pipeline_repairs/table_cells_and_differences/`)

Với `DEEPRESEARCH_TABLE_LAYOUT_EVIDENCE=1` và `DEEPRESEARCH_EXACT_CALCULATION=1`, app khớp cột được gọi tên theo tọa độ chữ, rồi xác minh hai hàng qua tên mô hình hoặc mốc huấn luyện và điều kiện dữ liệu. Với cặp F1/EM, app cần đoạn trong PDF xác nhận thứ tự và mở đoạn đó cùng bảng. Phép trừ dùng số thập phân của ô gốc và nêu riêng từng chỉ số. Câu hỏi thiếu ô phù hợp hoặc khớp nhiều hàng dùng đường đọc bảng hiện hành.

Ba AppTest đã xác minh **MNLI-m tăng 0,9**, **RACE tăng 5,2 và MNLI giữ 87,8**, **F1 giảm 0,9 và Avg tăng 0,7** với các vùng trang **7, 8 và 8**. Ca F1 mở thêm đoạn quy ước F1/EM trang 7. Bước đọc và tính mất khoảng 0,17–0,27 giây, với 0 token sinh cho cả ba ca. Đối chứng `table-0014` giữ chênh lệch 2,1 ở trang 7. Bốn ca đã chạy đúng ở nhánh trước tiếp tục đúng khi bật bản sửa. AppTest PDF độc lập dùng thứ tự EM/F1 đảo lại và chọn đúng F1 ở vị trí thứ hai. Chưa xác minh nhánh mới qua Corpus C. Các biên bản AppTest (`../data/benchmark/pipeline_repairs/table_cells_and_differences/`)

### Kiểm số liệu trong hình, biểu đồ hiệu chuẩn và bảng có chú thích phía trên

Phát lại năm ca toán với Qwen 4B, seed 45. Ở `math-0070`, cấp riêng chữ vẫn chỉ cho phép chia; kèm ảnh giúp đọc ra 14,76. Ở `math-0122`, cấp chữ định nghĩa vẫn có lượt gọi nhầm “quá tự tin”, dù nhận ra accuracy cao hơn confidence. `math-0130` chạm sàn RAM 1 GiB ở lượt chung. Lượt riêng qua ngưỡng nhưng model tiếp tục trả lời về matrix scaling. Quan sát chuỗi trích xuất cho thấy bảng bị loại vì khoảng trắng căn cột làm chuỗi vượt giới hạn ký tự. Cấp lại bảng đọc được mức giảm tuyệt đối và tương đối. Ở `math-0136`, nhánh cũ lấy phần văn bản phía trên chú thích trong khi thân bảng nằm phía dưới. Cấp đúng thân bảng giúp đọc được hai giá trị. `math-0135` chỉ nói về giới hạn của uniform stability cho đến khi giữ cả câu định nghĩa và yêu cầu giải thích độ nhạy khi thay mẫu. Các lượt đối chiếu nguồn (`../data/benchmark/pipeline_repairs/remaining_math/`)

App xác minh số hiệu hình, tên hai hệ thống, ngưỡng chính xác và cùng lũy thừa 10 trước khi chia. Khi nguồn định nghĩa accuracy theo confidence và đường chéo chuẩn, app so sánh hai xác suất để xác định hướng lệch. Với bảng ECE, app giữ nội dung bằng cách thu phần khoảng trắng thừa, rồi xác minh hai giá trị nằm trong cùng dòng và ở đúng cột trước khi tính thay đổi tuyệt đối và tương đối. Nếu phía trên chú thích thiếu các hàng số thẳng cột, app kiểm vùng phía dưới và gửi ảnh đúng bảng khi tìm được. Với uniform stability, app gửi liền định nghĩa và giới hạn được nêu trong nguồn.

Năm AppTest upload mở đúng trang **7, 2, 6, 5, 13**. Kết quả lần lượt là **14,76 lần** từ số trong hình và **14 lần** trong lời tóm tắt của paper, **thiếu tự tin và nằm phía trên đường chéo y = x**, **giảm 15,27 điểm phần trăm và 92,38% tương đối**, giải thích đủ độ nhạy khi thay một mẫu cùng giới hạn với dữ liệu và nhãn, và **95,20% train / 0,11% test**. Ba ca tính trực tiếp dùng 0 token sinh. Bốn ca bảo vệ bảng MNLI-m, bảng nhiều nhóm ALBERT, bảng preference và cặp F1/EM giữ kết quả cùng nguồn. Chưa xác minh các nhánh toán mới qua Catalog B → Corpus C. Biên bản kiểm đầu cuối (`../data/benchmark/pipeline_repairs/remaining_math/`)

### Dẫn đúng đoạn phương pháp khi một trường chưa được công bố

Phát lại năm câu với Qwen 4B seed 45. Đưa riêng đúng đoạn đã sửa nội dung của ca seed và danh sách truy vấn, nhưng model gộp trang thành một khoảng hoặc bỏ nguồn của phần tiếp chú thích. Chỉ dẫn về trường cần kiểm giúp ca rò rỉ benchmark và phát thải dùng đúng dữ kiện. Ở node2vec, ngay cả khi đưa đoạn mô tả xác suất và mã giả, model vẫn có lượt suy sai rằng PDF đã xác định quy tắc riêng, hoặc trả kết luận mà thiếu trích dẫn. Gói nguồn và các lượt phát lại (`../data/benchmark/pipeline_repairs/remaining_absence/`)

Với `DEEPRESEARCH_PROCEDURE_EVIDENCE=1`, app nối các đoạn theo cặp đối tượng được nêu rõ trong PDF, như chú thích bảng với hai phạm vi lấy mẫu, hoặc lời dẫn chú thích với phần tiếp ở trang kế. App kiểm các đoạn có dấu hiệu cung cấp đúng trường được hỏi, rồi đưa cả phần đã công bố vào gói nguồn nếu tìm thấy. Khi các đoạn đã xác minh chỉ nêu bối cảnh, app trả lời trong phạm vi của các đoạn đó và mở vùng cụ thể để đối chiếu.

Năm AppTest PDF upload xác nhận **50k mẫu cho bảng và 5k mẫu cho hình, thiếu seed** ở trang **6, 26, 27**; **cảnh báo rò rỉ và thiếu số câu trùng** ở trang **10**; **phương pháp tạo 500.000 truy vấn, thiếu danh sách đầy đủ** ở trang **3 và 4**; **18 ngày trên 592 GPU V100, thiếu lượng CO₂e** ở trang **5**; và **khởi tạo walk cùng quy tắc áp dụng sau khi có cạnh trước đó, thiếu quy tắc riêng cho bước đầu** ở trang **4 và 5**. Cả năm dùng 0 token sinh. Hai AppTest PDF độc lập có công bố đúng trường trả **seed 51** và **340 kg CO₂e**, cùng trang nguồn tương ứng. Kiểm thử bổ sung cả trường hợp có số overlap, có nơi công bố danh sách và có quy tắc bước đầu. Đối chứng có seed (`../data/benchmark/pipeline_repairs/remaining_absence/explicit-seed-after-app.json`) · Đối chứng có lượng phát thải (`../data/benchmark/pipeline_repairs/remaining_absence/explicit-emissions-after-app.json`)

### Kiểm kết hợp trên Catalog B và Corpus C

Bật đồng thời bốn tùy chọn bảng, thủ tục, công thức và tính trực tiếp. AppTest tìm theo arXiv ID trong Catalog B, chọn từng PDF đã lập chỉ mục trong Corpus C và kiểm mọi đoạn truy xuất đều thuộc paper đã chọn. Ba lượt xác nhận **MCE 0,08 với hai nhóm đồng hạng** ở trang 13, **Hệ quả 4.6 về nhóm T(ϕ)** ở trang 10, và **điểm LeakyReLU −0,6 với hệ số giả định** ở trang 18. Giao diện hiển thị cả ảnh trang trích dẫn và vùng bằng chứng, các lượt giữ RAM trống thấp nhất từ 2,33 GiB. Năm file dữ liệu kiểm định giữ đúng SHA-256 đã chốt, trong đó có đủ 268 câu test frozen. Biên bản các lượt theo paper (`../data/benchmark/pipeline_repairs/integration_current/`)

## 6. Kết quả kiểm tích hợp

Đã đối chiếu đủ **62 ID** trong phiếu B0 với câu gốc, trang tham chiếu và biên bản trả lời. Có **36 ca B0 điểm 0** và **26 ca B0 điểm 0,5**. Mỗi ca đã được xác minh riêng sau đợt sửa tương ứng. 58 ca đúng ở B0 chưa được chấm lại đồng loạt trên cấu hình cuối. Kết quả vòng này phục vụ cải tiến từng lỗi. [Danh sách câu và biên bản](../../data/BENCHMARK_DATASET_SUMMARY.md)

| Phần | Kết quả đối chiếu |
|---|---|
| A. Công thức, mã giả và OCR | Đã thử RapidLaTeXOCR và Qwen trên cùng vùng phân số, căn, chỉ số trên, ma trận và văn bản thường. Ở 3 vùng công thức mức 3×, Qwen giữ đúng ký hiệu ở 3/3 vùng và RapidLaTeXOCR khớp trọn 1/3 vùng. Ca ma trận 6 × 5 cho thấy Qwen chép đúng 30/30 khi dùng định dạng gọn, còn OCR phụ lặp dòng và đổi ký hiệu. Lượt đo ma trận ghi Qwen 4,59 giây và 3.687 MiB VRAM toàn GPU. Lượt OCR CPU của cùng ảnh ghi 9,75 giây, RSS khoảng 0,30 GiB và 3.703 MiB VRAM toàn GPU khi Qwen còn resident. Giữ OCR công thức ở chế độ thử độc lập. Cách đọc glyph, vùng mã giả và OCR trang scan đã có kiểm thử riêng. Công thức và ảnh (`../data/benchmark/pipeline_repairs/formula_readers/`) · Ma trận và phép đo (`../data/benchmark/pipeline_repairs/matrix_parameter_counts/printed_matrix_readers.json`) |
| B. Bảng và bố cục | Đối chiếu trước hiệu chỉnh cục bộ ghi 143/146 ô số khớp trên 3 bảng scan. Hai ô lệch ở RoBERTa và một ô ở CutMix. Bốn bảng nối trang kiểm 8 ô đích theo hàng, cột và trang, gồm ô ở trang sau. Các bước sửa khác giữ nhãn nhóm, phân biệt ghi F1/EM, chú thích trên bảng và hình hoặc chú giải sát bảng. Lượt kiểm cuối mở được vùng đúng cho 87,3 và 89,4 trên cả PDF gốc và bản scan. Đối chiếu ô scan (`../data/benchmark/pipeline_repairs/scan_tables/numeric_cell_alignment.json`) · Đối chiếu bảng nối trang (`../data/benchmark/pipeline_repairs/continued_tables/cell-comparison.json`) |
| C. Truy xuất và đóng gói | Dấu vết CIFAR10 cho thấy đoạn cần dùng ở hạng 2 theo embedding và bị rơi ở danh sách gộp, sau đó được giữ lại cùng nguyên đoạn. Các phép thử khác ghi mất trang định nghĩa ECE, chú thích bảng nằm ngoài danh sách truy xuất và mất chữ khi chọn ảnh. Kiểm trực tiếp qua Catalog theo tiêu đề, arXiv ID có phiên bản và DOI đều nối đúng PDF local. Lượt hỏi toàn Corpus về Hệ quả 4.6 hiển thị `[Nguồn 3]` và ảnh đúng PDF trang 10. Thứ hạng và prompt CIFAR10 (`../data/benchmark/pipeline_repairs/prose_focus/math-0140-experiments.json`) · Catalog và nguồn toàn Corpus (`../data/benchmark/pipeline_repairs/integration_current/whole-corpus-app.json`) |
| D. Suy luận và trích dẫn | Phiếu đối chiếu phát biểu trước sửa ghi 8 được hỗ trợ đủ, 1 hỗ trợ một phần, 2 sai trang và 1 thiếu chứng cứ trong mẫu 12 phát biểu. Năm câu thiếu dữ kiện cuối kiểm 12 phát biểu, gồm dữ kiện đã công bố và giới hạn nêu theo vùng nguồn. Cả 12 được các vùng đã mở hỗ trợ trong phạm vi câu trả lời. Hai đối chứng có công bố seed và CO₂e trả giá trị cùng nguồn. Phiếu kiểm phát biểu trước sửa (`../data/benchmark/pipeline_repairs/evidence_sufficiency/manual_claim_audit.json`) · Phiếu thiếu dữ kiện sau sửa (`../data/benchmark/pipeline_repairs/remaining_absence/`) |
| E. Tài nguyên và phục hồi | Giữ sàn RAM 1 GiB. Đã đo giai đoạn E5, dựng ảnh và Ollama lạnh/ấm trên RTX 4050, gồm đỉnh VRAM lấy mẫu 3.687 MiB trong lượt trước. Hai request vượt context phục hồi thành 3.234 và 3.241 token. Lưu biên bản dừng và tiếp tục checkpoint cùng thông báo thiếu RAM trên app. Đo lạnh/ấm (`../data/benchmark/pipeline_repairs/resource_timing/cold-warm-v1.json`) · Thử ngưỡng RAM và tiếp tục (`../data/benchmark/pipeline_repairs/resource_timing/resume-20261214T171926/receipt.json`) · Thử lại vượt context (`../data/benchmark/pipeline_repairs/context_images/`) |

Chỉ mục RoBERTa đã lưu, chỉ mục lập mới và lần dùng lại đều có 29 chunk với cùng fingerprint và mã kiểm tra của `chunks.json`. Cả ba lượt trả tăng 2,1 điểm tại trang 7. Bản sao chỉ mục trong thư mục tạm có phiên bản parser giả lập cũ được lập lại, cho cùng kết quả. Bản scan RoBERTa lập mới qua OCR tiếng Anh, ghi nhận trang OCR và cho cùng đáp án ở trang 1. Lượt dùng lại giữ đúng hash chỉ mục và ảnh vùng. Thời gian lập chỉ mục mới lấy mẫu là 22,91 giây cho PDF chữ và 38,21 giây cho PDF scan. Kiểm tra dùng lại chỉ mục mới lần lượt 0,035 và 0,114 giây. Biên bản cache, chỉ mục và OCR (`../data/benchmark/pipeline_repairs/integration_current/`)

Lượt tích hợp phát hiện câu định nghĩa MCE/ECE trên toàn Corpus bỏ đoạn cần dùng. Đoạn đứng hạng 1 ở BM25 và hạng 9 sau gộp. Ở truy vấn mà đoạn này lọt vào top 5, phần được gửi dừng ở ký tự 1.604, trước định nghĩa và công thức. Với `DEEPRESEARCH_PROSE_EVIDENCE=1`, câu định nghĩa có thuật ngữ đầy đủ kèm viết tắt sẽ kiểm thêm ứng viên BM25 và giữ đoạn quanh định nghĩa. AppTest sau sửa nhận nguồn từ 5 paper, đưa đúng trang 13 vào gói bằng chứng, phân biệt MCE lấy độ lệch lớn nhất với ECE dùng trung bình có trọng số và mở đúng PDF được dẫn. Đối chiếu hash ảnh UI với ảnh dựng trực tiếp từ paper và trang nguồn. Chẩn đoán thứ hạng và phần bị cắt (`../data/benchmark/pipeline_repairs/integration_current/whole-corpus-source-diagnostic.json`) · AppTest MCE/ECE (`../data/benchmark/pipeline_repairs/integration_current/whole-corpus-calibration-after-app.json`)

Truy vấn kết hợp hai chủ đề độc lập trong một câu vẫn có thể lấy nguồn thiên về một chủ đề. Lượt hỏi SimCLR trên Corpus hiện có chưa tìm được nguồn đủ chi tiết và giao diện báo thiếu trích dẫn. Các biên bản này ghi giới hạn của lần thử toàn Corpus. Truy vấn hai chủ đề (`../data/benchmark/pipeline_repairs/integration_current/whole-corpus-multiple-app.json`) · Truy vấn SimCLR (`../data/benchmark/pipeline_repairs/integration_current/whole-corpus-contrastive-app.json`)

Vòng tích hợp đạt **168/168 kiểm thử**. Có thể quay về các nhánh trả lời trước bằng cách đặt cờ tương ứng về `0` rồi khởi động lại. Cấu hình OCR đi vào fingerprint của chỉ mục upload. Khi cần giữ nguyên bộ chỉ mục đang dùng, đặt `DEEPRESEARCH_DATA_DIR` sang thư mục khác trước khi thử OCR hoặc lập chỉ mục bằng cấu hình mới.
