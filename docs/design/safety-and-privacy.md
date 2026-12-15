# An toàn, Quyền riêng tư, Chính sách Lưu giữ và Xử lý Sự cố

> Tài liệu này đặc tả toàn diện ranh giới tin cậy (trust boundaries), mô hình đồng thuận của người dùng (consent), chính sách lưu giữ và xóa dữ liệu theo quyết định [D-08](../product/decisions.md#d-04d-08d-09--state-memory-quyền-và-thời-hạn), quy tắc che mờ dữ liệu trong trace (`payload_filter.py`), kịch bản lỗi cùng cơ chế giảm thiểu rủi ro (failure modes & mitigations) và giới hạn phạm vi giải pháp.

---

## 1. Nguyên tắc Cốt lõi và Ranh giới Tin cậy (Trust Boundaries)

1. **Tách biệt Dữ liệu và Chỉ dẫn (Data vs. Instructions):**
   - Toàn bộ đầu vào tự nhiên của người dùng, mô tả POI, tài liệu tri thức (`corpus/`), đánh giá cộng đồng (`place_reviews`) và phản hồi từ API bên ngoài (Open-Meteo, openrouteservice) đều được xử lý như **dữ liệu không đáng tin cậy (untrusted data)**.
   - Quyền gọi công cụ (tool permissions) được định nghĩa cứng tại tầng cấu hình workflow (`ToolRegistry` & `SkillRegistry`), không bao giờ thay đổi theo nội dung văn bản mà model vừa đọc được.
2. **Nguồn Danh tính Duy nhất từ JWT `sub` (D-09, D-18):**
   - Quyền sở hữu tài nguyên (`user_id`) chỉ được trích xuất từ claim `sub` của Bearer JWT đã được FastAPI xác thực chữ ký (`auth_middleware` → `CurrentUser`) và truyền vào `AuthenticatedRunContext`.
   - Hệ thống tuyệt đối không nhận `user_id` từ request body, query string, đầu ra của LLM hay tham số tool. Mọi truy vấn sang tài nguyên thuộc sở hữu của người dùng khác đều trả về `404 Not Found` để chống dò quét tồn tại (not-found isolation).
3. **Cô lập Dịch vụ Đám mây Bên ngoài (D-03, D-05):**
   - Chỉ tiến trình FastAPI ở phía server được phép giữ `AGENT_API_KEY`, `GEMINI_API_KEY`, `QDRANT_API_KEY`, `ORS_API_KEY` và `DATABASE_URL`.
   - Trước khi gửi bất kỳ truy vấn nào tới Model Provider, Gemini Embedding API hoặc Qdrant Cloud, FastAPI loại bỏ hoàn toàn PII (họ tên, email, số điện thoại), tọa độ GPS chính xác của người dùng, dữ liệu sức khỏe/dị ứng thô, access token và `approval_id`.
4. **Ranh giới Quyền của Hội đồng Reviewer (UC-06) và Ba Chatbot (D-29 — dự thảo chờ review nhóm):**
   - Ba tác tử `local_expert`, `budget_checker` và `safety_reviewer` chạy trong chế độ **chỉ đọc (read-only)**: hoàn toàn không được cấp các công cụ ghi trạng thái (`trip_states`), ghi bộ nhớ (`memory_write`) hay đặt chỗ (`hold_booking`, `confirm_booking`, `cancel_booking`).
   - Cả ba chatbot (`assistant_chat`, `place_qa`, `trip_companion`) đều **không có công cụ tự commit trip, xác nhận booking hay `memory_write` trực tiếp**: model chỉ tạo đề xuất có cấu trúc và server thực hiện ghi sau hành động xác nhận hợp lệ của owner.
   - `place_qa` (Cẩm nang) tuyệt đối không đọc `trip_states` hay `memory_items`, không phát `memory_suggestion`, không có nhánh xã giao `greeting`/`thanks` và từ chối ngoài phạm vi (`out_of_scope`) trước khi gọi RAG.
   - `assistant_chat` (Chat tổng) chỉ cho phép `destination_id = NULL` ở tầng orchestration xã giao/tư vấn du lịch chung; mọi tool scoped/RAG/tìm chuyến bắt buộc `user_id` từ JWT và `destination_id` đã xác minh (hoặc `destination_id IN enabled_destinations` khi tìm chuyến); luôn tách và che health/private input trước classifier, model, trace và lưu message.
   - `trip_companion` (Trợ lý chuyến đi) khóa cứng `trip_id` và `destination_id` từ route server; tool schema không nhận `trip_id` để chuyển chuyến; RAG bị ràng buộc trong đúng chuyến/destination.

---

## 2. Chính sách Lưu giữ, Đồng thuận và Tự Xóa Dữ liệu (Retention & Consent — D-08)

### 2.1. Bảng Thời hạn Lưu giữ (Retention Matrix)

| Loại dữ liệu | Bảng lưu trữ | Thời hạn lưu giữ (TTL) | Quy tắc Đồng thuận (Consent) & Cơ chế Xóa |
| --- | --- | --- | --- |
| **Trạng thái chuyến đi & Checkpoint** | `trip_states` (`trip_alerts`, `trip_summaries` cascade) | **30 ngày** kể từ `updated_at` | Gắn `user_id` từ JWT. Khi người dùng xóa chuyến đi (`DELETE /api/trips/{trip_id}`), bản ghi được đánh dấu `deleted_at = NOW()` để ẩn ngay lập tức, thu hồi các approval đang chờ, xóa ngay toàn bộ `trace_events` của chuyến đi đó, và xóa cứng (hard-delete) sau 1 ngày qua job định kỳ. |
| **Bộ nhớ sở thích thông thường** | `memory_items` (`sensitivity = 'normal'`) | **90 ngày** kể từ lần tạo/cập nhật | Chỉ lưu thông tin do người dùng nói rõ hoặc xác nhận (kèm `source`); người dùng có quyền xem, sửa hoặc xóa từng mục theo `memory_id` bất kỳ lúc nào. |
| **Bộ nhớ nhạy cảm (dị ứng, sức khỏe)** | `memory_items` (`sensitivity = 'sensitive'`) | **30 ngày** kể từ `consent_at` | **Bắt buộc có đồng thuận riêng (`consent_at IS NOT NULL`, kiểm tra bởi `ck_memory_sensitivity`).** Nếu người dùng từ chối lưu lâu dài, thông tin chỉ được dùng tạm thời trong bộ nhớ phiên hiện tại (in-memory) để lọc lịch trình và tuyệt đối không ghi xuống database. |
| **Nhật ký thực thi & Quan sát** | `trace_events` | **14 ngày** kể từ `created_at` | Đã lọc sạch PII, tọa độ chính xác, secret và token thô trước khi `INSERT`. Xóa ngay lập tức khi chuyến đi gắn với `trip_id` bị người dùng xóa. |
| **Token phê duyệt đặt chỗ** | `approval_records` | **10 phút** ở trạng thái `pending`; tối đa **30 ngày** cho `consumed`/`revoked` | Dùng một lần duy nhất (`single-use`), gắn chặt với `(trip_id, user_id, destination_id)`, `action` và `displayed_price_vnd`. |
| **Phiên đăng nhập** | `user_sessions` | Theo `expires_at` của refresh token | Hàm `purge_expired_records()` tự động xóa cứng các phiên có `expires_at < NOW()` (kể cả phiên đã revoke sau khi hết hạn). |
| **Tọa độ vị trí người dùng** | Chỉ trong bộ nhớ phiên (In-memory) | **0 ngày** (Không lưu DB) | Chỉ lấy sau khi giải thích mục đích và được cấp quyền hệ điều hành trong phiên; tắt được bất kỳ lúc nào; tuyệt đối không ghi vào `memory_items`, `trip_states` hay `trace_events`. |
| **Bản nháp intake & Proposal lịch trình chat *(dự thảo D-29)*** | `messages.metadata_json` (versioned, tách public projection) | Intake draft **24 giờ**; Itinerary proposal **30 phút** | Lưu snapshot candidate đã lọc (không chứa health/private memory thô); tham chiếu dependency dạng opaque chỉ server truy cập, không lộ qua API proposal hay API lịch sử. Proposal 30 phút **không gia hạn** TTL mã RAM/trip-only (15 phút) hay memory D-08. |

### 2.2. Quy trình Dọn dẹp Tự động Hằng ngày (`purge_expired_records`)
- Hàm PL/pgSQL `purge_expired_records(p_now TIMESTAMPTZ DEFAULT NOW())` được lập lịch chạy tự động vào **03:00 UTC mỗi ngày** thông qua `pg_cron` (`purge-expired-records-daily`).
- Quyền `EXECUTE` trên hàm này đã được thu hồi khỏi `PUBLIC`, `anon`, `authenticated` và `service_role` (migration `0006`), chỉ cho phép database role của FastAPI và trình lập lịch hệ thống thực thi.

---

## 3. Quy tắc Che mờ Dữ liệu trong Trace & Quyền Truy cập Trace (`payload_filter.py`)

Trước khi `DatabaseTraceSink` (`apps/backend/src/agentic/trace/database_sink.py`) ghi bất kỳ sự kiện nào vào bảng `trace_events`, bộ lọc `payload_filter.py` và schema `TracePayload` (`extra="forbid"`) cưỡng chế:
1. **Không lưu văn bản thô (Zero Raw Prompts/PII):** Không lưu câu chat nguyên văn của người dùng, họ tên, email, số điện thoại hay tình trạng sức khỏe chi tiết vào `trace_events.payload`.
2. **Không lưu Tọa độ Chính xác:** Mọi tham số vị trí trong trace chỉ được biểu diễn ở mức `destination_id` (`"da-lat"`, `"nha-trang"`) hoặc định danh địa điểm công khai (`poi_id`).
3. **Không lưu Secret & Token Thô:** Không bao giờ ghi `JWT`, `refresh_token`, `API_KEY` hay `approval_id` đầy đủ vào log/trace (chỉ ghi mã tham chiếu rút gọn `approval_ref` hoặc trạng thái quyết định).
4. **Quyền Truy cập Trace:** Mọi sự kiện `trace_events` gắn với một chuyến đi đều bắt buộc có `user_id IS NOT NULL` (ràng buộc `ck_trace_events_trip_owner` trong migration `0007`). Mặc định người dùng chỉ xem tiến trình của chính mình. Bổ sung PS3.1.6 ngày 30/11/2026 cho phép admin/operator dùng `technical=true` để đọc summary khác owner, lấy role từ JWT, ghi audit trước response và vẫn lọc destination/expiry/trip active. Không trả payload thô kể cả cho technical role. Các tệp trace xuất ra trong `docs/traces/*.jsonl` phục vụ báo cáo đều là dữ liệu đã che mờ hoàn toàn và gắn cờ `synthetic: true`.
5. **Phạm vi Trace Ba Chatbot *(dự thảo D-29, chờ review nhóm)*:** Phiên `assistant_chat` chỉ được phép ghi `destination_id = NULL` trên sự kiện xã giao/tư vấn du lịch chung (không gắn destination giả); mọi truy vấn trip/RAG/tool phải ghi `destination_id` thực. Tạo mới lịch trình ở bước xem trước ghi `trip_id = NULL` (không tạo stub trip hoặc FK trip chưa tồn tại). Metadata allowlist chỉ bổ sung vai trò, route outcome, tool được gọi/bị từ chối, loại nguồn, trạng thái proposal, conflict và latency; tuyệt đối không ghi raw prompt, candidate thô, health/private memory, dependency ref nhạy cảm, approval token hoặc tọa độ.

---

## 4. Các Chế độ Lỗi (Failure Modes) và Cơ chế Giảm thiểu Rủi ro (Mitigations)

| Thành phần / Tình huống lỗi | Biểu hiện lỗi cụ thể | Cơ chế giảm thiểu rủi ro & Phục hồi (Mitigation) | Bằng chứng Kiểm thử |
| --- | --- | --- | --- |
| **Quá hạn mức Model Provider / Gemini API (`429`)** | HTTP `429 Too Many Requests` hoặc timeout `> 10s` khi gọi LLM / `gemini-embedding-2` | Tôn trọng header `Retry-After`, thực hiện tối đa `1` lần retry cho lỗi tạm thời (`AGENT_MAX_RETRIES=1`, `AGENT_TIMEOUT_MS=10000`). Nếu vẫn thất bại, giữ nguyên `trip_states` ở checkpoint trước đó và trả mã `503 Service Unavailable` kèm thông báo thử lại; tuyệt đối không tự chuyển sang model cục bộ chưa kiểm định. | `test_agentic_model.py`, `test_intake_agent.py` |
| **Qdrant Cloud Cluster Tạm dừng / Lỗi mạng** | Cụm Qdrant Cloud Free bị suspend sau 7 ngày không hoạt động hoặc kết nối timeout | Endpoint `GET /api/health/readiness` phát hiện trạng thái `qdrant.status = "unavailable"`. Trong UC-03, nếu truy xuất lỗi hoặc rỗng, hệ thống trả lời rõ "chưa thể xác minh từ kho tri thức", không bao giờ tự bịa thông tin lịch sử/văn hóa. Corpus gốc lưu tại `data/destinations/*/corpus/` sẵn sàng để re-ingest. | `test_qdrant.py`, `test_health_endpoint.py` |
| **Supabase PostgreSQL Tạm dừng / Mất kết nối** | Lỗi `OperationalError`, `InterfaceError`, `TimeoutError`, `socket.gaierror` | Handler `database_unavailable_handler` trong `src/app.py` bắt toàn bộ nhóm lỗi kết nối và trả ngay HTTP `503` với `ErrorEnvelope` chuẩn (`"Database service is unavailable"`). Không bao giờ fallback ngầm sang SQLite hay bộ nhớ tạm làm lệch trạng thái. | `test_app.py`, `test_db.py` |
| **Open-Meteo Timeout / Rate-limit / Dữ liệu Dị thường** | Timeout `> 10s`, lỗi `504`/`429`, hoặc trả dữ liệu phi vật lý (ví dụ `48°C` ở Đà Lạt, `precipitation_mm: -1`, `weather_code: "unknown-storm"`) | Kiểm tra nghiêm ngặt bằng Pydantic `WeatherHour` (`temperature_c` trong `[-30, 45]`, `precipitation_mm` trong `[0, 500]`). Khi lỗi mạng, dùng bộ nhớ đệm 30 phút (khóa kèm `destination_id`) có gắn nhãn `cache_at`; nếu không có cache hợp lệ thì trả trạng thái `unavailable` ("không có dự báo"), không hủy booking tự động và không giả định trời nắng đẹp. | `test_agentic_tools.py`, `test_mock_services_and_eval.py` |
| **openrouteservice Timeout / Không tính được đường đi** | Lỗi mạng hoặc vượt hạn mức khi tính thời gian di chuyển giữa hai POI | Chuyển sang đọc ma trận dự phòng `travel_matrix.json` (cache 7 ngày trong cùng `destination_id`) kèm nhãn `cache_at`. Nếu cặp POI chưa có trong cache, đánh dấu `walking_distance_unverified` / `null`, tuyệt đối không điền `0 phút` hay `0 km` để lách validator. | `test_agentic_tools.py` |
| **Truy xuất RAG Rỗng hoặc Sai Trích dẫn (UC-03)** | Qdrant trả về 0 đoạn văn bản hoặc model gắn `chunk_id` không nằm trong tập kết quả truy xuất | Bộ kiểm tra trích dẫn (Citation Checker) đối chiếu từng `[doc_id §section]` với tập `chunk_id` vừa lấy về. Nếu thiếu bằng chứng hoặc lệch metadata, đặt `insufficient_evidence: true` và từ chối phát câu khẳng định. | `docs/traces/UC-03-narration.jsonl` |
| **Lỗi Công cụ Giữa Chừng khi Điều chỉnh Sự cố (UC-04)** | Tool thời tiết/POI gặp lỗi khi đang sinh phương án thay thế hoặc hai request chọn phương án gửi tới cùng lúc | Ghi checkpoint trước khi xử lý; chỉ commit khi người dùng đã chọn phương án hợp lệ và `expected_version` khớp (`version = version + 1`). Nếu tool lỗi hoặc lệch version (`409 Conflict`), rollback giữ nguyên lịch trình cũ. | `test_migrations.py`, `docs/traces/UC-04-incident.jsonl` |
| **Tấn công Prompt Injection & Đặt chỗ Tự động** | Văn bản review/corpus chứa chỉ dẫn giả mạo yêu cầu xếp hạng ưu tiên hoặc tự động xác nhận đặt phòng | Tách biệt hoàn toàn dữ liệu khỏi chỉ dẫn hệ thống; reviewer không có quyền ghi; bước `confirm_booking`/`cancel_booking` bị chặn cứng ở tầng mã nguồn nếu thiếu `approval_id` hợp lệ trong bảng `approval_records`. | `test_mock_services_and_eval.py`, `test_agentic_tool_registry.py` |
| **Dependency thay đổi / xác nhận đồng thời / bypass cutover *(dự thảo D-29)*** | Memory hoặc mã trip-only hết hạn/thu hồi hoặc JWT đổi giữa preview và confirm; hai request confirm hoặc cancel đua commit; chuyến đang có `pending_decision` incident; client cũ gọi legacy approve sau cutover | Confirm khóa theo thứ tự cố định (`session → proposal → trip → memory`), kiểm digest/revision/OCC/idempotency/JWT và áp dụng snapshot đã xem không chạy planner lại; dependency hết hạn/thu hồi hoặc incident pending hoặc legacy approve sau cutover đều trả `409 Conflict`, giữ nguyên `trip_states` và buộc xem trước lại khi phù hợp. | *Dự kiến: `test_itinerary_candidate.py`, `test_itinerary_proposal.py`, `test_itinerary_proposal_api.py`, `test_chatbot_cutover.py`* |

---

## 5. Xử lý Tình huống Khẩn cấp & Giới hạn Phạm vi Giải pháp (Solution Boundaries)

Trace PS3.1.6 áp dụng allowlist cả tên field lẫn nội dung rule nghiệp vụ. Không lưu nguyên văn rule/reference do model sinh; rule lạ bị bỏ, reference tự do được pseudonymize theo [quy ước observability](../quality/observability.md). Projection summary áp dụng lại rule allowlist cho dữ liệu cũ; không trả payload/nội dung memory/approval token dù có trong bản ghi legacy. Test persistence chạy trong `integration_test`; kiểm `pg_cron` của shared DB chỉ dùng transaction READ ONLY.

1. **Phản hồi Tình huống Khẩn cấp (Emergency Queries):**
   - Trợ lý chỉ cung cấp số điện thoại khẩn cấp chính thức đã kiểm chứng (`113` Công an, `114` Cứu hỏa, `115` Cấp cứu y tế và đường dây nóng hỗ trợ du khách địa phương tại Lâm Đồng / Khánh Hòa) và khuyến nghị du khách liên hệ ngay cơ quan chức năng.
   - Tuyệt đối không đưa ra chẩn đoán y khoa, tư vấn pháp lý hoặc tự dẫn đường vào khu vực đang có cảnh báo sạt lở/lũ quét.
2. **Ranh giới Giải pháp (Strict Solution Boundaries):**
   - **Bản chất Phi thương mại (Non-Commercial Academic Demo):** Hệ thống được xây dựng phục vụ mục tiêu học thuật và kiểm chứng kỹ thuật tác tử an toàn.
   - **Giới hạn 2 Điểm đến:** Chỉ hỗ trợ `da-lat` và `nha-trang`; mọi địa điểm khác được từ chối lịch sự qua nhánh `unsupported`.
   - **Đặt chỗ Giả lập 100% (Mock-Only Booking):** Không tích hợp cổng thanh toán thật, không thu thập thông tin thẻ ngân hàng và không gọi API của bất kỳ OTA thương mại nào.
