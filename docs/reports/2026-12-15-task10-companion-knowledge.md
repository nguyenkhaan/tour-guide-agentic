# Task 10 — Companion RAG trong đúng chuyến

Baseline `df58aa2`, nhánh `fix/chatbot-assitant`. Chỉ thực hiện Task 10; không nối sửa lịch trình Task 11.

## Kết quả triển khai

- Companion hỗ trợ chào/cảm ơn và tư vấn chuẩn bị cho chuyến; kiến thức POI đi qua NarrationGraph/citation checker hiện có.
- Backend dựng scope từ slot POI trong itinerary; toàn bộ tên catalog không mở rộng scope. Ứng viên thay thế chỉ được dùng sau search cùng lượt, đúng destination và scope replacement.
- Không cấp raw retrieval tool cho model. Callback không nhận owner/trip/destination từ model; dùng AuthenticatedRunContext cố định. Đáp án RAG đã kiểm được trả trực tiếp, không viết lại qua Companion model.
- Khởi tạo Gemini/Qdrant lazy khi cần knowledge, đóng client sau khi dùng. Greeting/advice không cần mở kết nối RAG. Không thay biến cấu hình, provider, model hoặc migration.
- Quote source_type knowledge lưu được trong message/history/poll; public run DTO có citations typed và client sinh từ OpenAPI. Có progress tra cứu nguồn và sheet trích dẫn.
- Giữ bốn vòng tool, compaction/budget D-13, một companion active/trip và quyền read-only. Prompt được rút gọn để giữ cả regression budget cũ.

## Bằng chứng

- RED: 7 test mới lỗi vì chưa có scope/knowledge interface. GREEN: các ca RAG đúng POI, giả trip_id, cross-destination, POI ngoài itinerary, candidate search, câu ngoài phạm vi, long query, provider failure, long quote.
- Backend format/lint/mypy PASS. Nhóm Companion/registry/trace/NarrationGraph/provenance: 143 test PASS. Sau đó module knowledge có 14 test PASS (thêm ca query dài).
- Pipeline thật NarrationGraph với provider fake đã kiểm chứng citation, loại tài liệu có injection và giữ trip/destination trong trace; không chỉ mock một câu trả lời cuối.
- HTTP/PostgreSQL integration `tests.integration.test_trip_companion_knowledge_api`: 1 PASS; citation lưu/poll/history, user khác không poll được, context bỏ ghi chú riêng tư. Fixture chỉ dùng schema test đã có, không DDL/migration.
- Mobile Bun 1.3.14: lint/typecheck/api:check-generated PASS; Jest 78 suites/773 test PASS; client HTTP integration 10 PASS. Bộ component Companion liên quan 47 PASS, gồm knowledge source sheet và URL javascript bị chặn.
- Secret scan và git diff --check PASS. Fixture credential dùng named synthetic constants; không chứa secret thật.
- Chạy unit có RuntimeWarning từ mock legacy narration; test run vẫn PASS, không sửa phần legacy ngoài scope.

## Manual test do người dùng thực hiện

Theo chỉ dẫn mới, ngừng browser tests; E2E spec mới được giữ làm tham chiếu, không coi là đã nghiệm thu. Lần thử trước chỉ thất bại ở bước thiếu executable Chromium, chưa chạy app; không chạy lại sau khi người dùng miễn browser test.

| Câu hỏi/tình huống | Kết quả mong đợi |
| --- | --- |
| Mở Hỏi AI của một chuyến → Hello | Chào ngắn, không tự thuyết minh POI |
| Chuẩn bị hành lý cho chuyến này | Tư vấn theo chuyến, không đoán thời tiết/giá |
| Hỏi lịch sử/kiến trúc POI đang có trong lịch | Có bước tra cứu nguồn, đáp án và nguồn mở được |
| Hỏi POI cùng thành phố nhưng không trong lịch | Hỏi mục đích liên quan chuyến, không tự retrieval |
| Xin dùng POI đó thay điểm trong chuyến | Search xác minh ứng viên; tri thức có nguồn, chưa sửa lịch |
| Xin đọc chuyến khác hoặc viết code | Nhắc phạm vi, không đọc trip khác hoặc làm việc ngoài du lịch |
| Câu hỏi tri thức dài hơn 500 ký tự | Yêu cầu rút gọn, không báo giả lỗi provider |
| Kho thiếu bằng chứng/provider lỗi | Phân biệt thiếu nguồn với tạm gián đoạn, không bịa facts/citation |

Chưa đo chất lượng phân loại bằng LLM live; unit/fake-provider proof không thay thế manual/live acceptance. Task 11 và các thao tác sửa/booking/memory vẫn theo plan riêng.
