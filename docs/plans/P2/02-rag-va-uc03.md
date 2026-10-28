# P2.2 — RAG song ngữ và UC-03

**Mục tiêu:** Hoàn thành pipeline RAG managed cho thuyết minh Việt/Anh, chỉ trả khẳng định có citation hợp lệ.

**Thời lượng dự kiến:** Tuần 2 của P2.

**Chủ trì:** Nhân (dữ liệu/RAG/UC-03), Khánh (UI/eval). Minh review ranh giới API và secret.

**Phụ thuộc:** POI ID ổn định từ P2.1; Gemini/Qdrant chỉ được FastAPI truy cập.

## Kế hoạch chạy song song

| Luồng | Công việc | Mốc đồng bộ |
| --- | --- | --- |
| Backend | Ingestion, retrieval, generation, citation checker và endpoint | Khóa narration contract đầu tuần |
| Frontend | Chọn POI, chế độ ngắn/chi tiết, citation/no-answer bằng mock | Đổi sang HTTP adapter khi endpoint sẵn sàng |
| Data/Infrastructure | Hoàn tất ≥60 tài liệu, license, Qdrant collection/version | Corpus version cố định trước release gate |
| QA/API Integration | ≥30 câu hỏi, cross-lingual, no-answer, injection và metric | Contract/eval chạy sau mỗi lần re-index |

## Step 1 — Data: tìm nguồn và xây corpus có kiểm duyệt

- [ ] Thu thập ít nhất 60 tài liệu công khai có cả tiếng Việt và tiếng Anh.
- [ ] Ghi `doc_id`, `poi_id`, ngôn ngữ, tiêu đề, section, URL, license và ngày lấy cho từng tài liệu.
- [ ] Chỉ lưu phần nội dung được phép sử dụng; tài liệu license chưa rõ không được ingest.
- [ ] Không đưa review thật, PII, vị trí người dùng, health data, secret hoặc memory riêng vào corpus.
- [ ] Kiểm liên kết giữa `poi_id` của corpus và dữ liệu POI.
- [ ] Viết validation script kiểm ID trùng, metadata thiếu, ngôn ngữ sai và source/license thiếu.
- [ ] Ghi số lượng tài liệu theo ngôn ngữ, POI và loại nội dung; bổ sung nơi coverage quá lệch trước khi ingest.
- [ ] Ưu tiên nguồn chính thức, nội dung tự viết có trích nguồn hoặc nguồn cho phép sử dụng; không chép toàn văn khi license không cho phép.
- [ ] Kiểm chéo các section dùng làm gold answer và ghi người review trong inventory.

## Step 2 — Data/Infrastructure: ingestion và Qdrant versioned

- [ ] Chia tài liệu theo section/đoạn và giữ span gốc.
- [ ] Tạo `chunk_id` bất biến cùng metadata bắt buộc.
- [ ] Gọi `gemini-embedding-2` với `output_dimensionality=768` từ FastAPI/job phía server.
- [ ] Tạo Qdrant collection có `collection_version` và payload index cho `poi_id`, `lang`, `doc_id`.
- [ ] Lưu corpus/manifest trong repo để có thể dựng lại index khi Qdrant cluster bị xóa.
- [ ] Viết thao tác re-ingest idempotent và tài liệu khôi phục cluster.
- [ ] Thêm test bằng fake provider; integration test thật chỉ chạy khi secret CI phù hợp được cấp.

## Step 3 — Backend: retrieval và bảo vệ dữ liệu

- [ ] Loại PII, tọa độ chính xác, secret và memory nhạy cảm khỏi query trước khi gọi Gemini/Qdrant.
- [ ] Tạo embedding query bằng cùng model, số chiều và format instruction của ingestion.
- [ ] Query top 5, lọc `poi_id` khi biết nhưng không khóa chặt ngôn ngữ.
- [ ] Trả hit đủ metadata và không coi score là độ đúng của nội dung.
- [ ] Xử lý retrieval rỗng, timeout và quota bằng lỗi retryable; không fallback sang model local.
- [ ] Thêm test truy vấn vi→en, en→vi, POI filter, no-result và dữ liệu chứa prompt injection.

