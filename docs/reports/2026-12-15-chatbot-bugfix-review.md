# Rà soát và sửa lỗi ba chatbot — 15/12/2026

## Phạm vi và hiện trạng

Đã đọc thiết kế `docs/design.md`, kế hoạch ba chatbot và các guide backend/mobile. Giữ nguyên các thay đổi UI có sẵn trong AssistantChatScreen và stylesheet; không reset working tree, thay schema/provider/threshold, chỉnh `.env`, migration hoặc deploy.

## Phát hiện và sửa

| Vùng | Lỗi xác minh | Thay đổi |
| --- | --- | --- |
| Privacy dùng chung | Yêu cầu hành lý bắt đầu bằng “Tôi…” bị coi là private và thay bằng placeholder trước model | Nhận diện yêu cầu chuẩn bị/chưa chọn điểm đến; giữ kiểm tra health và identifiers trước phần này; test cả helper và service |
| Chat tổng, tri thức | Tool trả `hits`, extractor đọc `chunks`, mất URL/section và xuất JSON làm quote | Citation theo từng hit đúng destination, giữ nguồn; catalog giữ evidence theo field đã xác minh |
| Chat tổng, claim | Model answer không evidence hoặc evidence ID giả vẫn completed | Không công bố claim đó; dùng checker entailment chung với narration khi có nguồn; lỗi checker không bị biến thành câu trả lời thành công |
| Chat tổng, context | Đổi sang chuyến tìm được trong cùng lượt vẫn dùng history/tool facts của chuyến cũ | Xóa context hội thoại/tool evidence cũ khỏi bước model tiếp theo khi đổi selection |
| Chat tổng, quyền đọc | Decision xã giao có action find_trips vẫn được gọi service tìm chuyến | Guard deterministic trước finder, chỉ cho intent trip_qa/itinerary_update/clarification |
| Cả ba UI | Markdown hiện nguyên ký hiệu | Native renderer chung cho headings, emphasis, lists, quote, code, table; liên kết HTTP(S) không chứa credentials; không render HTML/ảnh model |
| Cả ba UI | Relayout làm thay đổi cờ theo dõi đáy; gửi tin khi đang xem lịch sử không luôn đưa về tin mới | Phân biệt thao tác kéo của người dùng với scroll do layout; Chat tổng có nút xuống cuối, Companion chủ động cuộn khi gửi và khi đang theo dõi tin mới |
| Hai trợ lý, polling | POST đã trả về thì ref phục hồi câu hỏi bị xóa trước khi polling lỗi | Giữ lượt gửi riêng đến khi có kết quả cuối; không ghi đè bản nháp mới |
| Chat tổng, phục hồi | Mở lại phiên chỉ tải 30 messages, không biết selection/active run | GET session state owner-bound, xác minh trip/destination/expiry; đọc state trước messages rồi nối polling, không replay POST; tải lịch sử cũ theo cursor |
| Chat tổng, archived | Recovery active có thể chặn việc xem lại hội thoại archived | Đọc status bằng API session hiện có trước; archived chỉ tải lịch sử, khóa composer và không resume run |
| Hai trợ lý, nguồn | Tool unavailable có thể được đóng gói thành nguồn | Không tạo citation từ trạng thái unavailable/no_evidence/not_found/out_of_window/invalid_data |
| Companion, resend | Placeholder private có nút gửi lại dù không còn nội dung gốc | Không gửi lại placeholder |
| Điều hướng | FAB riêng chồng lên tab Kế hoạch, Playwright trace ghi nhận pointer interception | Đưa icon nổi thành trang trí không bắt pointer bên trong cùng Pressable tab; giữ hình thức và vùng chạm |
| E2E | Helper login chờ form ngay từ startup dù app đã có onboarding | Đi qua nút đăng nhập trên onboarding trước khi điền form |

Cẩm nang đã được kiểm tra các đường xã giao/ngoài phạm vi, giữ chủ đề POI, provenance và không đọc memory/trip. Companion đã được kiểm tra RAG trong chuyến, POI khác destination, POI chưa liên quan chuyến và dữ liệu riêng tư. Không thay phạm vi của hai chatbot này.

## Kiểm chứng

- Regression backend cuối: **164 PASS**; có direct tests cho owner/destination isolation của session recovery, active-run recovery, câu hành lý xuyên service, đổi chuyến trong cùng lượt, nguồn RAG và checker từ chối/output sai.
- Backend format/lint/mypy: **PASS**, 477 Python files format check, 290 source files type check.
- Component tests tập trung: **43 PASS** trước vòng chạy toàn bộ; gồm Markdown, recovery/pagination, polling interruption và cuộn khi gửi từ lịch sử. Test archived được thêm và xác minh RED → GREEN riêng, sau đó toàn bộ 797 tests đều PASS.
- Secret scan và `git diff --check`: **PASS**.
- Mobile lint/typecheck/contract drift: **PASS**; OpenAPI và generated schema đã regenerate.
- Mobile HTTP integration: **10 PASS**, gồm auth/envelope của GET session recovery mới.
- Eval offline: **26/26 PASS** (`uc07-memory` 10/10, `safety-attacks` 16/16). Đây là evidence deterministic, không chứng minh chất lượng LLM live.
- Toàn bộ mobile cuối: **81 suites / 797 tests PASS**, gồm ca archived. Sau sửa typing mock của ca archived, lint/typecheck chạy lại PASS và ca archived chạy riêng PASS.
- E2E Companion: **6/6 PASS** trên Mobile và Tablet, gồm mở chat → nhập giọng nói → hỏi → polling → trả lời → stop/resend, nguồn RAG và lưu/decline/trip-only với consent. Ca memory được cập nhật từ dialog tự mở kiểu cũ sang row Lưu/Hủy theo D-29; vẫn kiểm không ghi private marker/constraint vào browser storage.
- CI toàn bộ **chưa xanh**: nhóm backend 1047 tests báo 6 failures + 5 errors. Một failure ở `test_many_matches_do_not_load_trip_detail` do guard quá chặt đã được sửa để giữ clarification → trip lookup; suite selection + graph chạy lại **16 PASS**. Các lỗi còn lại:
  - `test_qdrant`: test mặc định bị ảnh hưởng cấu hình `QDRANT_COLLECTION_NAME` từ môi trường; không đổi cấu hình người dùng.
  - Hai test restrictions đòi ít nhất 5 vùng active, thực tế trả 4. Không sửa dữ liệu cảnh báo/expiry để làm xanh test.
  - Hai test `test_mock_services_and_eval` lỗi ở fixture `companion-da-lat-knowledge-tool-denied-v2`; đã chạy lại hai test bằng **graph nguyên bản HEAD nạp riêng trong RAM**, cả hai vẫn fail. Đây là vấn đề adapter/fixture hiện có, không đổi gold hoặc threshold trong bản sửa.
  - Foundation gate UC-01 có 5 case runner subprocess trả lỗi; chưa nghiệm thu lại bộ legacy này. Không coi lỗi subprocess là evidence LLM live.

## Giới hạn

Tin cũ đã được lưu thành placeholder không còn nội dung gốc trong lịch sử bền vững để khôi phục nguyên văn. Người dùng cần gửi lại câu hỏi thường đã bị che; không suy đoán nội dung bị mất.

Chưa chạy LLM live hoặc DB integration trên schema chia sẻ. Không có thay đổi schema trong bản sửa này. Cần kiểm tra thêm trên Android/iOS thật cho keyboard/gesture/scroll; Chromium chỉ đại diện cho bản web.
