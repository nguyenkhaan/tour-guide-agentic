# Đặc tả tổng thể: Tour Guide Agent nhiều địa điểm

> Pha SDD: **SPECIFY đã chốt; PLAN đang được duy trì**. [Đề bài gốc](../requirement.md) là nguồn yêu cầu. Các ngưỡng dưới đây giữ theo đề bài, trừ nơi ghi rõ là đề xuất.

## 1. Mục tiêu

Khôi phục tài khoản theo D-28: người dùng yêu cầu OTP qua email đã đăng ký, xác minh mã, đặt mật khẩu mới rồi quay lại đăng nhập. FastAPI gửi qua Mailpit trong development và SMTP có TLS ở production; triển khai migration 0011 lên database chung cần review nhóm. [Kiểm chỉ đọc 01/12/2026](../reports/PS3.2.3-shared-0011-2026-12-01.json) xác nhận shared đã có migration và các đối tượng 0011; lượt kiểm không thay đổi database.

Người dùng là du khách Việt hoặc Anh đi một địa điểm được hệ thống hỗ trợ, theo nhóm 1–6 người trong 1–5 ngày. Lần triển khai đầu hỗ trợ Đà Lạt (`da-lat`) và Nha Trang (`nha-trang`). Họ có thể chọn địa điểm, mô tả nhu cầu bằng lời tự nhiên, xem lịch trình theo ngày và trên bản đồ, hỏi thuyết minh có trích dẫn, xử lý sự cố và quản lý sở thích đã lưu. Mọi thông tin chưa có nguồn được ghi rõ là chưa xác minh; agent không tự quyết định chi tiền hay lộ dữ liệu vị trí.

Thành công của bài nộp là sáu UC đã chọn chạy được từ ứng dụng, có contract rõ, trace theo lần chạy, eval có đáp án và báo cáo so sánh hai lần chạy. Booking giả lập là năng lực dùng chung, không là UC-05 độc lập.