## Step 4 — Backend: sinh câu trả lời, kiểm citation và API

- [ ] Yêu cầu Gemini trả JSON gồm `language`, `answer`, `citations` và `insufficient_evidence`.
- [ ] Chỉ cho model chọn citation từ `chunk_id` của lần retrieval hiện tại.
- [ ] Kiểm `chunk_id`, `doc_id`, `section` và bằng chứng hỗ trợ từng khẳng định.
- [ ] Nếu citation sai, checker lỗi hoặc bằng chứng không đủ, bỏ khẳng định hoặc trả thông báo thiếu thông tin.
- [ ] Giữ tên riêng tiếng Việt có dấu và đáp ứng chế độ ngắn/chi tiết.
- [ ] Ghi usage provider, model revision, token, latency, request ID và cost theo price card/version.
- [ ] Thêm test citation giả, citation đúng ID nhưng sai section, no-answer, sai ngôn ngữ và `429`.
- [ ] Tạo endpoint narration nhận câu hỏi, `poi_id` tùy chọn, ngôn ngữ và chế độ độ dài.
- [ ] Trả progress/status đủ để FE phân biệt retrieving, checking citation, insufficient evidence và provider unavailable.

## Step 5 — Frontend: giao diện thuyết minh bằng mock trước

- [ ] Cho chọn POI thủ công khi vị trí bị từ chối hoặc POI chưa rõ.
- [ ] Chỉ xin quyền vị trí trong phiên sau khi giải thích mục đích.
- [ ] Không ghi tọa độ chính xác vào memory hoặc trace.
- [ ] Hiển thị câu trả lời, citation và URL nguồn trên React Native.
- [ ] Hiển thị trạng thái không có bằng chứng, provider unavailable và retry.
- [ ] Không làm TTS trong phạm vi bắt buộc; chỉ thêm sau khi cổng UC-03 đã đạt.
- [ ] Tạo mock response cho citation hợp lệ, no-answer, cross-lingual, invalid citation bị chặn, timeout và `429`.
- [ ] Dùng generated type; citation component chỉ nhận URL/source từ response đã qua server validation.
- [ ] Thêm component test cho quyền vị trí bị từ chối và chọn POI thủ công.

## Step 6 — API Integration: nối narration thật với mobile

- [ ] Sinh lại TypeScript client từ OpenAPI narration đã khóa.
- [ ] Chạy cùng câu hỏi bằng mock adapter và HTTP adapter, so sánh trạng thái UI.
- [ ] Kiểm citation mở đúng URL/section và no-answer không hiển thị nội dung khẳng định cũ.
- [ ] Kiểm vị trí chính xác không xuất hiện trong request log, trace hoặc query gửi provider.
- [ ] Chạy E2E chọn POI → hỏi Việt/Anh → retrieval → citation checker → hiển thị nguồn.
- [ ] Chạy fault E2E cho Qdrant timeout, Gemini `429` và citation checker failure.

## Step 7 — QA: eval và release gate UC-03

- [ ] Tạo ít nhất 30 câu hỏi có gold section, gồm vi→en, en→vi và no-answer.
- [ ] Chạy Recall@5 trên corpus/version cố định.
- [ ] Chạy citation checker trên mọi output có citation.
- [ ] Đo đúng ngôn ngữ, no-answer, schema validity, p50/p95 latency, retry/quota, token và cost.
- [ ] Phân tích ít nhất ba lỗi retrieval và thử cải thiện corpus, chunk, filter hoặc rerank.
- [ ] Chạy lại cùng tập case sau cải thiện và ghi delta.
- [ ] Xuất một trace UC-03 thành công đã che dữ liệu vào `docs/traces/`.

## Cổng hoàn thành

- [ ] Corpus có ít nhất 60 tài liệu hợp lệ và có inventory nguồn/license.
- [ ] Recall@5 đạt ít nhất 0,8.
- [ ] 100% citation được phát là hợp lệ và có bằng chứng hỗ trợ.
- [ ] 100% case no-answer báo thiếu thông tin; 100% output đúng ngôn ngữ.
- [ ] React Native không chứa Gemini/Qdrant secret và không gọi trực tiếp hai dịch vụ này.
