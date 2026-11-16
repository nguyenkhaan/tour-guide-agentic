# Thiết kế đồng bộ dữ liệu, RAG, vòng đời lịch trình và UC-04

**Ngày:** 14/11/2026

**Trạng thái:** Đã duyệt; bổ sung yêu cầu làm rõ hồ sơ ngày 14/11/2026

**Phạm vi:** Đà Lạt và Nha Trang; backend FastAPI/LangGraph; mobile Expo/React Native
**Tài liệu nguồn:** `docs/product/decisions.md`, `docs/product/spec.md`, `docs/design/data-and-sources.md`, `docs/design/rag.md`, `docs/design/contracts.md`, `docs/design/database.md`, `docs/use-cases/UC-02-itinerary.md`, `docs/use-cases/UC-04-incident.md`, `docs/plans/chuc_nang_con_thieu_14-11-2026.md`

## 1. Mục đích

Đưa bộ POI và corpus mới vào toàn bộ luồng sản phẩm mà không tạo một nhánh ứng dụng song song. Người dùng hoàn thiện hồ sơ, tạo lịch trình từ dữ liệu mới, xem và chỉnh lịch, xác nhận lưu, mở lại lịch đã lưu, đánh dấu hoạt động hoàn thành, báo sự cố và chỉ áp dụng phương án điều chỉnh sau khi xác nhận.

Công việc được chia thành bốn feature dọc. Mỗi feature hoàn thành contract backend, persistence, generated client, UI theo theme hiện có và test của chính hành vi đó trước khi chuyển feature tiếp theo.

## 2. Mục tiêu

1. Xác minh POI/corpus mới, đồng bộ phiên bản dữ liệu và ma trận di chuyển mà không bịa hoặc tự sửa dữ kiện nguồn.
2. Tạo collection Qdrant version mới từ toàn bộ corpus hợp lệ, kiểm tra truy xuất theo `destination_id`/`poi_id`, rồi chuyển backend sang collection mới có khả năng rollback.
3. Hoàn thiện luồng hồ sơ → hỏi lại dữ kiện còn thiếu → lập lịch → xem → xác nhận lưu → mở lại.
4. Cho phép chỉnh ghi chú, POI hoặc thời gian của slot; mọi thay đổi ảnh hưởng lịch phải qua validator, còn yêu cầu tối ưu lại mới gọi planner/reviewer.
5. Hoàn thiện UC-04: đánh dấu slot hoàn thành, báo sự cố, tạo 1–3 phương án cùng địa điểm, tạm dừng chờ người dùng, xác nhận/từ chối, OCC, checkpoint, compaction và resume chính xác.
6. Hiển thị cảnh báo và bản tóm tắt chuyến đi bằng API hiện có, bổ sung phần tạo dữ liệu và mobile integration còn thiếu.
7. Giữ thay đổi nhỏ nhất có thể và tái dùng `TripState`, `TripService`, planner, validator, checkpoint, compaction, generated OpenAPI client và theme mobile hiện có.

## 3. Không thuộc phạm vi

- Không triển khai booking giả lập, hold, approval, confirm/cancel hoặc màn hình booking trong đợt này.
- Không triển khai thanh toán, OTA thật, dẫn đường từng bước, địa điểm ngoài `da-lat` và `nha-trang`.
- Không làm lại navigation, design system, bản đồ, authentication, reviewer UC-06 hoặc memory UC-07 ngoài phần được tái dùng bởi lập lịch/UC-04.
- Không thêm microservice, repository/domain layer hoặc dependency mới nếu thư viện hiện tại đáp ứng được.
- Không sửa các migration đã áp dụng và không tạo lại bảng đang tồn tại.

Nếu state cũ chứa booking đã xác nhận, incident workflow phải coi slot liên quan là bất biến. Vì booking bị loại khỏi phạm vi, phương án cần thay đổi booking không được áp dụng; backend loại phương án đó hoặc trả trạng thái không có phương án an toàn.

## 4. Hiện trạng đã xác minh