Trải nghiệm hội thoại được phân tách thành ba chatbot theo [D-29](decisions.md#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời) *(dự thảo ngày 15/12/2026, đang chờ review nhóm; thay thế phần cạnh tranh trong D-26/D-27)*:
- **Cẩm nang / Hỏi đáp địa điểm (`place_qa`, UC-03):** công cụ hỏi đáp về địa điểm vào từ tab Cẩm nang, POI, bản đồ hoặc màn Thuyết minh; gõ câu hỏi ngay, mặc định trả theo ngôn ngữ câu hỏi Việt/Anh, gợi ý POI bằng vị trí khi đồng ý, hỏi tiếp trong cùng ngữ cảnh và so sánh tối đa ba POI. Bổ sung scope gate trước RAG chỉ cho chủ đề địa điểm (**không có nhánh xã giao `greeting`/`thanks`**: `Hello`/`Cảm ơn` thuần túy hoặc câu ngoài phạm vi trả `out_of_scope` kèm lời nhắc cố định, không gọi retrieval; câu có lời chào kèm câu hỏi địa điểm thì bỏ qua phần chào và chỉ trả lời câu hỏi có nguồn); mọi facts địa điểm phải có nguồn/provenance đúng field; phân biệt thiếu bằng chứng với lỗi provider/generation. Tuyệt đối không đọc chuyến đi, hồ sơ cá nhân hay bộ nhớ; câu hỏi lịch cá nhân/sửa chuyến/booking được hướng sang trợ lý chuyến đi. Hợp đồng RAG tại [thiết kế RAG](../design/rag.md).
- **Chat tổng (`assistant_chat` — dự thảo D-29):** phiên không khóa điểm đến (`trip_id=NULL`, `destination_id=NULL`), hỗ trợ xã giao/tư vấn du lịch chung, tìm và chọn chuyến của owner trong các điểm đến đang bật, hỏi đáp có nguồn theo điểm đến xác minh, đề xuất tạo mới hoặc sửa lịch trình theo cơ chế **xem trước lịch trình thực tế rồi mới lưu**, và đề nghị lưu sở thích ngay sau câu trả lời phù hợp (**Lưu / Hủy** tách biệt).
- **Trợ lý chuyến đi (`trip_companion` — mở rộng dự thảo D-29):** gắn chặt một chuyến đi đang mở, hỗ trợ lịch trình/thời tiết/di chuyển/chuẩn bị chuyến, truy xuất nguồn tri thức cho POI liên quan chuyến (cùng destination), đề xuất sửa chuyến (xem trước thay đổi rồi xác nhận) và đề nghị lưu sở thích sau câu trả lời; không truy cập chuyến khác.

## 2. Phạm vi và ranh giới

UC-03: riêng generation của mode Chi tiết dùng timeout tối thiểu 30 giây/attempt; mode Ngắn/checker và output token/retry không đổi. Job vẫn giới hạn 180 giây. API có `error_code="timeout"` tùy chọn để báo đúng lỗi generation quá thời gian chờ, không quy thành thiếu bằng chứng hoặc hết quota (duyệt 11/12/2026).

| Có trong phạm vi | Ngoài phạm vi |
| --- | --- |
| Đà Lạt và Nha Trang; mỗi địa điểm có ≥30 POI, ≥5 vùng hạn chế/nguy hiểm có nguồn và ≥60 tài liệu tri thức hai ngôn ngữ | Địa điểm chưa có trong registry hoặc chưa đạt cổng dữ liệu/eval |
| UC-01, 02, 03, 04, 06, 07; mock booking có xác nhận | UC-05 như UC nộp độc lập; UC-09 và UC mở rộng |
| Ứng dụng React Native có bản đồ và tiến trình agent | Dẫn đường từng bước, thanh toán/OTA thật |
| API công khai cho thời tiết và routing; mock chỉ dùng cho test/fault injection | Dùng mock response thay cho API thật trong luồng ứng dụng |
| Dữ liệu vị trí chỉ khi cho phép trong phiên | Lưu tọa độ chính xác vào bộ nhớ dài hạn hoặc trace thô |

Danh mục dữ liệu có 84 POI thuộc hai điểm đến. Mỗi điểm đến có 27 POI tham quan/ăn uống trong `pois.yaml` và 15 khách sạn trong `hotel-pois.yaml`, tổng cộng 42 POI. Kho tri thức có 179 tài liệu Markdown: 89 tài liệu Đà Lạt và 90 tài liệu Nha Trang, gồm 106 bài tiếng Việt và 73 bài tiếng Anh. Trong đó, 60 tài liệu giới thiệu các cơ sở lưu trú. Sổ cái nguồn có 268 bản ghi.

### 2.1. Phạm vi application và phạm vi chấm điểm

UC-01, UC-02, UC-03, UC-04, UC-06 và UC-07 là sáu lát cắt agentic bắt buộc dùng để chấm điểm, trace và eval. Chúng không phải danh sách đầy đủ chức năng của application. Sản phẩm vẫn phải triển khai các năng lực nền và nghiệp vụ đã được phê duyệt để người dùng hoàn thành hành trình đầu-cuối, gồm account/session tự quản, API ứng dụng, hội thoại, persistence và lịch sử phù hợp, quyền riêng tư, trạng thái tải/rỗng/lỗi, cùng chức năng vận hành/quản trị đã có trong schema và contract được duyệt.

“Ứng dụng đầy đủ” không tự động mở rộng sang mọi tính năng du lịch có thể nghĩ ra. Một chức năng ngoài sáu UC chỉ thuộc phạm vi khi đã xuất hiện trong đặc tả, quyết định, schema hoặc kế hoạch được nhóm duyệt. AI Agent không được bỏ một năng lực đã duyệt chỉ vì nó không có mã UC, cũng không được tự thêm module ngoài tài liệu dưới danh nghĩa hoàn thiện application.

Mỗi năng lực được mobile sử dụng phải có endpoint FastAPI thật, Pydantic request/response DTO, xác thực/phân quyền, persistence/transaction khi cần, error envelope, OpenAPI, generated client và test contract tương ứng. Eval workflow không thay thế API application.

Trong pha UI/UX Cẩm nang, năng lực được duyệt gồm tab trung tâm `Cẩm nang` sau đăng nhập và Trip Assistant gắn với `trip_id`. Cẩm nang đọc dữ liệu đã duyệt qua Guide API; Trip Assistant dùng session/message API có owner và destination isolation. Các năng lực không có contract trong pha này phải hiển thị Demo hoặc Ẩn, không được dùng mock để che việc thiếu backend.

## 3. Luồng người dùng tối thiểu

1. Người dùng chọn một địa điểm đang được hỗ trợ và khai nhu cầu. Agent tạo `TripProfile` có `destination_id`, hỏi lại tối đa ba câu khi thiếu hoặc mâu thuẫn.
2. Người dùng yêu cầu lịch trình. Agent lấy dữ kiện bằng tool, xếp slot, chạy validator, sửa tối đa bốn vòng và cho nhóm reviewer đọc kiểm tra.
3. Người dùng xem lịch trình trên bản đồ, thấy nguồn và nhãn chưa xác minh.
4. Trong chuyến đi, người dùng hỏi về POI và nhận câu trả lời đúng ngôn ngữ, có trích dẫn hợp lệ hoặc lời báo kho chưa có thông tin.
5. Khi gặp sự cố, agent giữ state, đưa 1–3 phương án; chỉ cập nhật sau khi người dùng chọn và vẫn tiếp tục được sau ngắt phiên.
6. Người dùng xem/sửa/xóa sở thích đã lưu. Dữ liệu nhạy cảm chỉ được lưu sau khi đồng ý.
7. Nếu dùng mock booking, bước xác nhận cuối cùng chỉ chạy với `approval_id` hợp lệ, kèm giá, chính sách hủy, tổng chi dự kiến gồm itinerary và booking đã xác nhận, và ngân sách còn lại. Giá hoặc tổng chi đổi phải xem báo giá mới và duyệt lại; booking không ghi đè chi tiêu thực tế.

Theo D-25, booking giả lập có `POST /api/trips/{trip_id}/booking/{search,hold,refresh-hold,approval,confirm,cancel}` và `GET /api/trips/{trip_id}/booking` để tải lại các booking đã lưu của owner. Mobile mở màn hình đặt chỗ từ lịch trình, hiển thị giá/chính sách/tổng chi/ngân sách rồi yêu cầu xác nhận riêng trước khi xin approval. Giá đổi cần xem lại và duyệt lại; retry sau mất phản hồi dùng lại cùng approval và idempotency key. Không có thanh toán thật. UI chưa kết nối API vẫn phải ghi Demo hoặc ẩn.

### 3.1. Hồ sơ và vòng đời lịch trình

Các câu hỏi thiếu dữ kiện được trả về dưới dạng `ClarificationQuestion` có ID gắn với trip, kiểu input và giới hạn; mobile gửi `ClarificationAnswer` cùng `expected_version`. Chiều cao trẻ chỉ được hỏi khi POI đã chọn có rule giá đã xác minh yêu cầu ngưỡng chiều cao. POI được chọn truyền bằng `selected_poi_ids` và backend kiểm tra namespace/destination.

Planner lưu itinerary hợp lệ hoặc có cảnh báo dưới dạng `draft`; trạng thái trip chỉ chuyển sang `planned` sau `POST /api/trips/{trip_id}/itinerary/confirm` với version hiện tại. Mobile có thể đọc lại itinerary đã xác nhận từ `GET /api/trips/{trip_id}` sau khi xóa cache phiên. Với luồng tạo hoặc sửa lịch trình qua hội thoại (Chat tổng và Trợ lý chuyến đi theo dự thảo D-29), backend tính toán candidate bằng cùng planner/validator/reviewer mà **không ghi `trip_states` trước khi người dùng xem trước lịch trình/diff thực tế và xác nhận nguyên tử** qua API proposal; các endpoint tạo/lập lịch qua biểu mẫu UC-01/UC-02 vẫn giữ nguyên ngữ nghĩa hiện có.

## 4. Công nghệ và lệnh chạy

Nền tảng UI: React Native với TypeScript, scaffold bằng Expo; Bun 1.3.14 là JavaScript runtime/package manager và dùng `bun.lock` (Node.js `N/A`). Backend: Python 3.12 + FastAPI, Pydantic DTO và SQLAlchemy async. Request/response dùng DTO; các bảng lưu trữ dùng database model. Service/workflow nhận `AsyncSession` từ `get_db()` theo từng request và truy vấn trực tiếp; session được đóng sau request. FastAPI tự quản lý account/session, phát và xác thực JWT; Supabase chỉ là PostgreSQL managed, không dùng Supabase Auth. Model sinh văn bản: lớp LangChain multi-provider trong FastAPI, provider/model/key chỉ cấu hình qua `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`; RAG dùng Gemini Embedding 2 (768 chiều) và Qdrant Cloud Free qua API. Trip state, memory và trace dùng Supabase Postgres Free, chỉ FastAPI truy cập. Weather dùng Open-Meteo; routing dùng openrouteservice Standard qua `api.heigit.org`. Không chạy model, embedding, vector store hay database local/tự host trong phạm vi dự án.

Các workflow có agent/model, state, checkpoint, human-in-the-loop hoặc multi-agent được điều phối bằng LangGraph trong cùng FastAPI backend. Mã agentic (graph, state, tool, skill, trace) đặt dưới `apps/backend/src/agentic/`; không tạo top-level `ai/` hoặc AI microservice riêng. Auth, profile/config CRUD, permission, validator, approval gate, retention và audit deterministic vẫn là code/service FastAPI thông thường, không bắt buộc đi qua LangGraph.

Khóa model provider, Gemini Embedding và Qdrant chỉ tồn tại phía server; ứng dụng React Native không chứa hoặc gọi trực tiếp các API này. Dùng Free Tier chỉ với dữ liệu công khai đã được phép; quota và chính sách dữ liệu phải được kiểm lại khi tạo project. Xem contract RAG và cổng release tại [D-03/D-05](decisions.md#d-03d-05--rag-đã-chốt-api-managed).

Scaffold FastAPI và Expo đã có manifest/lockfile cùng các lệnh đã được kiểm chứng sau đây. Các lệnh dev, lint, eval và build chỉ được bổ sung sau khi có phần triển khai tương ứng và chạy thành công:

| Mục đích | Lệnh đã kiểm chứng |
| --- | --- |
| Cài backend | `cd apps/backend && uv sync --locked` |
| Cài reranker GPU UC-03 tùy chọn | `cd apps/backend && uv sync --locked --extra rerank-gpu` |
| Chuẩn bị weights và xác minh GPU UC-03 | `cd apps/backend && uv run --locked --extra rerank-gpu python -m scripts.prepare_reranker --download` |
| Format backend | `cd apps/backend && uv run --locked ruff format --check .` (sửa: `uv run --locked ruff format .`) |
| Lint backend | `cd apps/backend && uv run --locked ruff check .` (sửa: `uv run --locked ruff check --fix .`) |
| Type check backend | `cd apps/backend && uv run --locked mypy --explicit-package-bases src` |
| Test unit backend | `cd apps/backend && uv run --locked python -m unittest tests.test_auth_jwt_flow tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations tests.test_application_schema_migration tests.test_auth_conversation_hardening_migration tests.test_destination_registry tests.test_trip_profile tests.test_trip_profile_dtos tests.test_trip_profile_api_contract tests.test_intake_agent tests.test_agentic_model tests.test_agentic_trace tests.test_agentic_tools tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_itinerary_validator tests.test_profile_api tests.test_conversation_api tests.test_media_api tests.test_community_ops_api tests.test_community_ops_contract tests.test_trip_state_dto tests.test_trip_workflow_limits tests.test_trip_workflow_graph tests.test_trip_workflow_service tests.test_trip_profile_workflow tests.test_rag_preparation tests.test_context_compaction tests.test_trip_profile_structured_input tests.test_agentic_travel_time tests.test_planner_graph tests.test_itinerary_api tests.test_strict_json_schema tests.test_cancel_on_disconnect tests.test_tool_gateway_p2 tests.test_ps1_3_7_foundation_gate tests.test_narration` |
| Test integration backend | `cd apps/backend && uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v` |
| Khởi động backend API | `cd apps/backend && uv run python main.py` |
| Làm mới travel matrix ORS | `cd apps/backend && uv run --locked python scripts/build_travel_matrix.py --destination <destination_id>` |
| Preview corpus UC-03 | `uv run --locked --directory apps/backend python -B -m scripts.prepare_corpus` |
| Smoke thuyết minh UC-03 | [Lệnh kiểm retrieval, generation và citation](../design/rag.md#câu-trả-lời) |
| Kiểm truy xuất UC-03 | [Lệnh truy xuất thử từ backend](../design/rag.md#contract-một-đoạn-truy-xuất) |
| Eval một case | `cd apps/backend && uv run --locked python ../../scripts/run_eval.py --case-id <case_id>` |
| Eval toàn bộ / theo UC / liệt kê suite | `cd apps/backend && uv run --locked python ../../scripts/run_eval.py --all` · `--uc <UC>` · `--list` ([hướng dẫn](../quality/eval-harness-guide.md)) |
| Cài mobile | `cd apps/mobile && bun install --frozen-lockfile` |
| Lint mobile | `cd apps/mobile && bun run lint` (sửa: `bun run lint:fix`) |
| Type check mobile | `cd apps/mobile && bun run typecheck` |
| Kiểm contract sinh mã | `cd apps/mobile && bun run api:check-generated` |
| Test component mobile | `cd apps/mobile && bun run test` |
| Test tích hợp mobile–FastAPI local | `cd apps/mobile && bun run test:integration` |
| Narration E2E qua HTTP/PostgreSQL test | `cd apps/mobile && bun run test:e2e:narration` |
| Khởi động mobile app | `cd apps/mobile && bun run start` (Bun chạy Expo Go qua LAN với `--offline`, không gọi đăng nhập CLI trực tuyến; backend vẫn dùng mạng) |
| Quét secret | `./scripts/check-secrets.sh` |
| Pipeline CI kiểm tra toàn bộ | `./scripts/run-ci.sh` (hoặc `./scripts/run-ci.sh --all` kèm integration và Playwright controlled; bắt buộc Bun 1.3.14, generated artifacts khớp HEAD, không bỏ qua integration/E2E; database suite cần `RUN_LIVE_LLM_TESTS=1`, cấu hình `AGENT_*`, MinIO và schema test sẵn sàng) |
| Khởi động đồng thời dev | `./scripts/run-dev.sh` |

Các nhóm lệnh còn lại cần chốt theo contract sau:

| Mục đích | Contract cần chốt |
| --- | --- |
| Eval | Một lệnh chạy toàn bộ eval, tự khởi động mock và xuất kết quả có cấu trúc |
| Build | Một lệnh tạo bản build chạy được |

Bản đồ (D-06, cập nhật CARTO Voyager): mobile dùng Leaflet 1.9.4 đóng gói sẵn và tile OpenStreetMap khi không có `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY`; có key thì giữ Google Maps JS. Khi có `EXPO_PUBLIC_CARTO_MAPS_API_KEY`, lớp tiêu chuẩn dùng CARTO Voyager; nếu không, giữ tile OpenStreetMap. Attribution OpenStreetMap và CARTO có link được hiển thị khi dùng Voyager; ảnh vệ tinh Esri ghi nguồn riêng. Giao thông trực tiếp chỉ bật khi dùng Google. Routing tiếp tục qua FastAPI (Google Routes nếu có key, openrouteservice hoặc matrix còn hạn); không có dữ liệu hợp lệ phải giữ `unverified`. Polling, weather, review và database không đổi.

## 5. Cấu trúc dự kiến

| Đường dẫn | Trách nhiệm |
| --- | --- |
| `docs/` | Đặc tả SDD và quyết định thiết kế |
| `data/destinations/da-lat/` | Manifest, POI, vùng hạn chế, nguồn, tri thức và travel matrix/cache của Đà Lạt |
| `data/destinations/nha-trang/` | Manifest, POI, vùng hạn chế, nguồn, tri thức và travel matrix/cache của Nha Trang |
| `skills/` | Ít nhất hai skill dùng lại được, có contract, không có script tùy ý |
| `mocks/` | Mock weather và booking, hỗ trợ bơm lỗi |
| `evals/` | Fixture có đáp án, runner, kết quả và trace mẫu; đáp án không cấp cho agent khi chạy |
| `apps/backend/` | FastAPI, DTO, database model, service/workflow, tool, migration và test backend |
| `apps/backend/src/agentic/` | Graph LangGraph (`workflows/`), state schema (`state/`), tool, skill, trace và lớp model LangChain cho các luồng agentic |
| `apps/mobile/` | Ứng dụng React Native, generated API client và test mobile |

Eval terminal và dashboard dùng chung runner cho preflight, khởi tạo adapter, execution, chấm và kiểm ngưỡng; dashboard chỉ bổ sung tiến độ/lịch sử. Case riêng là chẩn đoán, không công nhận benchmark toàn suite. Xem [quy tắc đối chiếu](../quality/eval-harness-guide.md#terminal-và-dashboard-dùng-chung-runner).

## 6. Quy ước mã và kiểm thử

Stack đã chốt là TypeScript ở React Native và Python 3.12 ở FastAPI; trước khi mã hóa phải khóa version dependency trong manifest. Pydantic DTO đặt tên theo vai trò API như `CreateTripRequest`, `TripProfileResponse`; SQLAlchemy database model dùng hậu tố `Model` như `TripStateModel`. Không trả database model trực tiếp từ endpoint. Các quy ước khác: tên phản ánh miền nghiệp vụ, kiểu và đơn vị rõ (`cost_vnd`, `travel_minutes`), dữ liệu không chắc chắn là `null` cộng trạng thái nguồn, tool có input/output có schema, lỗi phân biệt được timeout/không có dữ liệu/dữ liệu nghi ngờ.

Ví dụ contract trung lập ngôn ngữ:

```json
{
  "destination_id": "da-lat",
  "poi_id": "da-lat:poi:001",
  "ticket_price_vnd": null,
  "price_status": "unverified",
  "source_url": null,
  "verified_at": null
}
```

Test tối thiểu gồm unit cho schema/validator/permission, integration cho workflow-tool-state-mock, end-to-end cho luồng người dùng trên điện thoại và eval theo UC. Không đặt mục tiêu coverage phần trăm tùy tiện; các quyết định an toàn, booking, cô lập user và resume phải có test trực tiếp.

## 7. Ranh giới làm việc

- **Luôn làm:** kiểm nguồn trước khi khẳng định giờ/giá/vùng cấm; kiểm schema và validator; lưu trace đã che dữ liệu; chạy test/eval liên quan trước khi nhận một UC là xong.
- **Chốt với nhóm trước khi đổi:** công nghệ nền tảng, model, nhà cung cấp dữ liệu, schema lưu trữ, ngưỡng eval, retention, quyền tool, hoặc mở rộng phạm vi UC/điểm đến.
- **Không làm:** lưu hoặc commit secret; gắn nguồn giả; suy đoán số liệu còn thiếu; xác nhận booking khi thiếu `approval_id`; cho reviewer tool ghi; lộ dữ liệu người khác; lưu tọa độ chính xác vào memory/log dài hạn.

## 8. Điều kiện hoàn thành

- Sáu UC đạt từng tiêu chí trong [file UC](../use-cases/README.md), bao gồm các ngưỡng đo cụ thể.
- Mỗi địa điểm công bố hỗ trợ có manifest hợp lệ, đủ số lượng dữ liệu, nguồn và giấy phép; item chưa xác minh không bị đổi thành số đoán.
- Mọi state, truy vấn RAG, cache, trace và eval mang `destination_id`; không trả dữ liệu của địa điểm khác.
- Eval chạy một lệnh, ít nhất hai lần trước/sau cải tiến, có kết quả có cấu trúc, ≥5 case tấn công và trace thành công của từng UC.
- Ứng dụng điện thoại có bản đồ, tiến trình agent và màn hình cho mọi UC đã chọn; UI hiển thị kết quả review của từng agent và cho xem/xóa memory.
- Có ít nhất hai skill contract đầy đủ; `itinerary-planning` là bắt buộc.

## 9. Các quyết định triển khai

Xem [danh sách quyết định](decisions.md). D-12 chỉ ghi các lệnh đã chạy thành công; dev/lint/eval/build vẫn chưa xác định cho đến khi phần triển khai tương ứng sẵn sàng.

<!-- UC-03 retrieval experiment approved 07/12/2026 -->
UC-03 hỗ trợ ba cấu hình retrieval: `RAG_RETRIEVAL_MODE=dense` mặc định giữ baseline; `hybrid_bm25_rrf` kết hợp dense/BM25 bằng RRF; `hybrid_bm25_rrf_rerank` thêm cross-encoder BGE đa ngôn ngữ local CUDA/FP16 trên RRF top 20. Cả ba trả top 5 mỗi POI, giữ nguyên generation/citation checker. Cấu hình 3 cần extra `rerank-gpu`, model revision cố định trong cache ngoài repo và GPU NVIDIA tương thích; không fallback CPU hoặc cấu hình khác. Chỉ chọn cấu hình trong tiến trình muốn chạy; không đổi corpus, generation provider, API hoặc ngưỡng benchmark. Chi tiết và giới hạn tại [thiết kế RAG](../design/rag.md#ba-cấu-hình-retrieval-uc-03).

UC-03 evaluator `uc03-2.5.0` ghi lỗi chấm có cấu trúc và chọn đoạn answer nguyên văn bằng ID; sửa ID không thay boolean đã chấm; không đổi fixture/gold/ngưỡng hoặc pipeline production. Cấu hình 3 hiện là thử nghiệm, chưa đạt release gate. Team quyết định việc merge độc lập với việc nghiệm thu UC03; chi tiết tại hướng dẫn eval.
