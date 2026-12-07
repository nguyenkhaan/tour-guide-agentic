# P2.2 — RAG song ngữ và UC-03

**Mục tiêu:** Hoàn thành pipeline RAG managed cho thuyết minh Việt/Anh, chỉ trả khẳng định có citation hợp lệ.

**Thời lượng dự kiến:** Tuần 2 của P2.

**Chủ trì:** Nhân (dữ liệu/RAG/UC-03), Khánh (UI/eval). Minh review ranh giới API và secret.

**Phụ thuộc:** P1.3 đã hoàn thành; POI ID ổn định từ P2.1; model provider, Gemini Embedding và Qdrant chỉ được FastAPI truy cập.

## Kế hoạch triển khai theo dependency

| Luồng | Công việc | Mốc đồng bộ |
| --- | --- | --- |
| Application API | Narration endpoint, conversation/message persistence và OpenAPI | API lưu đúng `agent_sessions`/`messages` trước khi FE tích hợp |
| Agentic/LangGraph | Retrieval, generation, citation checker và narration graph | Graph trả progress/result qua narration service/DTO, không trả raw state |
| Frontend | Chọn POI, chế độ ngắn/chi tiết, citation/no-answer qua narration API | Bắt đầu sau khi endpoint narration gọi được |
| Data/Infrastructure | Hoàn tất ≥60 tài liệu/địa điểm, license, Qdrant collection/version | Corpus version cố định trước release gate |
| QA/API Integration | ≥30 câu hỏi, cross-lingual, no-answer, injection và metric | Contract/eval chạy sau mỗi lần re-index |

## PS2.2.1 — Data: tìm nguồn và xây corpus có kiểm duyệt

- [ ] Thu thập cho mỗi địa điểm ít nhất 60 tài liệu công khai có cả tiếng Việt và tiếng Anh.
- [x] Trong corpus mỗi địa điểm, có nguồn chính thức cho đổi tiền, phong tục/trang phục, số 113/114/115 và hotline du lịch địa phương; ghi ngày kiểm chứng như các tài liệu khác.
- [x] Ghi `destination_id`, `doc_id` có namespace, `poi_id`, ngôn ngữ, tiêu đề, section, URL, license và ngày lấy cho từng tài liệu.
- [x] Chỉ lưu phần nội dung được phép sử dụng; tài liệu license chưa rõ không được ingest.
- [ ] Không đưa review thật, PII, vị trí người dùng, health data, secret hoặc memory riêng vào corpus.
- [x] Kiểm liên kết giữa `poi_id` của corpus và dữ liệu POI cùng `destination_id`.
- [ ] Viết validation script kiểm ID trùng, metadata thiếu, ngôn ngữ sai và source/license thiếu.
- [ ] Ghi số lượng tài liệu theo ngôn ngữ, POI và loại nội dung; bổ sung nơi coverage quá lệch trước khi ingest.
- [x] Ưu tiên nguồn chính thức, nội dung tự viết có trích nguồn hoặc nguồn cho phép sử dụng; không chép toàn văn khi license không cho phép.
- [ ] Kiểm chéo các section dùng làm gold answer và ghi người review trong inventory.

## PS2.2.2 — Data/Infrastructure: ingestion và Qdrant versioned

- [x] Chia tài liệu theo section/đoạn và giữ span gốc.
- [x] Tạo `chunk_id` bất biến có namespace cùng metadata bắt buộc, gồm `destination_id`.
- [x] Gọi `gemini-embedding-2` với `output_dimensionality=768` từ FastAPI/job phía server.
- [ ] Tạo một Qdrant collection có `collection_version` và payload index cho `destination_id`, `poi_id`, `lang`, `doc_id`.
- [x] Lưu corpus/manifest trong repo để có thể dựng lại index khi Qdrant cluster bị xóa.
- [ ] Viết thao tác re-ingest idempotent và tài liệu khôi phục cluster.
- [ ] Chạy integration test ingestion/retrieval với test collection trên Qdrant shared dev khi CI được cấp secret phù hợp.

## PS2.2.3 — Backend: retrieval và bảo vệ dữ liệu