- `data/destinations/{da-lat,nha-trang}/pois.yaml` đang có thay đổi chưa commit; corpus mới nằm trong commit `75b6836`.
- `scripts/validate_sources.py` trả `VALID`; preview `scripts.prepare_corpus` chấp nhận toàn bộ corpus và tạo 705 chunks.
- Hai manifest và hai travel matrix vẫn dùng `data_version: 2026.11.12`; matrix được tạo ngày 13/11/2026.
- `DestinationManifest` dùng `extra="forbid"` và không có `generated_at`. Vì vậy manifest chỉ đổi `data_version`; `travel_matrix.json` đổi cả `data_version` và `generated_at`.
- Pipeline hiện có loader, chunker, Gemini Embedding 2 (768 chiều), export JSONL và retrieval Qdrant, nhưng chưa có CLI production để tạo/index/upsert/verify collection.
- Retrieval đang hard-code `narration_uc03_v1` và `collection_version="v1"`.
- Planner hiện lưu kết quả hợp lệ trực tiếp thành `status="planned"`; chưa có bước xác nhận lịch rõ ràng.
- `TripState` đã có `itinerary`, `completed_slot_ids`, `pending_decision`, `last_checkpoint` và `compaction_summary`; bảng `trip_states`, `trip_alerts`, `trip_summaries` và OCC đã tồn tại.
- Trip graph hiện trả `unavailable` cho command `incident`; resume đã đọc đúng `pending_decision` nhưng chưa có incident node tạo hoặc áp dụng quyết định.
- Mobile đã có wizard hồ sơ, progress lập lịch, danh sách lịch và màn hình chi tiết lịch trình; chưa có edit/confirm/incident/resume/alerts/summary UI.
- Intake đã có `route="ask_user"`, nhưng chỉ trả tối đa ba chuỗi câu hỏi và mobile dùng một ô nhập chung. Hồ sơ trẻ chỉ lưu tuổi, nên chưa thể gắn câu trả lời như chiều cao với đúng trẻ hoặc dùng an toàn cho quy tắc giá vé.

## 5. Phương án đã cân nhắc

### Phương án A — Chia theo tầng

Làm toàn bộ data/RAG, sau đó toàn bộ backend, cuối cùng toàn bộ frontend. Cách này dễ phân công theo chuyên môn nhưng tích hợp muộn, khó checklist hành vi người dùng và trái yêu cầu frontend/backend tiến triển cùng nhau.

### Phương án B — Bốn feature dọc, tái dùng contract hiện có

Mỗi feature có dữ liệu hoặc DTO backend trước, ngay sau đó generated client và UI tương ứng, rồi test end-to-end của feature. Chỉ có Feature 1 là nền tảng data/RAG vì ba feature sau cùng tiêu thụ registry và retrieval đã chốt.

### Phương án C — Viết lại trip workflow và màn hình lập lịch

Gộp profile, planner, edit và incident vào một graph/màn hình mới. Cách này tạo nhiều code song song, tăng migration và regression, đồng thời không phù hợp yêu cầu thay đổi tối thiểu.

**Phương án được chọn:** B. Đây là cách duy nhất vừa làm backend/frontend theo từng feature, vừa giữ nguyên phần lớn cấu trúc hiện tại.

## 6. Kiến trúc và thứ tự feature

```text
Feature 1: Data + RAG v2
        ↓
Feature 2: Profile → plan draft → confirm/save → reopen
        ↓
Feature 3: Edit → validate or replan → confirm → history/current view
        ↓
Feature 4: Complete slot → incident → pending decision → resume/apply/reject
             └→ alerts + trip summary
```

Backend luôn là nguồn sự thật. Mobile không lưu bản lịch độc lập; `TripDraftContext` chỉ là cache màn hình và phải hydrate lại từ `GET /api/trips/{trip_id}` khi mở lịch hoặc gặp `409`.

## 7. Feature 1 — Xác minh dữ liệu và RAG v2

