# Sửa đường hỏi thông tin địa điểm của Chat tổng — 15/12/2026

## Nguyên nhân đã tái hiện

Đây là bản sửa tiếp sau [rà soát UI/privacy](2026-12-15-chatbot-bugfix-review.md). Kiến trúc FastAPI + ba workflow riêng + pipeline RAG chung vẫn phù hợp thiết kế; implementation Chat tổng trước sửa chưa nối đầy đủ pipeline chung.

1. Payload model chỉ có tên tool, thiếu schema tham số. Lượt live hỏi Dinh II gọi `search_poi` với args không phải JSON object, bị chặn `invalid_data`, rồi biến thành NO_ANSWER.
2. Search POI chỉ là dữ liệu catalog vận hành, không phải nội dung corpus giới thiệu. Query có tên thành phố cũng mất kết quả vì yêu cầu mọi từ khóa xuất hiện trong tên/tag POI.
3. Cả câu trả lời bị kiểm như một claim, nên một phần không được hỗ trợ làm mất cả phần có nguồn. Không có nhánh khôi phục sang shared RAG khi model tự trả lời địa điểm mà chưa lấy nguồn.
4. Sau khi nối RAG thật, retrieval lấy được 5 hits nhưng generation bị cắt JSON với `finish_reason=length`. Người dùng đã cập nhật `AGENT_MAX_OUTPUT_TOKENS`, rồi đồng bộ `AGENT_CONTEXT_WINDOW_TOKENS` để prompt budget + output reserve hợp lệ theo D-13. Agent không chỉnh `.env`, provider hoặc model thay người dùng.

## Thay đổi code

- Thêm action nội bộ `answer_place` và node place_answer. Server dùng registry + resolver để xác minh POI, chuyển `PlaceQaGraph.answer` → `NarrationGraph` (retrieval → generation → kiểm từng claim).
- Nếu model kết thúc destination_facts mà chưa đi qua nhánh kiến thức phù hợp, code điều phối sang shared RAG trong giới hạn; không chỉ nhắc model bằng prompt. Kết quả đã kiểm từ RAG không bị viết lại/check toàn câu lần nữa.
- Schema tool lấy từ `StructuredTool.get_input_schema()` cho cả hai trợ lý. Không cấp thêm công cụ/quyền hoặc đưa owner/destination bind vào schema model.
- Resolver hỗ trợ tên ngắn có số/La Mã và tên phụ từ catalog; không gộp Dinh II với Dinh III. Search bỏ tên điểm đến đã bind khỏi query, không bỏ bộ lọc destination.
- Catalog unverified giá/giờ được server diễn đạt rõ, không cần citation giả. Lỗi tool/provider không bị che thành thiếu bằng chứng.
- Giữ statement được checker chấp nhận trong câu trả lời vận hành; bỏ statement không được hỗ trợ. Nhánh answer_place có guard scope và loop limit.
- Lưu POI references công khai đã xác minh trong metadata để giải câu hỏi tiếp. Không lấy câu trả lời model cũ làm evidence; bỏ NO_ANSWER cũ khỏi prompt.
- Trace phân biệt JSON bị cắt (`structured_output_truncated`) với parse/schema error khác; không lưu raw output.

Không có thay đổi HTTP DTO, storage schema, destination, retention, threshold hay provider. `answer_place` là contract nội bộ của model, không phải endpoint mới.

## Bằng chứng mới

[Báo cáo smoke live đã lọc](2026-12-15-assistant-place-rag-results.json). Cả ba lượt dùng cấu hình người dùng đã cập nhật, input công khai, AsyncSession không bind database và trace sink trong RAM; không tạo/chỉnh chuyến hay ghi DB.

| Câu hỏi | Kết quả live |
| --- | --- |
| Dinh II Đà Lạt có gì? | completed, 5 hits, generation/checker thành công, 3 citations, đúng POI 014 |
| Thế Dinh III Đà Lạt có gì? | completed, 5 hits, generation/checker thành công, 5 citations, đúng POI 003 |
| Dinh II có giá vé và giờ mở cửa như thế nào? | completed; báo riêng hai field chưa được xác minh; không dựng giá/giờ hoặc citation giả |

- Regression backend: **250 tests PASS**; format/lint/mypy PASS (290 source files).
- OpenAPI/generated drift check PASS; mobile HTTP integration **10 PASS**.
- RED → GREEN cho thiếu nhánh RAG, POI viết tắt, invalid args bị báo sai, query kèm thành phố, scope guard và diagnostic truncation. Có thêm tests schema thật không chứa identity và giữ claim đúng khi claim khác sai.
- Đây là smoke workflow live, không phải đánh giá đầy đủ chất lượng ba chatbot hoặc benchmark so sánh model. Hai câu giới thiệu được chạy ở hai phiên sạch; follow-up giữ POI qua lời chào có unit test riêng.
- CI tổng trước đó còn các lỗi cấu hình/data/legacy eval nêu trong báo cáo UI; không khẳng định full CI đã xanh hoặc tự thay gold/threshold để làm xanh.
