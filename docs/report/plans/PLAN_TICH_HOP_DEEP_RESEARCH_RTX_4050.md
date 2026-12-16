> Tài liệu lịch sử. Các đường dẫn dữ liệu cục bộ và lệnh thử nghiệm phản ánh thời điểm ghi chép. Xem [hồ sơ báo cáo](../README.md) để chọn số liệu.

# Plan tích hợp Deep Research trên RTX 4050

## Mục tiêu và thứ tự

1. Tích hợp Qwen 3.5 4B qua Ollama, giữ Qwen 3.5 2B cho chế độ nhẹ.
2. Nối Catalog B và Corpus C vào app, đồng thời giữ luồng upload PDF.
3. Đo chất lượng, tốc độ và tài nguyên từ đầu đến cuối trên máy 4050.

Hiện app Streamlit hỏi đáp trên một PDF, lưu dữ liệu upload theo SHA-256 và mặc định dùng 2B. Embedding E5 chạy CPU. Benchmark Phase 8 cho 4B điểm 0,531 và 2B điểm 0,353 trên 112 câu. Đây là căn cứ chọn model để thử trong app. Kết quả nghiệm thu dưới đây cần chạy riêng vì app có prompt, ngân sách đầu ra và cách truy xuất riêng.

## Giai đoạn 1 — Ollama và cấu hình model

- [x] Chụp baseline app với cấu hình 2B hiện tại. Ghi tag, digest, quantization, context, ngân sách đầu ra, phiên bản Ollama và GPU/CPU placement, kèm một lượt nguội và một lượt ấm.
- [x] Rà 'config.py', 'src/llm.py' và sidebar 'app.py'. Thêm hai preset 4B Q4_K_M và 2B Q8_0. 4B là mặc định khi xác nhận đủ điều kiện ở Giai đoạn 3. Giữ biến môi trường 'DEEPRESEARCH_MODEL' làm cấu hình khởi động và cho phép người dùng chọn trong phiên.
- [x] Kiểm tra endpoint và model đã cài trước khi gọi. Hiển thị lỗi Ollama chưa chạy, thiếu model, timeout hoặc thiếu bộ nhớ với cách xử lý tương ứng. Nếu 4B gặp lỗi, cho người dùng chọn 2B và thử lại, hiển thị rõ model cho từng câu trả lời.
- [x] Bắt đầu với context 4096. Ghi rõ quyết định về temperature, thinking và num_predict. So một nhóm câu dài để phát hiện cắt câu trước khi đổi ngân sách đầu ra. Chạy tuần tự để giảm cạnh tranh RAM/VRAM.
- [x] Ghi latency Ollama, thời gian nạp model, token và tình trạng cắt đầu ra nếu API cung cấp. Cập nhật README với cách chọn model, cấu hình và cách chạy offline.

**Nghiệm thu:** Hai preset tạo được câu trả lời có nguồn từ cùng một PDF. App báo đúng tag thực tế, vẫn hoạt động khi chọn lại 2B và hiển thị lỗi có thể xử lý khi Ollama dừng hoặc thiếu model.

## Giai đoạn 2 — Catalog B, Corpus C và upload PDF

- [x] Kiểm kê manifest, đường dẫn thực tế, schema, phiên bản và số lượng bản ghi của hai snapshot. Catalog B V1 có 100.884 record arXiv. Corpus C V1 có 2.000 PDF và 96.922 chunk theo README. Đo startup và dung lượng bản hiện tại trước khi chỉnh index.
- [x] Thêm đường dẫn cấu hình cho hai snapshot dưới data root. Mở SQLite ở chế độ chỉ đọc. Cho upload PDF hoạt động độc lập khi Catalog hoặc Corpus chưa được cấu hình, thiếu file, sai schema hoặc không có quyền đọc.
- [x] Tạo adapter Catalog dựa trên FTS5 title/abstract trong bản phát hành của 'src/catalog/release.py'. Hỗ trợ tìm theo tiêu đề/chủ đề và tra ID arXiv hoặc DOI nếu có. Hiện tên paper, tác giả, năm, ID và trạng thái có PDF local. Dùng query có tham số, giới hạn kết quả và xử lý chuỗi tìm kiếm rỗng.
- [x] Xác thực khóa nối từ Catalog sang Corpus trên mẫu có và không có PDF. Ưu tiên ID arXiv/DOI đã chuẩn hóa theo schema thực tế, giữ provenance phiên bản PDF. Ghi các ca nối mơ hồ hoặc không có corpus và tránh chọn paper chỉ vì trùng tiêu đề.
- [x] Dùng lại search trong 'src/corpus/index.py' và xem chi phí embedding query cũng như đọc vectors trên máy 4050. Trả evidence có paper ID, chunk ID, trang và text. Với hỏi theo paper, lọc theo paper trước khi xếp hạng, tránh lấy top-k toàn corpus rồi bỏ hết kết quả ngoài paper.
- [x] Nối UI theo hai đường. Đường Catalog đi từ tìm paper đến chọn paper có PDF local, hỏi và mở trang trích dẫn. Đường upload đi từ xác thực PDF đến parse, chunk, embed, index và hỏi. Thêm tìm chứng cứ toàn Corpus khi người dùng chọn phạm vi toàn bộ, kèm danh sách paper thật sự được dùng.
- [x] Dẫn nguồn theo cặp paper và số trang khi có nhiều paper. Kiểm tra citation thuộc evidence đã gửi và nút mở nguồn trỏ vào đúng PDF/trang. Với paper chỉ có metadata hoặc evidence thiếu, báo giới hạn và tránh trả lời như đã đọc full text.
- [x] Giữ index cache upload theo SHA-256 và kiểm tra lại tính tương thích khi parser hoặc embedding đổi. Kiểm tra PDF lỗi, index hỏng, PDF mất và upload trùng. Tách đường dẫn file phục vụ UI khỏi dữ liệu text mà model nhận.