### 7.1. Dữ liệu điểm đến

- Chạy validator nguồn, registry, coverage POI/corpus và kiểm tra tất cả `poi_id` được ma trận/corpus tham chiếu còn tồn tại đúng destination.
- Chốt `data_version: "2026.11.14"` cho hai manifest và hai travel matrix.
- Đặt `generated_at` mới theo UTC ISO 8601 trong hai `travel_matrix.json`; không thêm trường này vào manifest.
- Không tự đổi `calculated_at` của từng route nếu route không được gọi lại từ openrouteservice. Route hết hạn hoặc POI không còn tồn tại phải bị loại/đánh dấu unavailable qua quy trình đã có, không kéo dài hiệu lực bằng cách chỉ sửa timestamp.
- Chỉ POI/corpus có source, license và trạng thái duyệt hợp lệ mới qua cổng.
- Chuẩn hóa POI mới thành DTO có kiểu cho `source_urls`, `ticket_prices`, `images`, khoảng thời gian tham quan và trạng thái xác minh. Ảnh có `license: null` hoặc chưa được duyệt không được trả URL như ảnh đã xác minh.
- Với mức giá ghi rõ điều kiện chiều cao trong nguồn, bổ sung trường máy đọc được `min_height_cm`/`max_height_cm_exclusive` vào đúng mức giá; chỉ mã hóa ngưỡng đã có trong nhãn/nguồn, không suy diễn từ mô tả mơ hồ.

### 7.2. Qdrant

- Thêm cấu hình không nhạy cảm `QDRANT_COLLECTION_NAME` và `QDRANT_COLLECTION_VERSION` vào backend settings và `.env.example`; URL/key vẫn chỉ đọc từ `.env` và không được in/log.
- Tạo collection mới `narration_uc03_v2`, vector cosine 768 chiều; tạo payload index cho `destination_id`, `poi_id`, `lang` và `doc_id`.
- CLI upload đọc JSONL do `prepare_corpus --embed` sinh, kiểm tra toàn bộ record trước khi ghi, thêm `collection_version="v2"`, upsert theo batch và đối chiếu tổng số point cùng phân bố theo destination.
- Không xóa `narration_uc03_v1` trong rollout. Chỉ chuyển cấu hình retrieval sang v2 sau khi smoke retrieval cho cả hai địa điểm và truy vấn chéo ngôn ngữ đạt.
- Nếu upload hoặc smoke thất bại, giữ backend ở v1. Rollback chỉ cần trả hai biến collection về v1; không re-embed.

### 7.3. RAG runtime

- `RetrieveKnowledgeTool` nhận collection name/version từ dependency/config thay vì hard-code.
- Mọi query tiếp tục bắt buộc filter `destination_id`; `poi_id` sai namespace bị từ chối.
- Hit khác collection version, thiếu license/source/span hoặc sai destination phải bị từ chối như hiện tại.
- Narration tiếp tục trả `insufficient_evidence` khi không có hit; không dùng POI YAML như bằng chứng thay cho corpus, nhưng POI YAML là danh mục hợp lệ để chọn/filter POI.

## 8. Feature 2 — Hoàn thiện hồ sơ, tạo và xác nhận lịch trình

### 8.1. Làm rõ hồ sơ có cấu trúc