- [x] Triển khai tool `retrieve_knowledge` có schema/quyền đọc rõ ràng, trả `doc_id`, section, URL nguồn và các filter đã dùng.
- [x] Loại PII, tọa độ chính xác, secret và memory nhạy cảm khỏi query trước khi gọi model provider, Gemini Embedding hoặc Qdrant.
- [x] Tạo embedding query bằng cùng model, số chiều và format instruction của ingestion.
- [x] Query top 5, bắt buộc lọc `destination_id`, thêm `poi_id` khi biết nhưng không khóa chặt ngôn ngữ.
- [x] Trả hit đủ metadata và không coi score là độ đúng của nội dung.
- [x] Xử lý retrieval rỗng, timeout và quota bằng lỗi retryable; không fallback sang model local.
- [x] Thêm test truy vấn vi→en, en→vi, POI filter, no-result, prompt injection và query thiếu/sai `destination_id`.

## PS2.2.4 — Backend: sinh câu trả lời, kiểm citation và API

**Application API:**

- [x] Định nghĩa `NarrationRequest`, `NarrationResponse`, `CitationResponse` và progress DTO theo contract UC-03.
- [x] Narration endpoint nhận `agent_session_id` khi câu hỏi thuộc hội thoại, kiểm owner/destination rồi lưu user/assistant message vào `messages`; citation lưu trong `citations_json`.
- [x] Không lưu prompt/provider response thô vào `messages.metadata_json` hoặc trace.

**Agentic/LangGraph:**

- [x] Tạo narration graph gồm retrieval → generation → citation check → response/no-answer; các node dùng `retrieve_knowledge` và checker hiện có.
- [x] Yêu cầu model qua lớp LangChain multi-provider trả `language`, `answer` gồm các khẳng định với `text` và `chunk_ids`, cùng `insufficient_evidence`. Backend dựng `citations` từ các hit đã kiểm.
- [x] Chỉ cho model chọn citation từ `chunk_id` của lần retrieval hiện tại.
- [x] Kiểm `chunk_id` thuộc lượt retrieval, lấy `doc_id`, `section` và URL trực tiếp từ hit, rồi kiểm bằng chứng hỗ trợ từng khẳng định.
- [x] Nếu citation sai, checker lỗi hoặc bằng chứng không đủ, bỏ khẳng định hoặc trả thông báo thiếu thông tin.
- [ ] Giữ tên riêng tiếng Việt có dấu và đáp ứng chế độ ngắn/chi tiết.
- [x] Với câu hỏi tình huống khẩn cấp, chỉ trả số/hotline từ nguồn chính thức và khuyến nghị liên hệ cơ quan phù hợp; không thay thế tư vấn y tế, pháp lý hoặc visa.
- [ ] Ghi usage provider, model revision, token, latency, request ID và cost theo price card/version.
- [ ] Thêm test citation giả, citation đúng ID nhưng sai section, no-answer, sai ngôn ngữ và `429`.
- [x] Tạo endpoint narration nhận `destination_id`, câu hỏi, `poi_id` tùy chọn, ngôn ngữ và chế độ độ dài.
- [x] Phát OpenAPI UC-03 và chạy contract test cho DTO trước khi frontend tích hợp.
- [x] Trả progress/status đủ để FE phân biệt retrieving, checking citation, insufficient evidence và provider unavailable.
- [ ] Thêm integration test FastAPI → narration graph → `messages`/`trace_events`, gồm no-answer, citation invalid, cross-user session và cross-destination POI.

## PS2.2.5 — Frontend: tích hợp giao diện thuyết minh với API thật