**Nghiệm thu:** Tìm được paper có và không có bản local. Paper có bản local mở được đúng trang nguồn. Luồng upload PDF chạy từ đầu đến cuối và tái sử dụng index khi upload lại. Chọn phạm vi theo paper chỉ dùng chứng cứ của paper đó. App xử lý rõ ràng các trạng thái thiếu dữ liệu.

## Giai đoạn 3 — Chạy và đo trên RTX 4050

- [x] Chuẩn bị 16 ca nghiệm thu, mỗi nhóm Math, Code, Table và thiếu chứng cứ có 4 ca. Lấy ca đại diện từ cả upload và Corpus, lưu PDF/chunk/trang mong đợi. Thêm smoke cho tìm Catalog, paper chỉ metadata và lỗi Ollama. Dùng dữ liệu dev hoặc ca mới khi điều chỉnh app, giữ nguyên kết quả held-out Phase 8.
- [x] Chạy 4B và 2B trên cùng câu và cùng bằng chứng để so generation. Chạy thêm lượt end-to-end với cấu hình app để đo retrieval thực tế. Ghi số câu có evidence đúng trong top-k, điểm rubric 0/0,5/1, citation đúng trang và đúng nội dung, và số lần từ chối đúng hoặc từ chối sai.
- [x] Đo riêng thời gian parse, chunk, embed/index, catalog search, retrieval/rerank, Ollama và tổng thời gian UI. Chạy upload nguội và cache hit, model nguội và model ấm. Ghi p50/p95, số mẫu, peak RAM/VRAM, placement GPU/CPU, timeout, OOM, output rỗng và bị cắt. Gắn disk, RAM ban đầu, model digest và snapshot ID với mỗi lượt.
- [x] Lấy baseline trước khi đặt ngân sách thời gian UI và ghi ngưỡng trước lượt nghiệm thu chính. Với mẫu 16 câu, dùng p95 để tìm lượt chậm và kèm giá trị tối đa. Nếu gặp nghẽn, xử lý theo stage chậm nhất, đo lại cùng ca và giữ log trước/sau.
- [x] Chốt mặc định 4B nếu hoàn tất đủ 16 ca, không OOM/timeout, citation hiển thị mở đúng nguồn và chất lượng rubric ít nhất bằng 2B trong lượt kiểm tra này. Nếu chưa đạt, giữ 2B mặc định, ghi rõ điều kiện 4B chưa đạt và mở 4B như tùy chọn.
- [x] Cập nhật README và báo cáo nghiệm thu với lệnh chạy, cấu hình, snapshot, bảng đo và ca lỗi. Ghi công việc vào 'docs/AGENT_LOG.md'. PDF, index, raw logs và dataset lưu local.

**Bàn giao:** Cấu hình model và UI đã tích hợp, hướng dẫn chạy local, bộ ca nghiệm thu có thể chạy lại, bảng trước/sau cho 2B và 4B, kết luận chọn mặc định dựa trên kết quả máy 4050.

## Thứ tự bàn giao

| Mốc | Điều kiện trước khi chuyển |
|---|---|
| 1 | Hai model gọi được trên cùng PDF và có baseline tài nguyên |
| 2 | Catalog tìm đúng paper, Corpus trả đúng nguồn, upload còn chạy độc lập |
| 3 | Chạy xong bộ nghiệm thu, lưu kết quả và chốt mặc định |

## Kết quả đã xác minh

- Baseline 2B: 14,747 giây nguội và 1,067 giây ấm, trên một câu hỏi.
- V2: cả hai model 16/16. 4B đạt 0,563 so với 0,344 của 2B. 4B đã là mặc định.
- Trên cùng một bộ chứng cứ, 4B đạt 0,625, 2B đạt 0,469. Chi tiết và lệnh chạy lại trong [báo cáo RTX 4050](../history/RTX_4050_ACCEPTANCE.md).

- Edge smoke: Catalog 0.48 s; submit-to-answer 33.02 s; page 3 image loaded.

- Edge warm repeat: Catalog 0.14 s, submit-to-answer 3.92 s. Both regression budgets passed.

- Edge cold model: 18.72 s against 45 s budget. Warm repeat: 3.41 s against 15 s budget.