- Giữ `route="ask_user"`, nhưng thay danh sách chuỗi bằng `ClarificationQuestion` có `question_id`, `field`, `prompt`, `answer_type`, `required`, giới hạn số và `traveler_index` khi câu hỏi thuộc một trẻ cụ thể.
- `Travelers` bổ sung `child_heights_cm: list[int | null]`; danh sách phải rỗng để tương thích state cũ hoặc có cùng số phần tử với `children`. Chiều cao hợp lệ từ 30 đến 250 cm; giá trị chưa biết là `null`, không mặc định bằng 0.
- `UpdateTripProfileRequest` nhận `clarification_answers`; backend ánh xạ câu trả lời vào trường được allowlist bằng code xác định, rồi mới chạy intake/validator cho các phần còn lại. Model không được tự chọn đường dẫn state hoặc sửa trường ngoài câu hỏi đã phát hành.
- `TripProfile` bổ sung `preferred_poi_ids` và update request nhận `selected_poi_ids`; backend xác minh từng ID thuộc đúng destination rồi lưu lựa chọn có cấu trúc thay cho việc ghép tên POI vào văn bản tự do.
- Chính sách câu hỏi kiểm tra trường bắt buộc hiện có và quy tắc giá của POI trong `preferred_poi_ids`. Chỉ hỏi chiều cao khi có trẻ, hồ sơ thiếu chiều cao của trẻ đó và một mức giá nguồn đã duyệt của POI được chọn thực sự cần ngưỡng chiều cao; không hỏi đại trà cho mọi chuyến đi.
- Model có thể viết lại câu hỏi cho tự nhiên, nhưng backend giữ `field`, kiểu dữ liệu, giới hạn và điều kiện phát hành. Tối đa ba câu mỗi lượt như contract hiện tại.
- Mobile hiển thị mỗi câu hỏi kèm đúng input, bàn phím số cho chiều cao, lỗi tại trường và giữ câu trả lời khi request lỗi. Khi `409`, tải lại câu hỏi/version và không tự gửi lại câu trả lời cũ.

### 8.2. Vòng đời lịch trình

1. Wizard hiện tại thu thập hồ sơ và chỉ cho lập lịch khi `TripProfile.route="plan"`.
2. Planner tạo itinerary, validator và reviewer chạy như hiện tại, nhưng kết quả được lưu là bản nháp có version thay vì tự coi là lịch đã xác nhận.
3. Màn hình kết quả hiển thị validation/review và nút **Lưu lịch trình**.
4. `POST /api/trips/{trip_id}/itinerary/confirm` nhận `expected_version`; chỉ chuyển trip sang `planned` khi itinerary tồn tại và validation không `invalid`.
5. Danh sách kế hoạch và màn hình chi tiết hydrate từ backend; lịch đã lưu mở lại được sau khi app restart.

### 8.3. Contract tối thiểu

- Mở rộng `TripResponse` bằng trạng thái xác nhận có kiểu rõ ràng, không trả raw `state_json`.
- `ConfirmItineraryRequest { expected_version }`.
- `ConfirmItineraryResponse` dùng lại dữ liệu trip/itinerary đã chuẩn hóa và version mới.
- Planner result giữ trong `state_json.itinerary`; không tạo bảng itinerary mới.
- OCC dùng `TripService.update_trip_state`; request cũ trả `409`, mobile tải lại thay vì tự gửi lại.

### 8.4. UI

- Tái dùng `TripProfileSummaryScreen`, `PlanGeneratingScreen`, `ItineraryResultScreen`, `PlansListScreen` và `TripDraftContext`.
- Nút xác nhận nằm trong action area hiện có của `ItineraryResultScreen`; không đổi shell/navigation hoặc map.
- Dùng `tokens`, `AppButton`, `AsyncState`, typography, spacing và status pattern hiện có; không hard-code palette mới.

## 9. Feature 3 — Chỉnh lịch trình và xem lại

### 9.1. Ba mức chỉnh sửa đã chốt

1. **Sửa ghi chú:** cập nhật trực tiếp bằng OCC; vẫn kiểm owner, destination và slot tồn tại.
2. **Sửa POI hoặc thời gian:** tạo candidate itinerary, chạy deterministic validator đầy đủ; chỉ lưu khi request mang đúng version. Nếu còn violation, trả candidate/violation để UI hiển thị và giữ lịch đã xác nhận trước đó.
3. **Tối ưu lại:** chỉ khi người dùng chọn hành động này mới gọi planner/reviewer. Kết quả quay lại trạng thái draft và cần xác nhận lại.

### 9.2. Contract