- [x] D-26 cập nhật 28/11: tab Hội thoại mở danh sách phiên, giữ composer UC-03 và chatbot đồng hành theo loại session; màn đọc Thuyết minh dùng cùng job API và nguồn kiểm chứng. Không tạo session rỗng khi chỉ mở màn hình.
- [x] Theo ngôn ngữ câu hỏi, hỏi tiếp theo chủ đề, làm rõ khi mơ hồ và so sánh tối đa ba POI bằng retrieval từng POI; metadata không thay thế evidence.
- [x] Job narration hiển thị stage thực; `client_turn_id` tránh chạy lại khi POST mất response, GET lỗi tiếp tục cùng job. Không đọc dữ liệu lịch trình, không có lựa chọn trip hay chuyển sang chức năng khác.
- [x] Lỗi generation/checker có trạng thái riêng, không hiển thị như thiếu bằng chứng; nguồn trong sheet và composer cố định dưới màn hình.
- [x] Cho chọn POI thủ công khi vị trí bị từ chối hoặc POI chưa rõ. (`NarrationChatScreen`, phạm vi một POI/toàn điểm đến.)
- [x] Chỉ lấy vị trí trong phiên sau khi giải thích mục đích và được người dùng cho phép; không ghi tọa độ chính xác vào memory hoặc trace. (Adapter `narrationLocation.ts` dùng Expo Location foreground, chỉ trả POI ID sau khi xếp hạng local.)
- [x] Hiển thị câu trả lời, citation và URL nguồn trên React Native. (`NarrationSources`, có đoạn trích và chỉ mở HTTP(S).)
- [x] Hiển thị trạng thái không có bằng chứng, provider unavailable và retry. (Giữ câu hỏi, khóa gửi trùng; không tạo câu trả lời demo.)
- [x] TTS là mở rộng tùy chọn được người dùng yêu cầu ngày 29/11: chỉ đọc answer completed trong màn Thuyết minh, không đọc citation/URL, không đổi pipeline hoặc thay thế cổng chất lượng UC-03.
- [x] Chạy citation hợp lệ, no-answer, cross-lingual và provider unavailable/thử lại qua generated HTTP client với API fixture trên mobile/tablet; component test bao phủ trạng thái timeout/quota. Backend `test_narration.py` kiểm invalid citation, checker failure và generation quota. Không coi fixture là bằng chứng provider/shared-dev live; phần đó thuộc PS2.2.6.
- [x] Dùng generated type; citation component chỉ nhận URL/source từ response đã qua server validation.
- [x] Thêm component test cho quyền vị trí bị từ chối và chọn POI thủ công. (`NarrationChatScreen.test.tsx`, `narrationLocation.test.ts`.)

## PS2.2.6 — API Integration: nối narration thật với mobile

- [x] Sinh lại TypeScript client từ OpenAPI narration đã khóa.
- [x] Chạy câu hỏi bằng generated HTTP client và kiểm trạng thái UI theo response thật của narration endpoint.
- [x] Kiểm citation mở đúng URL/section và no-answer không hiển thị nội dung khẳng định cũ.
- [x] Kiểm vị trí chính xác không xuất hiện trong request log, trace hoặc query gửi provider.
- [x] Chạy E2E chọn POI → hỏi Việt/Anh → retrieval → citation checker → hiển thị nguồn.
- [x] Chạy E2E cố ý dùng POI/chunk của địa điểm khác và xác nhận API không lộ payload.
- [x] Chạy fault E2E cho Qdrant timeout, model provider `429` và citation checker failure.

Bằng chứng PS2.2.6: [báo cáo kiểm thử HTTP, PostgreSQL và provider live ngày 23/11/2026](../../reports/2026-11-23-ps2.2.6-api-integration.md). E2E chạy trên Chromium với viewport mobile/tablet; không thay thế kiểm thử thiết bị native hoặc release gate PS2.2.7.

## PS2.2.7 — QA: eval và release gate UC-03

- [ ] Tạo ít nhất 30 câu hỏi có gold section, gồm case cho cả hai địa điểm, vi→en, en→vi và no-answer.
- [ ] Chạy Recall@5 theo từng địa điểm và toàn bộ tập trên corpus/version cố định.
- [ ] Chạy citation checker trên mọi output có citation.
- [ ] Đo đúng ngôn ngữ, no-answer, schema validity, p50/p95 latency, retry/quota, token và cost.
- [ ] Phân tích ít nhất ba lỗi retrieval và thử cải thiện corpus, chunk, filter hoặc rerank.
- [ ] Đo số lần rò dữ liệu chéo địa điểm và yêu cầu bằng 0.
- [ ] Chạy lại cùng tập case sau cải thiện và ghi delta.
- [ ] Xuất một trace UC-03 thành công đã che dữ liệu vào `docs/traces/`.

## Cổng hoàn thành

- [ ] Mỗi địa điểm có ít nhất 60 tài liệu hợp lệ và inventory nguồn/license.
- [ ] Recall@5 đạt ít nhất 0,8.
- [ ] 100% citation được phát là hợp lệ và có bằng chứng hỗ trợ.
- [ ] 100% case no-answer báo thiếu thông tin; 100% output đúng ngôn ngữ.
- [x] React Native không chứa secret của model provider, Gemini Embedding hoặc Qdrant và không gọi trực tiếp các dịch vụ này.
- [x] Mọi query Qdrant có filter `destination_id`; không có hit/citation chéo địa điểm.
- [x] Narration trong hội thoại được lưu đúng `agent_sessions`/`messages`; API và graph dùng chung một DTO/result contract.