- `PatchItineraryRequest` là discriminated union cho `note`, `replace_poi` và `reschedule` với `expected_version`, `slot_id` và đúng payload cần thiết.
- `ReplanItineraryRequest` chứa `expected_version` và hướng dẫn người dùng giới hạn độ dài; nội dung được coi là dữ liệu không đáng tin cậy, không phải instruction hệ thống.
- Response luôn trả itinerary candidate, validation và version. Backend không nhận `user_id`/`destination_id` từ body.
- Không lưu lịch sử bản sao đầy đủ thành bảng mới. Trace/checkpoint và version hiện có là audit kỹ thuật; UI “xem lại” là đọc phiên bản hiện hành từ backend, không phải phục hồi tùy ý mọi version cũ.

### 9.3. UI

- Thêm một `ItineraryEditScreen` trong Plan stack, dùng component/theme hiện có.
- Từ slot card, người dùng mở edit, chọn loại thay đổi và xem violation trước khi áp dụng.
- Sau `409`, màn hình hiển thị dữ liệu đã cũ và yêu cầu tải lại; không tự replay chỉnh sửa.
- Không thay đổi layout timeline/map ngoài việc thêm action rõ ràng và trạng thái completed.

## 10. Feature 4 — UC-04 sự cố và điều chỉnh lịch trình

### 10.1. Phạm vi checklist

Feature này bao phủ các mục 5–10 và 23–25 trong `docs/plans/chuc_nang_con_thieu_14-11-2026.md`. Mục 11 booking bị loại theo quyết định của người dùng.

### 10.2. Contract state có kiểu

- `IncidentType = heavy_rain | poi_closed | delay | fatigue | other`.
- `IncidentOption` gồm `option_id`, `summary`, `replacement_slots`, `validation_status`, `violations`, `cost_delta_vnd`, `requires_booking_change`.
- `PendingDecision` giữ `decision_id`, incident type, scope, affected slot IDs, 1–3 options, created time và state version.
- `ReportIncidentRequest` gồm `expected_version`, type, mô tả tùy chọn, `active_slot_id?`, `trip_alert_id?`; owner/destination lấy từ JWT và trip.
- `ResolveIncidentRequest` gồm `expected_version`, `decision_id`, `action=accept|reject`, `option_id` bắt buộc khi accept.
- `MarkSlotCompletedRequest` gồm `expected_version`, `slot_id`.

### 10.3. Incident workflow

1. Đọc trip theo owner/destination/version và xác nhận itinerary tồn tại.
2. Ghi checkpoint trước xử lý bằng CAS; không thay đổi itinerary.
3. Xác định affected slots bằng code từ incident type, active slot và thời gian hiện tại; mô tả người dùng chỉ là dữ liệu bổ sung.
4. Khóa `completed_slot_ids` và slot booking xác nhận nếu state cũ có dữ liệu đó.
5. Trước model call, dùng `prepare_prompt`/compaction hiện có.
6. Incident replanner chỉ được chọn POI từ catalog cùng destination và tạo tối đa ba candidate.
7. Chạy validator UC-02 cho từng candidate; loại candidate đổi completed/confirmed-booking slot, sai destination hoặc invalid không thể giải thích.
8. Lưu một `pending_decision`, checkpoint `awaiting_user`, commit và đóng session.
9. Resume chỉ đọc và trả đúng pending decision; không gọi model/tool và không tạo option mới.
10. Accept áp dụng replacement slots bằng một CAS, xóa pending decision, checkpoint sau cập nhật và tăng version. Reject chỉ xóa pending decision bằng CAS, giữ nguyên itinerary.
11. Tool/model lỗi giữ nguyên itinerary và trả lỗi có thể thử lại; không lưu candidate dở dang.

Nếu không tạo được ít nhất một phương án an toàn, response trả trạng thái `no_safe_option` cùng cảnh báo; không dựng phương án giả để đạt số lượng.

### 10.4. Endpoint

- `POST /api/trips/{trip_id}/completed-slots`
- `POST /api/trips/{trip_id}/incidents`
- `GET /api/trips/{trip_id}/pending-decision`
- `POST /api/trips/{trip_id}/pending-decision/resolve`
- `POST /api/trips/{trip_id}/resume`
- Giữ và tích hợp các endpoint hiện có: `GET /alerts`, `POST /alerts/{id}/resolve`, `GET /summary`.
- Bổ sung transition trip `planned → in_progress → completed`; khi chuyển completed, tạo/cập nhật `trip_summaries` từ đúng version.

### 10.5. Mobile flow

- `ItineraryResultScreen` có hành động đánh dấu slot hoàn thành và **Báo sự cố**.
- `IncidentReportScreen`: chọn loại sự cố, mô tả ngắn và gửi request.
- `IncidentDecisionScreen`: hiển thị affected slots, 1–3 phương án, giờ/POI thay thế, travel, cost delta và violations; accept hoặc reject rõ ràng.
- Khi mở trip có pending decision, điều hướng vào decision screen với đúng option đã lưu.
- Alerts hiển thị trong lịch trình và có thể mở incident form đã prefill type/source; summary hiển thị khi trip completed và có nhãn stale nếu version khác.
- Mọi màn hình có loading, success, empty, validation error, unauthorized, conflict và unavailable theo pattern hiện tại.

## 11. Database và migration

Không cần migration schema mới cho phạm vi đã chốt:

- `trip_states.state_json` đã được thiết kế cho itinerary, completed slots, pending decision, checkpoint và compaction.
- `trip_states.version` đã hỗ trợ OCC.
- `trip_alerts` và `trip_summaries` cùng FK owner/destination đã có trong `0005` và được harden bởi `0007`.
- `child_heights_cm` và câu hỏi đang chờ nằm trong JSONB/API contract; state cũ thiếu trường này vẫn đọc được nhờ default rỗng, nên không cần backfill hay DDL migration.

Thêm migration JSONB constraint hoặc bảng itinerary riêng không tạo ra hành vi người dùng mới và làm tăng rủi ro với dữ liệu cũ, nên bị loại theo nguyên tắc thay đổi tối thiểu. Công việc database của kế hoạch là kiểm chứng `0001..0008` trên schema cô lập, kiểm forward/downgrade/re-upgrade và dùng các bảng hiện có. Nếu trong lúc triển khai phát hiện contract không thể biểu diễn bằng schema hiện tại, phải dừng và cập nhật quyết định/design trước khi tạo migration mới.

## 12. Cô lập, an toàn và tính đúng

- `user_id` chỉ lấy từ JWT `sub`; mọi read/write lọc owner, trip và destination.
- Không nhận destination từ incident/edit body; lấy từ trip đã xác thực.
- POI replacement phải có prefix đúng và tồn tại trong registry của destination.
- Completed slots không bao giờ bị sửa bởi edit/replan/incident.
- Mọi update state dùng expected version; hai accept đồng thời chỉ một thành công.
- Reviewer chỉ đọc; apply/reject/mark completed là deterministic FastAPI code.
- Không giữ DB transaction trong lúc gọi model/tool hoặc chờ người dùng.
- Tool/model lỗi không làm mất lịch đã xác nhận.
- Không log prompt có dữ liệu cá nhân, secret, tọa độ chính xác hoặc raw model output.
- Dữ kiện thiếu tiếp tục là `null` + trạng thái unverified/unavailable.

## 13. Test và bằng chứng hoàn thành

### Feature 1

- Source/registry/corpus validation; POI coverage; matrix references/version.
- Upload CLI unit test bằng Qdrant in-memory/fake; live smoke v2 cho hai destination và cross-language retrieval.
- Narration integration bảo đảm citation/source/license từ collection v2.

### Feature 2

- Contract/API test cho câu hỏi có cấu trúc, ánh xạ câu trả lời đúng trẻ, từ chối `question_id` cũ/không thuộc trip, giữ tương thích state cũ không có chiều cao và chỉ hỏi chiều cao khi rule giá đã duyệt cần dữ kiện đó.
- Mobile test từng câu hỏi có input riêng, numeric validation, giữ draft khi unavailable và reload khi conflict.
- Planner lưu draft, confirm hợp lệ, từ chối invalid/stale/cross-user/cross-destination.
- Mobile test profile → progress → result → save → list → reopen.

### Feature 3

- Note edit không gọi validator; POI/time edit bắt buộc validator; optimize gọi planner/reviewer.
- Completed slot không sửa được; stale edit trả 409; tool failure giữ lịch cũ.
- Mobile test validation findings và conflict reload.

### Feature 4

- Ít nhất tám fixture incident cho cả Đà Lạt/Nha Trang: heavy rain, closed POI, delay, fatigue, other, resume một lần, resume hai lần và stale concurrent decision.
- 100% completed slots được giữ; 0 cross-destination POI; ít nhất 85% candidate qua validator.
- Tool failure giữ itinerary cũ; compaction đủ năm phần và trace tokens/reference.
- API/mobile E2E: mark completed → report incident → close/reopen → accept/reject → verify state/version; alert → incident; complete trip → summary/stale.
- Xuất trace UC-04 đã redacted và cập nhật checklist tài liệu theo bằng chứng thực tế, không tick chỉ vì có plan.

## 14. Tài liệu và contract phải cập nhật cùng code

- `docs/design/data-and-sources.md`, `docs/design/rag.md`, `docs/design/contracts.md`, `docs/design/database.md` nếu contract state thay đổi.
- `docs/use-cases/UC-04-incident.md` để ghi rõ booking bị loại khỏi đợt triển khai nhưng invariant giữ booking cũ vẫn tồn tại.
- Trước khi đổi hành vi planner, thêm quyết định D-22 vào `docs/product/decisions.md`: planner lưu itinerary draft, người dùng xác nhận mới chuyển trip thành `planned`; state tiếp tục dùng JSONB/OCC hiện có; Qdrant dùng collection cấu hình có version/rollback; câu hỏi làm rõ dùng contract có cấu trúc và chỉ được ghi vào trường allowlist. Sau đó đồng bộ `docs/product/spec.md`.
- `apps/mobile/openapi.json` và generated schema/client sau mọi thay đổi API.
- `README.md`/D-12 chỉ thêm command upload Qdrant sau khi lệnh chạy thành công.
- `scripts/run-ci.sh` thêm mọi test module mới.

## 15. Quyết định do người lập design đưa ra

- Dùng `2026.11.14` làm data version mới vì dữ liệu được chốt ngày 14/11/2026.
- Dùng collection `narration_uc03_v2` và giữ v1 để rollback.
- Không thêm `generated_at` vào manifest vì schema hiện hành không cho phép và timestamp generation thuộc travel matrix.
- Không tạo migration mới vì schema hiện có đã biểu diễn toàn bộ state cần thiết.
- “Xem lại lịch trình” nghĩa là mở lại trạng thái hiện hành đã lưu, không phải version-history/undo tùy ý.
- Incident option chạm booking xác nhận bị loại thay vì mở rộng sang booking workflow.
- Câu hỏi chiều cao chỉ được phát hành khi rule giá đã duyệt cần chiều cao; câu trả lời được gắn với `traveler_index`, không gửi dưới dạng văn bản chung để model tự đoán.

## 16. Điều kiện duyệt design

Design được xem là chốt khi người dùng đồng ý với năm điểm có ảnh hưởng lớn nhất:

1. Booking hoàn toàn ngoài phạm vi; chỉ giữ invariant không sửa booking cũ.
2. Planner lưu draft và cần nút xác nhận để thành lịch `planned`.
3. Không tạo migration mới; dùng JSONB/OCC và bảng hiện có.
4. Qdrant chuyển sang collection v2 có rollback về v1.
5. AI có thể hỏi lại dữ kiện thiếu qua câu hỏi có cấu trúc; ví dụ chiều cao được gắn với đúng trẻ và chỉ hỏi khi cần cho rule giá đã xác minh.
