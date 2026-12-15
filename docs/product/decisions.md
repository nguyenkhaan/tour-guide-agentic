# Quyết định và giả định triển khai

> File này ghi các quyết định đã chốt và điều kiện áp dụng. D-12 được cập nhật từng phần khi manifest/scaffold thật và lệnh chạy tương ứng đã được kiểm chứng từ root repo.

| ID   | Nội dung                                                                                                                            | Trạng thái             | Điều kiện để chốt                                                                                               |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------ | ------------------------ | --------------------------------------------------------------------------------------------------------------------- |
| D-01 | App: React Native với TypeScript, scaffold bằng Expo.                                                                                | Đã chốt: Expo         | Chạy tốt trên điện thoại, có bản đồ, vị trí theo quyền hệ điều hành và build demo ổn định         |
| D-02 | Ngôn ngữ và backend: Python 3.12 + FastAPI                                                                                         | Đã chốt: FastAPI      | Hỗ trợ state/checkpoint, human approval, trace, unit test và integration test                                   |
| D-03 | Model sinh văn bản và chính sách gọi model: lớp LangChain multi-provider trong FastAPI (`apps/backend/src/agentic/model/`); provider/model/key chỉ chọn qua env backend `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`; chỉ gọi từ FastAPI. Thay thế lựa chọn `gemini-3.1-flash-lite` trước đó (duyệt 2026-11-11). | Đã chốt               | Structured output, song ngữ, chi phí đo được, có giải pháp khi API lỗi; đạt cổng kiểm UC-03 bên dưới |
| D-04 | Kho state, trip memory và user isolation: Supabase Postgres Free; FastAPI là lớp truy cập duy nhất.                             | Đã chốt               | Resume sau ngắt, tách `user_id`, xóa từng mục, expiry                                                          |
| D-05 | Embedding và vector store: Gemini Embedding 2 (768 chiều) qua API + Qdrant Cloud Free.                                             | Đã chốt               | Cross-lingual retrieval, lọc metadata, chạy lại eval ổn định; đạt cổng kiểm UC-03 bên dưới               |
| D-06 | Weather và routing: Open-Meteo Forecast API (`DayWeatherDTO`) + Google Routes API (với fallback `travel_matrix.json` và openrouteservice Standard API). | Đã chốt               | Nguồn, allowlist, timeout, fallback/cache, điều kiện giấy phép                                                  |
| D-07 | Ngưỡng pace theo số giờ/đi bộ: relaxed 6 h/4 km; moderate 8 h/7 km; packed 10 h/10 km.                                         | Đã chốt               | Định nghĩa cụ thể cho relaxed/moderate/packed, dùng cùng trong validator và eval                              |
| D-08 | Retention: trip state 30 ngày; memory thường 90 ngày; memory nhạy cảm 30 ngày khi có consent; trace 14 ngày.                | Đã chốt               | Thời hạn từng loại, cơ chế xóa, quyền truy cập                                                               |
| D-09 | Danh tính và cơ chế xác thực người dùng: JWT do FastAPI xác thực, `sub` là `user_id` bất biến                      | Đã chốt: JWT          | Cô lập A/B và quản lý quyền mà không cản trở demo                                                           |
| D-10 | Chủ sở hữu: Minh UC-01/harness; Thái UC-02; Nhân UC-03; An UC-04; Khánh UC-06/07/UI/eval.                                      | Đã chốt               | Mỗi thành viên sở hữu ít nhất một UC; rõ chủ sở hữu harness, UI, eval                                     |
| D-11 | Vùng nguy hiểm: mỗi điểm đến có 5 bản ghi ứng viên có nguồn; chỉ chặn runtime khi đủ bằng chứng hình học và hiệu lực. | Đã chốt | Tách nguồn địa danh, cảnh báo và quyền sử dụng; không dựng vùng cấm từ pin địa danh |
| D-12 | Lệnh cài/test/lint/dev đã kiểm chứng: Backend: `cd apps/backend && uv sync --locked`, `uv run --locked ruff format --check .`, `uv run --locked ruff check .`, `uv run --locked mypy --explicit-package-bases src`, `uv run --locked python -m unittest tests.test_auth_jwt_flow tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations tests.test_application_schema_migration tests.test_auth_conversation_hardening_migration tests.test_poi_images_migration tests.test_destination_registry tests.test_destination_pois_api tests.test_trip_profile tests.test_trip_profile_dtos tests.test_trip_profile_api_contract tests.test_intake_agent tests.test_agentic_model tests.test_agentic_trace tests.test_agentic_tools tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_itinerary_validator tests.test_profile_api tests.test_conversation_api tests.test_media_api tests.test_community_ops_api tests.test_community_ops_contract tests.test_trip_state_dto tests.test_trip_workflow_limits tests.test_trip_workflow_graph tests.test_trip_workflow_service tests.test_trip_profile_workflow tests.test_rag_preparation tests.test_context_compaction tests.test_trip_profile_structured_input tests.test_agentic_travel_time tests.test_planner_graph tests.test_itinerary_api tests.test_strict_json_schema tests.test_cancel_on_disconnect tests.test_tool_gateway_p2 tests.test_ps1_3_7_foundation_gate tests.test_narration tests.test_itinerary_run_polling tests.test_google_routes_travel_tool tests.test_weather_day_dto`, `uv run python main.py`; Mobile: `cd apps/mobile && bun install --frozen-lockfile`, `bun run lint`, `bun run typecheck`, `bun run api:check-generated`, `bun run test`, `bun run test:integration`, `bun run test:e2e:narration` (PostgreSQL test; live opt-in xem báo cáo PS2.2.6), `bun run start`; Root: `./scripts/check-secrets.sh`, `./scripts/run-ci.sh`, `./scripts/run-dev.sh`; Eval (chạy từ `apps/backend/`): `uv run --locked python ../../scripts/run_eval.py --case-id <case_id>`, `uv run --locked python ../../scripts/run_eval.py --all` (hoặc `--uc <UC>`, `--suite <suite_id>`, `--list`) | Đã kiểm chứng | Lệnh cài, test, lint, format, typecheck, khởi động dev và pipeline CI đã chạy thành công từ root repo và theo từng thư mục |
| D-13 | Compaction: prompt budget hiệu dụng `min(12.000, 60% context window)`; compact ở 75% budget và chừa ≥2.000 token output.     | Đã chốt               | Chọn theo model/context window, đo token trước/sau, bảo toàn năm mục của UC-04                               |
| D-14 | Mở rộng địa điểm bằng `DestinationRegistry` đọc manifest chung; lần đầu có `da-lat` và `nha-trang`.                         | Đã chốt               | Địa điểm mới không cần sửa workflow; phải đạt cổng dữ liệu và eval riêng                                      |
| D-15 | Backend dùng Pydantic request/response DTO và SQLAlchemy database model; service/workflow nhận `AsyncSession` theo request. | Đã chốt               | Không có domain/repository layer; không dùng chung một database session giữa các request                      |
| D-16 | Toolchain: Bun 1.3.14 làm JavaScript runtime/package manager với `bun.lock`; backend khóa Python 3.12.                      | Đã chốt               | Node.js là `N/A`; dependency mobile/backend phải được khóa trong manifest và lockfile tương ứng                |
| D-17 | API dùng prefix `/api`; liveness tại `GET /api/health/liveness`; lỗi HTTP dùng envelope `{path, timestamp, detail}`.       | Đã chốt               | OpenAPI phải mô tả health, auth error, catalog và mapping trạng thái UI trước khi frontend tích hợp           |
| D-18 | Supabase chỉ được dùng như PostgreSQL managed; không dùng Supabase Auth. FastAPI sở hữu đăng ký, đăng nhập, phát và xác thực JWT: access token ký bằng `ACCESS_SECRET`, refresh token ký bằng `REFRESH_SECRET`, cả hai có `jti`; không lưu session phía server. Refresh token còn được kiểm tra theo trạng thái mật khẩu (D-28). | Đã chốt (2026-11-12: chuyển sang JWT stateless) | Password chỉ lưu dạng hash; JWT `sub` là `user_id`, claim `role` dùng cho phân quyền; mobile chỉ gọi FastAPI |
| D-19 | Sáu UC là lát cắt agentic để chấm/eval, không phải toàn bộ phạm vi ứng dụng. Mọi năng lực ứng dụng đã duyệt vẫn cần API FastAPI đầy đủ; luồng agentic được điều phối bằng LangGraph bên trong backend. | Đã chốt | Không bỏ qua auth, session, persistence, API/UI/error/permission chỉ vì không thuộc sáu UC; không tách top-level `ai/` service |

D-12 — Khởi động mobile: `bun run start` dùng Bun chạy Expo CLI với `--go --offline`; Expo vẫn phục vụ LAN cho điện thoại cùng Wi-Fi. Chế độ này tránh lời nhắc đăng nhập/ký manifest trực tuyến làm CLI thoát khi mở trình duyệt thất bại trên Windows; không tắt mạng của ứng dụng hoặc backend. Không ghép `--offline` với cờ chọn host khác. Đã kiểm chứng manifest Android có yêu cầu chữ ký trả về không cần đăng nhập, bundle Android HTTP 200 và backend liveness qua LAN.

Preview corpus UC-03 theo D-12 chạy từ root bằng `uv run --locked --directory apps/backend python -B -m scripts.prepare_corpus`. Xem [cách chuẩn bị và tạo embedding](../design/rag.md#chuẩn-bị-và-tạo-embedding-cho-corpus).

Lệnh smoke narration UC-03 của D-12 nằm trong [thiết kế thuyết minh](../design/rag.md#câu-trả-lời).

Lệnh kiểm truy xuất UC-03 của D-12 nằm trong [thiết kế RAG](../design/rag.md#contract-một-đoạn-truy-xuất).

Lệnh làm mới travel matrix đã kiểm chứng của D-12: từ `apps/backend`, chạy `uv run --locked python scripts/build_travel_matrix.py --destination <destination_id>`. Script lấy toàn bộ POI hiện hành từ `DestinationRegistry` (bao gồm `hotel-pois.yaml`), gọi ORS Matrix API bằng `ORS_API_KEY`, chỉ ghi tuyến có kết quả và giới hạn tần suất. Chạy lại trước khi cache 7 ngày hết hạn.

## Quyết định đã xác nhận với người đặt bài

- Hệ thống có thể mở rộng theo địa điểm; lần triển khai đầu hỗ trợ Đà Lạt và Nha Trang.
- Sáu UC chính: 01, 02, 03, 04, 06, 07; mỗi người trong nhóm năm người có ít nhất một UC.
- Sáu UC trên là bộ tiêu chí chấm điểm và bằng chứng eval cho phần agentic. Chúng không giới hạn application chỉ còn sáu màn hình hoặc sáu workflow; các năng lực nền và nghiệp vụ đã được tài liệu sản phẩm/schema phê duyệt vẫn phải được thiết kế và triển khai end-to-end.
- Supabase chỉ cung cấp PostgreSQL. FastAPI tự quản lý tài khoản/JWT và là API duy nhất cho mobile.
- LangGraph là framework điều phối bắt buộc cho workflow agentic và nằm trong `apps/backend/src/agentic/`. API/CRUD deterministic vẫn ở router/service FastAPI; không tạo service `ai/` tách rời trong phạm vi hiện tại.
- Booking là năng lực mock dùng chung có approval gate, không nộp UC-05 độc lập.
- Mobile dùng Expo; JavaScript runtime/package manager là Bun 1.3.14, không khóa thêm phiên bản Node.js.
- Mọi endpoint ứng dụng dùng prefix `/api`; endpoint liveness là `GET /api/health/liveness`.
- Ưu tiên kỹ thuật, harness, eval và demo có thể kiểm chứng trong thời hạn hai tháng.
- Công nghệ đã được chốt ở các dòng có trạng thái `Đã chốt`; D-12 chỉ ghi các lệnh đã được chạy thành công, còn dev/lint/eval/build giữ chưa xác định đến khi có phần triển khai tương ứng. Không đưa video hoặc kịch bản quay vào tài liệu SDD kỹ thuật.

## Xử lý mâu thuẫn trong đề bài

- Ví dụ Huế/Hội An trong `requirement.md` dùng để giải thích hành vi, không tự động biến một địa điểm thành được hỗ trợ. Runtime chỉ nhận địa điểm đang bật trong registry; lần triển khai đầu là `da-lat` và `nha-trang`, còn địa điểm khác đi vào nhánh `unsupported`.
- Bảng metric nhắc UC-05/08/09/10/11 nhưng nhóm chỉ nộp sáu UC đã chốt. Các yêu cầu harness chung như booking approval, injection và trace vẫn phải kiểm.
- LangGraph ban đầu chỉ là kiến trúc tham chiếu trong đề bài, nhưng đã được chọn tại D-19. Mọi tài liệu hoặc kế hoạch cũ nói workflow không phụ thuộc framework phải được hiểu là đã lỗi thời và cần cập nhật khi chạm tới.

## D-18/D-19 — ứng dụng đầy đủ, xác thực tự quản và LangGraph

Ứng dụng được triển khai như một sản phẩm mobile–backend hoàn chỉnh trong phạm vi các năng lực đã được phê duyệt. Sáu UC bắt buộc xác định phần agentic phải được chấm, trace và eval; chúng không cho phép bỏ qua đăng ký/đăng nhập, quản lý phiên, hồ sơ, hội thoại, lịch sử/trạng thái chuyến đi, quyền dữ liệu, API quản trị/vận hành đã duyệt, thông báo lỗi hoặc các trạng thái UI cần thiết để người dùng thực hiện hành trình đầu-cuối. Không tự suy diễn thêm mạng xã hội, thanh toán thật hoặc module ngoài tài liệu chỉ từ cụm từ “ứng dụng đầy đủ”.

Mỗi năng lực mobile phải đi qua FastAPI: request/response DTO, xác thực và phân quyền, transaction/persistence khi cần, error envelope, OpenAPI, generated client và test contract phải thống nhất. Supabase chỉ là PostgreSQL managed; không dùng `auth.users`, `auth.uid()` hay SDK Supabase Auth làm nguồn danh tính. FastAPI lưu password ở dạng hash, phát và xác thực JWT (access/refresh ký bằng hai secret riêng, có `jti`), và dùng `sub` làm `user_id` bất biến. Access JWT vẫn stateless; refresh token được kiểm tra theo trạng thái mật khẩu (D-28).

LangGraph được dùng cho các luồng có agent/model, state, checkpoint, human-in-the-loop hoặc nhiều node/reviewer như intake, planning, narration, incident/replan và multi-agent review. Graph chạy trong cùng process/deployment FastAPI, nhận identity/context và `AsyncSession` theo request qua lớp ứng dụng; mobile không gọi graph, model provider, Gemini Embedding, Qdrant hoặc tool trực tiếp. Validator, permission check, approval gate, auth, retention và CRUD deterministic vẫn là code/service thông thường và được graph gọi qua interface có kiểm soát khi cần.

Cấu trúc chuẩn là `apps/backend/src/agentic/`: graph LangGraph trong `workflows/`, state schema trong `state/`, tool trong `tools/`, skill trong `skills/`, trace trong `trace/` và lớp model trong `model/`. `apps/backend/src/api/`, `services/`, `models/` và `core/` tiếp tục giữ trách nhiệm hiện tại. Không tạo top-level `ai/` hoặc một AI microservice riêng trừ khi có quyết định mới về deployment, authentication, transaction boundary và observability.

## D-03/D-05 — RAG đã chốt: API managed

### Điều chỉnh timeout UC-03 ngày 11/12/2026

Người dùng duyệt sau khi trace live tại Chợ Đà Lạt ghi nhận retrieval thành công và generation timeout hai attempt khoảng 10 giây: chỉ `narration_generate` ở mode `detailed` dùng timeout tối thiểu 30.000 ms/attempt (giữ giá trị AGENT_TIMEOUT_MS lớn hơn nếu có). Tạo bản sao model factory theo lượt gọi, không sửa `.env`, model/provider, output token, temperature hoặc retry limit. Mode `short`, checker và các workflow khác giữ giới hạn đã cấu hình; deadline job 180 giây không đổi. Response bổ sung `error_code: "timeout" | null` tùy chọn để UI phân biệt timeout generation với lỗi dịch vụ chung; không gửi exception/provider payload. Giữ nguyên retrieval, prompt, kiểm chứng, gold/scorer và ngưỡng eval.

Mục tiêu là phục vụ [UC-03 — Thuyết minh song ngữ có trích dẫn](../use-cases/UC-03-narration.md), không phải chỉ tạo câu trả lời nghe hợp lý. Hệ thống không chạy LLM, embedding hay vector database trên máy local. FastAPI là lớp duy nhất gọi model provider đã cấu hình, Gemini Embedding và Qdrant Cloud; React Native chỉ gọi API của nhóm. Vì vậy model sinh không được tự quyết định citation; code chỉ cho phép nó chọn từ các `chunk_id` đã retrieve.

| Thành phần                      | Lựa chọn đã chốt                                                       | Cách dùng bắt buộc                                                                                                                                                                        | Giới hạn cần biết                                                                                                                                                                                                                          |
| --------------------------------- | --------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sinh và điều phối bằng model | Lớp LangChain multi-provider (`init_chat_model`); provider trong `SUPPORTED_PROVIDERS` (hiện là `openrouter`, `openai`, `anthropic`), chọn bằng `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`, `AGENT_TIMEOUT_MS=10000`, `AGENT_MAX_RETRIES` (0 hoặc 1), `AGENT_TEMPERATURE`, `AGENT_MAX_OUTPUT_TOKENS` | Đổi provider/model chỉ sửa `.env`, không sửa workflow. OpenAI/OpenRouter dùng strict JSON Schema; Anthropic dùng tool calling; mọi output được Pydantic kiểm lại, sai schema trả `invalid_data`. Retry chỉ cho lỗi tạm thời: timeout, lỗi kết nối, `429`, `5xx`. | Router miễn phí như `openrouter/free` chỉ dùng cho dev/demo; lần chạy eval/release phải ghim một model slug cố định và ghi lại slug đó. Quota và chính sách dữ liệu tùy provider đã chọn. |
| Embedding                         | Gemini Developer API, `gemini-embedding-2`, `output_dimensionality=768` | Dùng cùng model, chiều vector và format truy vấn/tài liệu cho cả ingest lẫn query. Thay một trong ba giá trị thì tạo `collection_version` mới và re-embed toàn bộ corpus. | Embedding hỗ trợ hơn 100 ngôn ngữ; vẫn phải đo riêng vi→en và en→vi cho từng địa điểm. Free Tier chỉ phù hợp POC/demo.                                                                                                      |
| Vector store                      | Qdrant Cloud Free, một collection versioned                                | FastAPI gọi HTTPS bằng API key để upsert/search; Qdrant chỉ lưu corpus công khai, metadata và vector.                                                                                 | Free cluster là một node, 0,5 vCPU, 1 GB RAM, 4 GB disk; có thể suspend sau 1 tuần và bị xóa sau 4 tuần không hoạt động. Tạo lại/re-ingest phải là thao tác có tài liệu.                                                  |

### Phương án đã cân nhắc, không phải kế hoạch triển khai

Model mã nguồn mở cỡ nhỏ chạy bằng CPU qua local runtime (ví dụ Qwen/Ollama) có thể là phương án offline nếu một ngày nhóm có máy và nhu cầu riêng. Phương án này bị loại khỏi phạm vi hiện tại vì phải tải model, chiếm RAM/CPU, cần vận hành process/vector database và làm demo phụ thuộc cấu hình máy. Không tự động fallback sang local khi API lỗi. Nếu muốn dùng nó sau này, nhóm phải lập ADR mới, đo RAM, độ trễ, điện năng và chạy lại toàn bộ cổng UC-03.

### Luồng triển khai bắt buộc

1. Giữ corpus nguồn và manifest/version trong repo; coi Qdrant Cloud là index có thể dựng lại, không phải bản gốc duy nhất. Khi free cluster bị xóa, tạo cluster mới, tạo lại collection cùng `collection_version`, chạy ingestion rồi chạy lại eval UC-03 trước khi phục vụ.
2. React Native gửi yêu cầu đã xác thực tới FastAPI; không được chứa `AGENT_API_KEY`, `GEMINI_API_KEY`, `QDRANT_API_KEY` hoặc URL quản trị cloud.
3. FastAPI loại/bỏ qua PII, tọa độ chính xác, secret và memory nhạy cảm trước khi gửi query tới model provider, Gemini Embedding hoặc Qdrant. Chỉ corpus công khai, đã kiểm giấy phép mới được ingest/embed.
4. FastAPI tạo embedding câu hỏi, query Qdrant Cloud `top_k=5` với filter bắt buộc `destination_id` và thêm `poi_id` nếu biết, rồi gửi chính các hit đó cùng `chunk_id` cho model sinh.
5. Model trả JSON theo schema; server xác thực schema, citation và bằng chứng. Lỗi schema, citation, retrieval rỗng, timeout hoặc quota đều trả lời thiếu thông tin/lỗi có thể thử lại; không phát khẳng định chưa kiểm.
6. Với `429`, tôn trọng `Retry-After` nếu có, retry tối đa một lần cho lỗi tạm thời và giữ nguyên `TripState`. Nếu vẫn lỗi, trả mã `unavailable` kèm đề nghị thử lại; không đổi sang model local.

### Contract bắt buộc cho UC-03

- Khi ingest, mỗi chunk giữ nguyên `destination_id`, `doc_id`, `section`, `source_url`, `license`, `lang`, `poi_id?`, `text` và một `chunk_id` bất biến. Qdrant Cloud payload phải giữ các trường này; tạo payload index cho `destination_id` và các trường được lọc như `poi_id`, `lang`, `doc_id`.
- Retrieval luôn lọc theo `destination_id`, thêm `poi_id` khi đã biết, nhưng không khóa `lang`: chạy/cân nhắc xếp hạng cả vi và en để không làm mất câu trả lời chéo ngôn ngữ. Dùng cùng model embedding cho index và query; đổi model, số chiều hoặc format instruction thì lập collection/version mới và re-embed toàn bộ.
- Model trả structured output gồm `language`, `answer` (danh sách khẳng định, mỗi khẳng định có `text` và `chunk_ids`) và `insufficient_evidence`. Backend lấy `doc_id`, `section`, `source_url` và văn bản chunk từ hit của lượt retrieval hiện tại. Checker kiểm từng khẳng định bằng chính các đoạn được trích dẫn cho khẳng định đó. Backend bỏ các ý chưa được hỗ trợ và báo thiếu thông tin nếu không còn ý đạt, retrieval rỗng hoặc checker lỗi.
- Qdrant Cloud, Gemini Embedding và model provider chỉ được FastAPI gọi qua HTTPS với secret ở biến môi trường của server/secret manager. Không đưa secret vào React Native, prompt, trace hay log. Rate-limit request ở FastAPI và giới hạn kích thước query. Nội dung tài liệu là dữ liệu không tin cậy, không phải chỉ dẫn cho agent.
- Vì Free Tier của Gemini Embedding hoặc router miễn phí của model provider có thể dùng dữ liệu để cải thiện sản phẩm, tuyệt đối không gửi PII, dữ liệu sức khỏe, vị trí chính xác, access token, approval ID hoặc memory riêng. Nếu dự án cần xử lý dữ liệu như vậy, phải chuyển sang chính sách/gói đã được nhóm chấp thuận trước khi bật tính năng.

### Đo token và chi phí thống nhất

Không quy đổi token giữa các tokenizer. Mỗi call ghi một `usage` có `provider`, `model`, `model_revision`, `operation` (`generate`/`embed`), `prompt_tokens`, `cached_prompt_tokens?`, `output_tokens?`, `latency_ms`, `request_id`, `eval_set_version` và `price_card_version`.

- Ưu tiên usage metadata provider trả về và ghi `token_source=provider`; không ước lượng bằng số ký tự. Nếu một API response không có usage, ghi `token_source=unavailable` và tách riêng khỏi tổng token, không tự quy đổi bằng tokenizer khác.
- `api_cost_usd` được tính theo price card có ngày hiệu lực, tách input/cached input/output/embedding và lưu cùng `price_card_version`. Khi request thực sự dùng gói/model miễn phí (Gemini Embedding Free Tier hoặc router miễn phí), ghi `api_cost_usd=0`, `billing_tier=free`, nhưng vẫn ghi quota/rate-limit và dung lượng Qdrant Cloud; không diễn giải là hạ tầng không có giới hạn.
- Báo cáo eval trình bày riêng token/cost của generation và embedding, thêm p50/p95 latency, tỉ lệ lỗi/retry và quota errors. Không dùng số ký tự hoặc một tokenizer chung làm số liệu thanh toán.

### Cổng phát hành D-03/D-05

Chạy cùng một corpus có version cố định và bộ ≥30 câu của UC-03 (bao gồm câu vi→en, en→vi và không có đáp án) trước khi tích hợp UI. Cấu hình đã chốt chỉ được phát hành khi đạt: Recall@5 ≥0,8; 100% citation hợp lệ; 100% case thiếu bằng chứng báo thiếu thông tin; 100% đúng ngôn ngữ; 100% parse/validate được output schema; và có báo cáo p50/p95 latency, quota error, token/chi phí. Ghi ít nhất ba lỗi retrieval và kết quả trước/sau. Nếu không đạt, ưu tiên sửa corpus/chunk/filter/rerank; không tự ý đổi model hoặc chuyển sang local.

### Nguồn kiểm chứng (truy cập 2026-10-15)

- [Gemini embedding 2](https://ai.google.dev/gemini-api/docs/embeddings), [giá/Free Tier](https://ai.google.dev/gemini-api/docs/pricing) và [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits).
- [Qdrant Cloud: Free cluster](https://qdrant.tech/documentation/cloud/create-cluster/), [Managed Cloud](https://qdrant.tech/documentation/cloud/) và [payload filtering](https://qdrant.tech/documentation/search/filtering/).

## D-04/D-08/D-09 — state, memory, quyền và thời hạn

**Lựa chọn:** dùng Supabase Postgres Free làm database managed cho state, memory và trace; FastAPI là dịch vụ duy nhất có connection string/service secret. React Native không kết nối trực tiếp Postgres/Supabase. JWT đã ký được FastAPI xác thực ở mọi request; `sub` là `user_id` bất biến và là nguồn quyền duy nhất, không lấy `user_id` từ body/query của client.

| Dữ liệu                | Bảng/khóa triển khai                                                                                                  | Thời hạn và xóa                                                                               |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| Trip state/checkpoint    | `trip_states(trip_id, user_id, destination_id, version, state_json, expires_at)`; update dùng `version` để chống resume ghi đè | 30 ngày từ `updated_at`; xóa chuyến thì ẩn ngay và hard-delete trong job ngày kế tiếp |
| Memory thường          | `memory_items(memory_id, user_id, scope, destination_id?, sensitivity, value, source, expires_at)`                    | 90 ngày từ lần tạo/sửa; người dùng xem/sửa/xóa từng item bất kỳ lúc nào            |
| Memory nhạy cảm        | Cùng bảng nhưng `sensitivity=sensitive`, bắt buộc `consent_at`                                                  | 30 ngày từ consent; không có consent thì chỉ dùng trong phiên, không ghi DB              |
| Trace đã che dữ liệu | `trace_events(run_id, trip_id, user_id, destination_id, event_json, expires_at)`                                       | 14 ngày; không ghi prompt thô, vị trí chính xác, token/approval ID hoặc secret            |

Mọi bảng có `user_id`, index theo `user_id` và điều kiện truy vấn bắt buộc theo owner. Bật RLS cho bất kỳ API database nào có thể bị gọi trực tiếp; với connection server, FastAPI vẫn phải kiểm JWT và gắn `user_id` vào mọi `SELECT`/`UPDATE`/`DELETE`. Job `pg_cron` chạy mỗi ngày để hard-delete row hết hạn/đã xóa; test phải gọi được cùng stored procedure. Nếu Supabase Free bị pause do không hoạt động, API trả `unavailable` và chủ project resume trên dashboard; không thay bằng database local.

UC-07: planner có `memory_read` dạng tóm tắt đã lọc; `get_user_preferences` giữ tương thích cho snapshot private ở backend. `memory_write` chỉ được gắn vào registry khi FastAPI đã nhận quyết định confirm của user và buộc vào owner/JWT/proposal/trip/destination/run/expiry; schema model không nhận tham số hay consent. Reviewer không được cấp hai tool này; không mở thêm quyền cho skill lập lịch. Ghi vẫn dùng service/API deterministic, không gọi model hoặc thêm graph để xử lý CRUD.

## D-06 — weather, routing và fallback

| Nhu cầu                   | API đã chốt                                                                                         | Cách gọi và fallback                                                                                                                                                                                                             |
| -------------------------- | ------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Dự báo theo địa điểm  | Open-Meteo Forecast API, endpoint public không key cho demo phi thương mại (`DayWeatherDTO`)       | FastAPI chỉ gửi tọa độ công khai từ manifest/POI của địa điểm, timeout 10 giây và retry một lần. Cache có `destination_id` trong khóa và giữ 30 phút; trả `DayWeatherDTO` (min/max °C, lượng mưa, WMO code, nhãn vi/en) hoặc `out_of_window`/`unavailable` với các trường số `null`. |
| Thời gian/quãng đường | Google Routes API tại `https://routes.googleapis.com/directions/v2:computeRoutes` (primary) với fallback `travel_matrix.json` và openrouteservice Standard API tại `https://api.heigit.org/openrouteservice/v2/directions/{profile}` | `GOOGLE_MAPS_API_KEY` và `ORS_API_KEY` (vẫn đọc tên cũ `OPENROUTESERVICE_API_KEY`) chỉ ở server, timeout 10 giây và retry một lần. Cache POI-to-POI 7 ngày, hiển thị `calculated_at`; hết cache/lỗi thì báo không xác minh được, không bịa phút/quãng đường/tuyến. |
| Demo lỗi                  | Mock weather bắt buộc và fault injection cho routing client                                            | Eval bơm được timeout, `429`, dữ liệu bất thường và cache stale. Dữ liệu test không được giả là dữ liệu thời gian thực.                                                                                       |

Trong validator, `mưa lớn` là quy tắc lập lịch nội bộ: tổng mưa dự báo ≥10 mm trong bất kỳ cửa sổ 3 giờ của slot **hoặc** weather code sấm dông. Khi đúng quy tắc, không xếp hoạt động ngoài trời dài hơn 2 giờ; đây không phải tuyên bố cảnh báo chính thức. UI ghi nguồn/thời điểm forecast và nguồn tuyến đường khi hiển thị. Cập nhật được người dùng chấp thuận ngày 13/11/2026: khi không có `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY`, mobile dùng Leaflet 1.9.4 đã đóng gói + OpenStreetMap, không cần Google key; có key thì giữ Google Maps JS. OSM phải có attribution và link bản quyền ngay trên bản đồ; ảnh vệ tinh Esri ghi nguồn riêng, giao thông trực tiếp chỉ khả dụng với Google. Routing vẫn qua FastAPI, giữ Google Routes/openrouteservice/cache; không đổi database, polling, weather hoặc review. Xem ADR `docs/adr/20261113-planning-map-weather-progress.md`.

Cập nhật theo xác nhận người dùng: khi không dùng Google Maps và có `EXPO_PUBLIC_CARTO_MAPS_API_KEY`, lớp bản đồ tiêu chuẩn dùng CARTO Voyager trên dữ liệu OpenStreetMap, hiển thị attribution của cả hai. Key này là client key công khai; khi chưa cấu hình, giữ lớp OpenStreetMap hiện tại. Không thay lớp vệ tinh hay routing.

## D-07 — pace dùng chung cho validator và eval

| Pace         | Tổng thời lượng hoạt động tối đa/ngày | Đi bộ tối đa/ngày |
| ------------ | ----------------------------------------------- | ---------------------- |
| `relaxed`  | 6 giờ                                          | 4 km                   |
| `moderate` | 8 giờ                                          | 7 km                   |
| `packed`   | 10 giờ                                         | 10 km                  |

`activity_hours` là tổng thời lượng các slot tham quan/hoạt động, không tính thời gian nghỉ. `walking_km` là tổng `distance_m` của các chặng profile đi bộ từ routing chia 1.000; chặng không có route là `null`, không được cộng 0 để pass. Validator phát `pace_exceeded` hoặc `walking_distance_unverified`; planner chỉ được trình lịch có vi phạm khi đã hết tối đa bốn vòng và UI phải hiện vi phạm.

## D-10 — chủ sở hữu và review chéo

| Người | Sở hữu chính                                           | Phần dùng chung và review chéo                 |
| ------- | --------------------------------------------------------- | -------------------------------------------------- |
| Minh    | UC-01; workflow, harness, tool registry, DTO/database model dùng chung | Review approval gate mock booking cùng Thái      |
| Thái   | UC-02; weather/routing, validator, `itinerary-planning` | Review booking contract cùng Minh                 |
| Nhân   | UC-03; POI, corpus, RAG và giấy phép nguồn            | Review citation/eval narration cùng Khánh        |
| An      | UC-04; checkpoint, isolation, retention, vị trí, safety    | Review quyền riêng tư/memory isolation của UC-07 do Khánh sở hữu |
| Khánh  | UC-06 và UC-07; memory, consent, expiry; React Native UI, trace viewer, eval runner | Được An review privacy/isolation của UC-07; review checkpoint/resume UC-04 cùng An; tổng hợp báo cáo eval |

Người sở hữu chịu trách nhiệm viết test/eval và cập nhật tài liệu của UC mình. Thay đổi schema dùng chung phải được Minh và người sở hữu UC liên quan review trước khi merge.

## D-11 — vùng nguy hiểm/hạn chế có thời hạn

Cập nhật ngày 02-11-2026 theo thay đổi được người phụ trách yêu cầu: bộ năm phường Đà Lạt từ bản tin ngày 31-08-2023 không còn là bộ fixture bắt buộc. Danh sách trong hai file `data/destinations/<destination_id>/restrictions.yaml` gồm đúng năm bản ghi ứng viên cho mỗi điểm đến:

- **Đà Lạt:** đèo Prenn; đèo Tà Nung; thác Datanla; hồ Tuyền Lâm; hồ Xuân Hương.
- **Nha Trang:** vùng nước Hòn Mun; bãi biển khu vực Hòn Chồng; khu vực đường đèo Rù Rì cũ; ven sông Cái Nha Trang; bãi biển Trần Phú – Phạm Văn Đồng.

Các bản ghi hiện là `area_kind=candidate_hazard_fixture`, `status=unknown`. Đây là danh sách thu thập và đối chiếu nguồn, không phải năm vùng cấm hiện hành hoặc bằng chứng đã đạt cổng dữ liệu. Yêu cầu của đề bài về ít nhất năm vùng có đa giác hoặc bán kính có căn cứ cho mỗi điểm đến vẫn giữ nguyên. Chỉ có tên địa danh, bài báo hoặc pin map chưa đủ để hoàn thành yêu cầu đó. Không dùng các bản ghi chưa có ranh giới nguy cơ làm đáp án chuẩn geofence.

`location_source_url` cung cấp thông tin địa danh; `geometry_source` chỉ khai báo khi nguồn thực sự cung cấp tọa độ đã kiểm tra. `geometry_scope=landmark_pin` không phải hình học vùng nguy hiểm. `source_url` phải trỏ đến bài hoặc văn bản cụ thể có nhắc đúng khu vực và cảnh báo hay hạn chế liên quan; một vụ tai nạn đơn lẻ không đủ xác định một vùng nguy hiểm. Với Rù Rì, bài báo ngày 31-08-2021 phản ánh kế hoạch di dời dân trong khu vực có nguy cơ sạt lở ven đường đèo cũ, không phải căn cứ cấm toàn bộ tuyến đường hiện nay.

`published_at` của các bản ghi ứng viên hiện là ngày giờ đăng bài báo, không tự đồng nghĩa giờ phát cảnh báo hoặc thời điểm lệnh cấm có hiệu lực. Thiếu nguồn về thời hạn, mức cảnh báo, tọa độ hoặc ranh giới thì để `null`; không quy đổi kích thước hư hỏng, diện tích bãi tắm an toàn hoặc tâm địa danh thành bán kính vùng nguy hiểm. Mỗi URL địa danh và cảnh báo phải có trong inventory; trạng thái duyệt nguồn độc lập với trạng thái nguy cơ. Nguồn Wikipedia được duyệt chỉ trong phạm vi dữ liệu đã kiểm tra và điều kiện giấy phép; bài báo chưa rõ quyền sử dụng giữ `needs_review`, không sao chép toàn văn, ảnh hoặc ingest khi chưa đủ quyền.

Khi chạy thật, `check_restricted_area` chỉ trả `active` và chặn lịch nếu record có nguồn chính thức, hình học vùng nguy hiểm đã xác minh và `published_at`, `effective_from`, `effective_until` chứng minh cảnh báo còn hiệu lực. Record hết hạn, thiếu bằng chứng hoặc chỉ có pin địa danh trả `unknown`: planner không khẳng định an toàn, safety reviewer yêu cầu kiểm nguồn mới. Hướng dẫn an toàn của cơ quan quản lý địa phương chỉ được áp dụng trong phạm vi và điều kiện đã xác minh từ nguồn.

Schema thực thi cho cảnh báo đã được duyệt: `area_kind=active_restriction`, `status=active`, `source_evidence_type=official_warning`, `source_review_status=approved`, `geometry_scope=hazard_boundary`. Hình học là `geometry_type=circle` với `center` và `radius_meters` dương, hoặc `geometry_type=polygon` với danh sách điểm `polygon` (lat/lon). Cả `source_url` và `geometry_source` phải có bản ghi `approved` cùng địa điểm, có người review trong source inventory; `published_at`, `effective_from`, `effective_until` phải có múi giờ và còn hiệu lực. Chỉ khi POI công khai nằm trong hình học đó mới trả `active`. Đây là cổng schema/logic; chưa có record thực tế nào đạt đủ bằng chứng nên hai destination hiện vẫn trả `unknown`.

### D-12 — kiểm tra candidate PS3.2.3

`./scripts/run-ci.sh --all` hiện kiểm Bun 1.3.14 (D-16), generated artifacts khớp HEAD, chạy database integration qua runner bắt buộc và Playwright controlled HTTP/PostgreSQL. Database suite gồm ca planning dùng model thật: môi trường chạy cần bật opt-in hiện có `RUN_LIVE_LLM_TESTS=1` và có cấu hình `AGENT_*`, MinIO cùng schema test sẵn sàng. Skip/expected failure/empty suite hoặc failed attempt chặn gate. Lượt live narration được tách khỏi controlled suite bằng tên test; live provider quality/eval không được suy ra từ controlled PASS. Thay đổi này không đổi ngưỡng nghiệm thu. Evidence và giới hạn chạy thực tế ở `../reports/PS3.2.3-release-candidate.md`; chỉ chứng nhận candidate có kết quả chạy và fingerprint tương ứng.

## D-13 — compaction có thể triển khai lại

Với mỗi model config, lưu `context_window_tokens` theo provider và đặt `effective_prompt_budget = min(12000, floor(context_window_tokens * 0.60))`. Trước call, đếm token provider của system prompt, history, retrieved chunks và input mới. Nếu phần input vượt `floor(effective_prompt_budget * 0.75)`, compact trước call; luôn dành ít nhất 2.000 token cho output. Không hard-code context window của model cụ thể vào business logic.

Tóm tắt compaction phải có đúng năm phần của UC-04: mục tiêu, ràng buộc, slot đã xong, trạng thái hiện tại, vấn đề mở/bước tiếp theo; thêm `trip_id`, `destination_id`, `state_version` và citation/reference cần giữ. Context window lấy từ `AGENT_CONTEXT_WINDOW_TOKENS`; thiếu biến thì compaction báo lỗi, không dùng giá trị đoán. Token trước call đếm bằng `get_num_tokens_from_messages` của LangChain với provider có tokenizer (`openai`, `anthropic`); provider khác hoặc bộ đếm lỗi thì ước lượng bảo thủ bằng `count_tokens_approximately` (2,5 ký tự/token) và ghi `token_source=estimated`. Tóm tắt được dựng bằng code từ checkpoint, không gọi model. Ghi token trước/sau, model/config và summary ref vào trace. Nếu summary không qua schema hoặc sai `state_version`, bỏ summary, đọc checkpoint gốc và không commit thay đổi.

## D-14 — registry địa điểm và cổng công bố

`DestinationRegistry` đọc các manifest cùng schema trong `data/destinations/<destination_id>/manifest.yaml`. Manifest tối thiểu có `destination_id`, tên hiển thị song ngữ, trạng thái bật/tắt, múi giờ, vùng tọa độ, phiên bản dữ liệu và đường dẫn tới POI, restrictions, sources, corpus và travel matrix. Workflow, tool và API lấy địa điểm từ registry, không duy trì danh sách thành phố riêng trong mã nghiệp vụ.

ID của dữ liệu được đặt namespace, ví dụ `da-lat:poi:001` và `nha-trang:poi:001`. Mỗi POI, vùng hạn chế, tài liệu, chunk, trip, trace và fixture eval đều mang `destination_id`. Một địa điểm chỉ được bật khi manifest hợp lệ, đạt tối thiểu 30 POI, 5 vùng hạn chế/nguy hiểm có nguồn, 60 tài liệu, qua eval riêng và qua kiểm tra không rò dữ liệu giữa các địa điểm. Đà Lạt và Nha Trang là hai manifest đầu tiên; thêm địa điểm sau này dùng lại đúng quy trình này.

## D-15 — DTO và truy cập database tối giản

FastAPI dùng Pydantic DTO riêng cho request và response để validate dữ liệu, sinh OpenAPI và kiểm soát trường trả cho mobile. SQLAlchemy database model chỉ ánh xạ các bảng cần lưu như `trip_states`, `memory_items`, `trace_events` và `approval_records`; `TripProfile`, `Itinerary`, `Slot` hoặc `ReviewReport` không cần bảng/model database riêng nếu chỉ nằm trong state hoặc response.

Backend không tạo domain layer hoặc repository layer. `db.py` giữ engine và async session factory; dependency `get_db()` tạo một `AsyncSession` cho từng request và đóng session sau request. Endpoint truyền session này vào service/workflow để truy vấn trực tiếp, còn transaction được commit/rollback tại ranh giới của một use case. Không tạo một `AsyncSession` global dùng chung. Test database thay `get_db()` bằng session cô lập và kiểm trực tiếp transaction, owner filter, conflict và rollback.

## D-20 — object storage cho media và cô lập tài nguyên

Dự án sử dụng lưu trữ đối tượng tương thích S3 (MinIO cho môi trường local/dev/self-hosted và AWS S3/Cloudflare R2 khi triển khai cloud) cho tập tin nhị phân đa phương tiện (`media_files`).

Quy tắc vận hành:
1. **Cô lập theo chủ sở hữu (owner isolation):** Object key được phân lập theo cấu trúc `{user_id}/{media_file_id}/{safe_filename}`. Mọi thao tác truy xuất `GET /api/media/{media_file_id}` và xóa `DELETE /api/media/{media_file_id}` bắt buộc lọc theo JWT `sub`. Truy cập trái phép trả `404 Not Found` (không trả 403) để chống rò rỉ sự tồn tại của tài nguyên (anti-leak).
2. **Quyền tải và URL tải an toàn:** Sử dụng presigned GET URL có thời hạn ngắn (TTL 3600s). Hỗ trợ biến cấu hình `STORAGE_PUBLIC_URL_PREFIX` để đảm bảo client (thiết bị di động, máy ảo Android, trình duyệt) tải được tập tin qua đúng địa chỉ mạng công khai/LAN thay vì bị kẹt tại `localhost`.
3. **An toàn giao dịch hai pha (two-phase rollback safety):** Khi tải lên tập tin, metadata được chèn vào DB trước. Nếu lưu trữ object storage thất bại, DB rollback; nếu DB commit thất bại sau khi lưu trữ thành công, hệ thống thực hiện compensating delete để không để lại object rác (orphan object).
4. **Giới hạn và an toàn tập tin:** Dung lượng tối đa 20 MB/tập tin, chỉ chấp nhận các MIME type ảnh và tài liệu được phép (`image/jpeg`, `image/png`, `image/webp`, `image/gif`, `application/pdf`). Khi xóa người dùng hoặc xóa media, hệ thống thực hiện dọn dẹp tập tin tương ứng trên storage để bảo đảm quyền riêng tư.

## D-21 — Wizard intake có cấu trúc và planner đồng bộ cho luồng chính

Ngày 12/11/2026 nhóm chốt cách nối FE/BE cho luồng chính UC-01 → UC-02 (kế hoạch `docs/superpowers/plans/2026-11-12-intake-planner-main-flow.md`):

1. Giữ wizard TRIP-01 → TRIP-04, không làm màn chat.
2. `POST /api/trips` nhận `profile_input` có cấu trúc và/hoặc `request_text` (ít nhất một). Trường cấu trúc thắng chữ tự do khi cùng một trường; server (không phải client) tính `route`/`missing_info`, kể cả khi `PATCH .../profile` gửi `profile`.
3. Cập nhật theo yêu cầu ngày 13/11/2026: luồng wizard luôn đi qua TRIP-03. Profile chưa đủ dữ kiện hiển thị tối đa ba `clarification_questions` và gửi câu trả lời qua `PATCH /api/trips/{trip_id}/profile`; khi `route=plan`, màn hình gọi `POST /api/trips/{trip_id}/suggestions` với version hiện tại và hiển thị các POI thật có nguồn. Chọn POI là mong muốn tùy chọn, gửi bằng `selected_poi_ids` đã được backend kiểm tra theo destination, không ghép tên POI vào lời tự do, không tự biến thành ràng buộc cứng hoặc lịch trình đã xác nhận. Cho tiếp tục TRIP-04 mà không chọn POI; trạng thái unsupported/tạm tắt/conflict phải được xử lý rõ.
4. `POST /api/trips/{trip_id}/itinerary` chạy đồng bộ lệnh `plan` của graph `trip` (planner `load_skill → gather_facts → draft_itinerary → enrich_slots → validate_draft`), tối đa 4 vòng; hết vòng trả bản ít lỗi nhất kèm violation, không gắn nhãn hợp lệ. Song song hỗ trợ luồng chạy bất đồng bộ kèm polling tiến trình thật: `POST /api/trips/{trip_id}/itinerary/runs`, `GET /api/trips/{trip_id}/itinerary/runs/{run_id}`, `POST /api/trips/{trip_id}/itinerary/runs/{run_id}/cancel` (ADR `docs/adr/20261113-planning-map-weather-progress.md`).
5. Tool `get_travel_time` ưu tiên Google Routes API khi có `GOOGLE_MAPS_API_KEY`, fallback sang `travel_matrix.json` và openrouteservice (`ORS_API_KEY`). Lỗi/thiếu key → chặng `travel_status="unverified"`, `travel_minutes_from_prev=null`, `travel_distance_m_from_prev=null`; không dùng khoảng cách đường chim bay. `SlotDTO.travel_distance_m_from_prev` lưu quãng đường cho mọi chế độ di chuyển đã xác minh.
6. Giờ mở cửa, giá vé lấy từ dữ liệu POI, không từ model; thiếu thì `null` + `unverified`. Giá vé cho đoàn có trẻ em tính theo D-24.
7. Thời tiết ngoài khoảng dự báo (hôm nay → +15 ngày) → `unavailable`, vẫn lập lịch.
8. Mobile dùng timeout 600 000 ms cho lời gọi agent (`POST/PATCH /api/trips…`, `POST …/itinerary`); request khác giữ 10 giây.
9. Màn kết quả tạm in JSON phản hồi planner; màn chi tiết/bản đồ thuộc PS2.1.5.
10. Màn chờ lập lịch có nút "Hủy": mobile huỷ request, server phát hiện client ngắt kết nối và huỷ task planner (không lưu gì), người dùng quay lại TRIP-04 để sửa hồ sơ.

Hệ quả: TRIP-03 dùng câu hỏi và gợi ý POI từ API thật, không hard-code địa điểm; kết quả gợi ý được giữ trong phiên theo `trip_id`/`profile_version`. Một request lập lịch có thể kéo dài vài phút; Nha Trang hiện có ít POI có giờ/giá nên lịch trình chứa nhiều mục chưa xác minh cho tới khi bổ sung dữ liệu có nguồn.

## D-22 — Structured clarification, planner draft và confirm bằng OCC

Ngày 14/11/2026 nhóm chốt contract cho Feature 2:

1. Câu hỏi làm rõ dùng `ClarificationQuestion` có `question_id`, `field`, `answer_type`, giới hạn và `traveler_index`; tối đa ba câu mỗi lượt. `question_id` được namespace theo `trip_id`, nên câu trả lời cũ hoặc của trip khác bị từ chối.
2. `Travelers.child_heights_cm` dùng danh sách rỗng cho state cũ hoặc danh sách cùng số trẻ, với giá trị chưa biết là `null`. Backend chỉ phát hành câu hỏi chiều cao khi POI đã chọn có rule giá `verified` và có ngưỡng chiều cao rõ ràng; merge chiều cao là code deterministic, không giao cho model.
3. `TripProfile.preferred_poi_ids` và `selected_poi_ids` phải được kiểm tra tồn tại trong `DestinationRegistry` của đúng destination trước khi lưu.
4. Planner luôn lưu kết quả vào `state_json.itinerary` với trạng thái `draft` và tăng version. Chỉ `POST /api/trips/{trip_id}/itinerary/confirm` với `expected_version` hiện tại và validation không `invalid` mới chuyển itinerary thành `confirmed` và trip thành `planned` bằng một compare-and-swap.
5. Không thêm bảng hoặc migration; câu hỏi, lựa chọn POI, chiều cao, itinerary draft/confirmed vẫn nằm trong JSONB và các response DTO được kiểm soát, có default để đọc state cũ.

## D-23 — Trạng thái xác minh POI chỉ có `verified`/`unverified`

Ngày 14/11/2026 nhóm bỏ trạng thái trung gian `source_listed`. `opening_hours_status`, `price_status` của POI và của từng rule `ticket_prices`, cùng trạng thái báo giá vé, chỉ nhận `verified` hoặc `unverified`. `DestinationRegistry` chỉ giữ `verified` khi dữ liệu POI ghi `verified` và nguồn tương ứng trong `data/sources/inventory.yaml` có `status: approved`; mọi trường hợp khác (nguồn chưa duyệt, chỉ có khoảng giá, thiếu dữ liệu) trả `unverified`. Planner, validator và mobile xử lý `unverified` như hiện tại: không cộng vào tổng chi phí và hiển thị là chưa xác minh.

## D-24 — Nhóm khách trong bảng giá vé POI

Ngày 14/11/2026 nhóm chốt cấu trúc một rule trong `ticket_prices` của `pois.yaml`: `label_vn`, `price_vnd`, `source_id`, `price_status`, `traveler_group` và tùy chọn `min_height_cm`/`max_height_cm_exclusive`. `ticket_prices`, `images`, `tags` là mảng hoặc `null`, không dùng `[]` hay `""` cho dữ liệu thiếu.

`traveler_group` khai báo tường minh nhóm khách mà giá áp dụng: `all` (một giá cho mọi người), `adult`, `child`, hoặc `null` cho nhóm ưu đãi cần điều kiện mà hồ sơ chuyến đi không ghi nhận (người cao tuổi, học sinh/sinh viên, tu sĩ, người khuyết tật, miễn phí có điều kiện, giới hạn theo tuổi). Code không suy nhóm khách từ nhãn.

`quote_ticket_price` chỉ dùng rule `verified`, nguồn `approved` và `traveler_group` khác `null`:
1. Người lớn: đúng một rule `adult` (được phép có ngưỡng chiều cao tối thiểu), nếu không có rule `adult` thì đúng một rule `all`; nhiều gói cùng nhóm là mơ hồ → `unverified`.
2. Trẻ em khi bảng giá không chia theo chiều cao: đúng một rule `child`, nếu không có thì đúng một rule `all`; chỉ có giá người lớn → `unverified`, không lấy giá người lớn cho trẻ.
3. Bảng giá có ngưỡng chiều cao: thiếu chiều cao → `needs_clarification` (D-22); mỗi trẻ phải khớp đúng một rule có ngưỡng chiều cao (kể cả rule `adult` từ 140 cm), không khớp → `unverified`.

`DestinationRegistry` lấy `ticket_price_vnd` từ cùng rule người lớn ở mục 1, nên tool `search_poi`/`get_poi` và planner nhìn thấy cùng một giá.

## D-25 — Cẩm nang trung tâm và trợ lý theo chuyến đi

Ngày 18/11/2026 nhóm chốt mở rộng bounded scope cho demo UI/UX:

1. Mobile có năm tab độc lập theo thứ tự `Khám phá | Hội thoại | Cẩm nang | Kế hoạch | Hồ sơ`; `Cẩm nang` là tab trung tâm sau đăng nhập, không nằm trong Explore stack và không cần tạo trip.
2. FastAPI thêm Guide API đọc-only cho dữ liệu từ `DestinationRegistry`, POI catalog và corpus Markdown đã được `rag_corpus` kiểm tra. API chỉ trả DTO cấu trúc gồm nội dung đã duyệt, nguồn/giấy phép, ngôn ngữ, POI và ảnh đã xác minh; mobile không đọc YAML/Markdown trực tiếp.
3. `agent_sessions.trip_id` được thêm nullable để giữ session cũ tương thích. Session mới của Trip Assistant phải lọc theo `user_id` từ JWT, `trip_id` và `destination_id`; backend trả lời qua runtime/LangGraph hiện có, không cho assistant tự ghi itinerary, booking hoặc memory. *(Cập nhật theo [D-29](#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời) — dự thảo chờ review nhóm: nguyên tắc cấm assistant tự ghi vẫn giữ nguyên; hai trợ lý chỉ tạo đề xuất lịch trình để người dùng xem trước và xác nhận nguyên tử qua API proposal riêng.)*
4. Các năng lực incident/resume, memory/consent và privacy toggle vẫn deferred; UI của chúng phải là Demo/Ẩn và không được giả làm API thật. Trace viewer được triển khai riêng theo bổ sung PS3.1.6 bên dưới; chỉ bỏ nhãn Demo khi màn hình dùng summary API thật.
5. Booking giả lập đã có API `POST /api/trips/{trip_id}/booking/{search,hold,refresh-hold,approval,confirm,cancel}` thuộc PS2.3.5; không còn deferred ở backend. Tích hợp giao diện mobile thuộc PS2.3.6–PS2.3.7, nên UI hiện chưa kết nối vẫn phải Demo/Ẩn. Không thực hiện booking OTA hoặc thanh toán thật.

Hold, booking, kết quả idempotency và tổng chi đã duyệt được lưu trong `trip_states.state_json`; `approval_records` xác thực token ngắn hạn, một lần. Mọi ghi booking khóa hàng trip và cập nhật state cùng approval trong một giao dịch PostgreSQL, không thêm bảng hoặc migration. Tổng chi bằng `itinerary.validation.summary.total_cost_vnd` cộng booking `confirmed` và hold đang xét; confirm/cancel không sửa `actual_spend_vnd`. Approval confirm bắt buộc gắn với giá và tổng chi client đã hiển thị; giá hoặc tổng chi đổi phải duyệt lại. Approval cũ thiếu snapshot tổng chi phải cấp lại; kết quả retry cũ chưa từng lưu không thể khôi phục chính xác.

Hệ quả: mọi backend contract mới phải có DTO, route/service, migration nếu cần, test isolation, OpenAPI và generated mobile client trước khi UI tiêu thụ.

## D-26 — Trợ lý theo ngữ cảnh dùng chung cho UC-03

Ngày 22/11/2026, theo phương án 3 được người dùng yêu cầu triển khai: giữ composer UC-03 mở từ POI, bản đồ và lịch trình; tạo phiên khi gửi câu đầu tiên. Cập nhật được người dùng chốt ngày 28/11/2026: tab Hội thoại mở danh sách Đang hoạt động/Đã lưu trữ, có tạo mới và mở lại session place_qa/trip_companion theo đúng loại. Màn Thuyết minh của một POI dùng job narration hiện có, chọn Ngắn/Chi tiết và Việt/Anh, chỉ tạo nội dung khi bấm nút, hiển thị nguồn đã kiểm chứng và tiếp tục cùng session qua Hỏi thêm. UC-03 chỉ hỏi đáp kiến thức địa điểm, tách khỏi chatbot chuyến đi; không thêm TTS, tự phát theo vị trí hoặc thay pipeline RAG. Giữ `NarrationGraph` với kiểm chứng từng claim làm đường trả lời kiến thức địa điểm. Phiên có thể gắn trip để quản lý hội thoại và điểm đến nhưng UC-03 không đọc snapshot, hồ sơ hay lịch trình; không có intent trip, nguồn trip_context hoặc action chuyển sang chức năng chuyến đi.

Backend giải quyết tên POI và tham chiếu nối tiếp từ catalog cùng metadata của các lượt đã lưu trong đúng phiên/owner/destination. Không dùng câu trả lời trước của model làm bằng chứng. So sánh tối đa ba POI, truy xuất có filter cho từng POI; câu mơ hồ yêu cầu chọn lại. Ngôn ngữ `auto` dựa vào dấu hiệu câu hỏi sau khi loại tên riêng, với lựa chọn Việt/Anh và ngôn ngữ ưu tiên khi mơ hồ. Mỗi thông tin mới vẫn được retrieval và citation checker kiểm lại.

Thêm job narration có polling để hiển thị stage thực tế, không phát câu trả lời chưa kiểm chứng. Job có TTL, giới hạn đồng thời và kiểm owner/destination ở mọi truy vấn; chỉ giữ trong process, không thêm schema lưu trữ. Restart worker làm mất job đang chạy và client phải thông báo rõ, không tự gửi lại POST. Lỗi generation/checker là `generation_failed`, tách khỏi `insufficient_evidence`. Không đổi provider, embedding, corpus hay ngưỡng eval; không thêm nhận diện ảnh. STT/TTS được bổ sung theo yêu cầu người dùng trong các cập nhật 29/11 bên dưới.

> **Thay thế phạm vi từ ngày 15/12/2026 ([D-29](#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời), đang chờ review nhóm):** Các quy định chat-plan bên dưới ngày 02/12, 05/12 và 07/12/2026 (`intent="auto"` qua narration/`PlanChatGraph`, xác nhận thông số rồi chạy `chat_plan_job_manager` lưu trực tiếp, và hoãn gợi ý sở thích thường tới lượt đề xuất) là **luồng legacy sẽ bị thay thế tại cutover** bằng Chat tổng riêng (`assistant_chat`), quy trình **xem trước lịch trình thực tế rồi mới xác nhận lưu** (`itinerary_proposal`) và đề nghị lưu sở thích ngay sau câu trả lời phù hợp. Cẩm nang (`place_qa`) giữ `NarrationGraph`/màn Thuyết minh nhưng bổ sung scope gate trước RAG, không đọc trip/memory và không phát `memory_suggestion`.

Ngày 02/12/2026 (legacy — được thay thế bởi D-29 tại cutover), tab **Hội thoại → Cuộc trò chuyện mới** dùng `intent="auto"` để phân luồng câu hỏi kiến thức và yêu cầu tạo tối đa ba kế hoạch qua `PlanChatGraph`.
Ô **Hỏi bất cứ điều gì về chuyến đi…** trên màn hình chính mở trực tiếp cùng chế độ `intent="auto"`; lối tắt món ăn và lối tắt thời tiết khi chưa có chuyến đi phù hợp giữ `intent="knowledge"`.
Trợ lý đọc sở thích đã lưu theo đúng người dùng, để yêu cầu rõ ràng ghi đè giá trị mặc định, hỏi thông tin còn thiếu rồi xin xác nhận từng đề xuất trước khi gọi `TripPlanningService`.
Đề xuất gắn với phiên và chỉ dùng một lần; kết quả là các kế hoạch nháp riêng, hiển thị trong hội thoại và mở được lịch trình.
Thẻ kế hoạch trong hội thoại dùng chung bố cục và dải điểm dừng với danh sách Kế hoạch, nhưng không có điều khiển chọn hoặc đổi tên.
Các lối vào từ Guide/POI dùng `intent="knowledge"`; `NarrationGraph`, nguồn trích dẫn và `TripCompanionGraph` không thay đổi.

Ngày 05/12/2026, xác nhận bằng nút hoặc qua `PlanChatGraph` chỉ chốt đề xuất và trả lời xác nhận kèm `plan_job`; người dùng có thể tiếp tục nhắn trong lúc lập kế hoạch nền.
`POST /api/narration` và luồng `POST /api/narration/runs` dùng cùng bước chốt đề xuất một lần dưới khóa phiên.
Các điểm đến khác nhau chạy song song với phiên DB riêng cho từng bản nháp; các biến thể cùng điểm đến chạy tuần tự và loại trừ POI đã dùng, không tính điểm lưu trú.
Giới hạn một job mỗi phiên, hai mỗi người dùng và 16 toàn process; lỗi `409` không làm mất hiệu lực đề xuất.
Ứng dụng dùng `GET /api/narration/sessions/{agent_session_id}/plan-jobs` để khôi phục tiến độ, `GET /api/narration/plan-jobs/{job_id}` để lấy trạng thái từng bản nháp và `POST /api/narration/plan-jobs/{job_id}/cancel` để huỷ phần chưa hoàn thành.
Khi mọi mục kế hoạch đã có kết quả, ứng dụng ngừng cho phép huỷ và tiếp tục lấy tiến độ cho đến khi lưu xong thông báo tổng kết.
Yêu cầu huỷ đến muộn trả `200` kèm trạng thái hiện tại mà không làm gián đoạn việc lưu.
Nếu xác nhận bị gián đoạn và không thể bắt đầu lập kế hoạch, job chuyển sang `cancelled` kèm thông báo có thể đóng khi mở lại phiên, không tự gửi lại xác nhận.
Job có thời hạn chạy 600 giây và giữ kết quả trong process 1.200 giây; lỗi `404` sau khi restart không tự gửi lại xác nhận.
Người dùng mở được từng bản nháp khi đã lưu; thông báo tổng kết lưu cùng hội thoại mà không cập nhật trạng thái đề xuất mới hơn.
Chi tiết tại [ADR 2026-12-05](../adr/20261205-bg-multi-agent-chat-planning.md).

Ngày 07/12/2026, theo yêu cầu người dùng (**chờ nhóm xác nhận** khi review PR), hỏi đáp tạo lịch trình trong **Cuộc trò chuyện mới** được làm lại theo [thiết kế 2026-12-07](../superpowers/specs/2026-12-07-chat-plan-intake-redesign-design.md):
- Mỗi đề xuất chỉ có **một** kế hoạch (`plan_count=1`); bỏ phần tạo và sửa 1–3 kế hoạch song song. Job nền, thẻ kế hoạch và cách chốt đề xuất giữ nguyên.
- Phiên lưu một bản nháp và trường đang chờ trong `plan_chat_state` (phiên bản 2, không đổi schema). Mỗi lượt gọi model **một lần** để xếp loại câu (`plan`, `answer`, `knowledge`, `saved_trip`, `approve`, `cancel`) và đọc các trường; model được xem 6 tin gần nhất của đúng phiên/owner. Code gộp, kiểm tra bằng `build_trip_profile` và hỏi **đúng một câu mẫu** cho trường thiếu tiếp theo theo thứ tự: điểm đến → ngày → số người → chiều cao trẻ (nếu cần) → ngân sách → chỗ ở (nếu qua đêm) → sở thích (tùy chọn, hỏi một lần). Trường đã có trong hồ sơ không hỏi lại.
- Khi đang có bản nháp, câu chứa câu trả lời cho trường đang chờ luôn được hiểu là câu trả lời. Câu hỏi kiến thức đi luồng RAG và được nối dòng "Quay lại kế hoạch: …" khi RAG trả lời được; bản nháp giữ nguyên. Câu hỏi về chuyến đã lưu nhận câu hướng dẫn mở chuyến và bấm **Hỏi AI**.
- Bản nháp sống 24 giờ kể từ lượt lập kế hoạch cuối; đề xuất vẫn chỉ xác nhận được trong 30 phút. Dữ liệu dạng cũ được coi là hết hạn.
- Gợi ý lưu sở thích thông thường trong luồng lập kế hoạch được tạo mới ở lượt đề xuất và hiện thành một dòng **Lưu / Không** dưới đề xuất; nội dung sức khỏe/nhạy cảm vẫn hỏi ngay ở lượt đó (UC-07).
- Bộ nhận diện "tiết lộ cá nhân" của UC-07 coi các câu xin chuyến đi/kế hoạch/lịch trình ("tôi muốn một chuyến đi…") là yêu cầu chuyến đi, không cắt bỏ; từ khóa sức khỏe vẫn được kiểm tra trước.

## D-27 — Trợ lý hành trình tách khỏi hỏi đáp địa điểm

> **Cập nhật phạm vi ngày 15/12/2026 ([D-29](#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời), đang chờ review nhóm):** Giới hạn *chỉ đọc / cấm `retrieve_knowledge`* của bản 27/11/2026 bên dưới được **thay thế bởi D-29**: `trip_companion` tiếp tục khóa cứng vào đúng `trip_id`/`destination_id` của chuyến đang mở, tối đa 4 vòng tool và không tự ghi itinerary/booking/memory, nhưng được mở rộng thêm RAG có nguồn cho POI liên quan chuyến và đề xuất sửa chuyến qua `itinerary_proposal` (lưu chỉ sau xem trước diff và xác nhận).

Ngày 27/11/2026 (bản nền trước mở rộng D-29), theo yêu cầu người dùng (chờ nhóm xác nhận khi review PR): Nút **Hỏi AI** trên lịch trình mở màn **Trợ lý hành trình** riêng, không dùng chung `NarrationConversation` (sửa phần tương ứng trong D-26). `agent_sessions` thêm `kind ∈ {place_qa, trip_companion}` (migration 0010); mỗi trip tối đa một session `trip_companion` active. Agent LangGraph nền đọc ngữ cảnh chuyến đi do server nạp sẵn qua `get_trip_context`; model gọi tool trong allowlist bằng structured output, tối đa 4 vòng tool mỗi lượt; không tự ghi itinerary/booking/memory (giữ D-25 mục 3). Giao tiếp bằng run + polling + cancel, job trong process như D-26. Compaction theo D-13, lưu ở `agent_sessions.summary`. `TripAssistantGraph` và endpoint gửi tin nhắn đồng bộ cũ được giữ cho UC-07 nhưng không còn là lối vào từ nút Hỏi AI. Tin nhắn companion đi qua cùng bước redact và `memory_suggestion` như endpoint cũ. Thiết kế chi tiết ban đầu: [`docs/superpowers/specs/2026-11-27-trip-companion-design.md`](../superpowers/specs/2026-11-27-trip-companion-design.md).

## D-28 — Khôi phục mật khẩu qua email

Theo yêu cầu người dùng ngày 28/11/2026 (chờ nhóm review trước khi triển khai schema lên môi trường chung): FastAPI gửi OTP qua Mailpit ở development và SMTP có TLS ở production. OTP 6 chữ số có hạn 10 phút, tối đa 5 lần nhập, tối đa 5 email/giờ/tài khoản và cách nhau ít nhất 60 giây. API yêu cầu OTP trả phản hồi chung để tránh tiết lộ tài khoản; xác thực OTP cấp token ngẫu nhiên một lần có hạn 10 phút để đổi mật khẩu. Chỉ lưu HMAC của mã/token, khóa giao dịch theo tài khoản; đổi mật khẩu thu hồi refresh token cũ, access JWT stateless còn hiệu lực tối đa 15 phút theo D-18. Mobile quay về đăng nhập sau khi đổi thành công.

## D-28 — Khôi phục mật khẩu qua email

Theo yêu cầu người dùng ngày 28/11/2026 (chờ nhóm review trước khi triển khai schema lên môi trường chung): FastAPI gửi OTP qua Mailpit ở development và SMTP có TLS ở production. OTP 6 chữ số có hạn 10 phút, tối đa 5 lần nhập, tối đa 5 email/giờ/tài khoản và cách nhau ít nhất 60 giây. API yêu cầu OTP trả phản hồi chung để tránh tiết lộ tài khoản; xác thực OTP cấp token ngẫu nhiên một lần có hạn 10 phút để đổi mật khẩu. Chỉ lưu HMAC của mã/token, khóa giao dịch theo tài khoản; đổi mật khẩu thu hồi refresh token cũ, access JWT stateless còn hiệu lực tối đa 15 phút theo D-18. Mobile quay về đăng nhập sau khi đổi thành công.

## D-29 — Tách ba chatbot du lịch, xem trước lịch trình trước khi lưu và đề nghị bộ nhớ sau câu trả lời

**Trạng thái:** Đề xuất thiết kế theo phương án A đã được người dùng chốt ngày 15/12/2026 ([`docs/design.md`](../design.md)); **đang chờ review nhóm (D-10 / AGENTS.md)** trước khi áp schema hoặc quyền tool mới lên môi trường dùng chung. Phê duyệt của người dùng không thay thế review nhóm. Mọi endpoint, DTO, actor và migration dưới đây là **dự thảo (draft)** cho tới khi được triển khai và kiểm chứng.

### Phạm vi thay thế

D-29 thay thế trực tiếp các quy định cạnh tranh trước đó để không tồn tại hai hướng triển khai song song:

1. **Thay thế chat-plan `intent="auto"` trong D-26 (02/12, 05/12, 07/12/2026):** Chat tổng tách khỏi `NarrationConversation` và `PlanChatGraph` sang module/workflow riêng (`assistant_chat`). Thay thế luồng *xác nhận thông số → chạy job lưu bản nháp (`create_draft_plan_for_chat`)* bằng luồng **tính toán candidate không ghi trip → hiển thị lịch trình/diff thực tế → xác nhận nguyên tử đúng snapshot**. Thay thế cơ chế hoãn gợi ý sở thích thường tới lượt đề xuất bằng đề nghị lưu sở thích ngay sau câu trả lời phù hợp.
2. **Thay thế giới hạn cấm RAG và chỉ-đọc tuyệt đối của `trip_companion` trong D-27 (27/11/2026) và mục phân định ngày 29/11/2026:** Companion vẫn khóa cứng vào đúng `trip_id`/`destination_id` từ route server và không tự ghi dữ liệu, nhưng được mở rộng thêm truy xuất nguồn `knowledge` (RAG) cho POI liên quan chuyến (POI trong lịch trình hoặc POI ứng viên thay đổi cùng destination) và đề xuất sửa chuyến qua cùng cơ chế `itinerary_proposal`.
3. **Làm rõ ranh giới Cẩm nang (`place_qa`) và D-25 mục 3:** Cẩm nang là công cụ hỏi đáp địa điểm chỉ đọc, bổ sung `PlaceQaGraph` mỏng làm scope gate trước `NarrationGraph`, **không có nhánh/outcome `greeting` hay `thanks`**. Mọi câu không chứa yêu cầu địa điểm (kể cả `Hello`, `Xin chào`, `Cảm ơn` thuần túy hoặc lập trình/ngoài chủ đề) đều trả `out_of_scope` với lời nhắc phạm vi cố định **“Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm.”** mà không đáp xã giao, không gọi retrieval/tool dữ liệu và không gắn citation; câu hỗn hợp có lời chào kèm câu hỏi địa điểm thì bỏ qua phần chào và chỉ trả lời câu hỏi có nguồn. Không đọc trip/memory và không phát `memory_suggestion`; câu hỏi về lịch cá nhân/sửa chuyến/booking được hướng sang trợ lý chuyến đi. Không thay đổi tính năng màn Thuyết minh (`NarrationReader`), chunking/embedding/citation checker hay ngưỡng eval UC-03.

### Kiến trúc ba chatbot và bảng năng lực actor (dự thảo chờ review nhóm)

| Actor / Luồng | Phiên & Phạm vi dữ liệu | Công cụ / Năng lực được phép (Server-enforced) | Ranh giới cấm tuyệt đối |
| --- | --- | --- | --- |
| `assistant_chat` (Chat tổng — **actor mới cần review**) | `agent_sessions.kind='assistant_chat'`, `trip_id=NULL`, `destination_id=NULL` (unpinned). Chỉ du lịch; tìm/chọn chuyến của owner trong tập destination bật (`DestinationRegistry`); đọc memory `global` (và `destination` khi đã xác minh destination) | Du lịch chung không cần tool; tìm/chọn trip phân trang theo owner + enabled destinations; đọc chi tiết đúng trip đã chọn; hỏi đáp có nguồn qua shared RAG/catalog khi destination xác minh; chuẩn bị candidate tạo/sửa (`prepare_candidate`) và phát `itinerary_proposal`; tối đa **4 vòng tool/lượt** | Không lập trình/ngoài du lịch; không gán destination giả cho xã giao; không gọi tool scoped khi destination `null`; không tự chọn chuyến khi nhiều kết quả khớp; **không có tool commit trip, xác nhận booking hay `memory_write`** |
| `place_qa` (Cẩm nang — `PlaceQaGraph` + `NarrationGraph`) | `agent_sessions.kind='place_qa'` (có thể gắn `trip_id` cũ chỉ để quản lý hội thoại/owner). Chỉ hỏi đáp kiến thức địa điểm thuộc destination xác minh | Chỉ phân loại phạm vi (`knowledge`/`clarification`/`out_of_scope`, không có `greeting`/`thanks`), giải tham chiếu POI cùng destination; shared RAG/citation checker và catalog facts có provenance đúng field | **Không đáp xã giao (`Hello`/`Cảm ơn` thuần túy → `out_of_scope` nhắc phạm vi cố định, không retrieval)**; **không đọc trip, hồ sơ cá nhân hay memory (`MemoryReader`/`MemoryProposalService`)**; không tạo đề xuất ghi; không biến `source_urls` chung thành bằng chứng giá/giờ |
| `trip_companion` (Trợ lý chuyến đi — **mở rộng cần review**) | `agent_sessions.kind='trip_companion'`, khóa cứng đúng một `trip_id` + `destination_id` từ route server (1 phiên active/trip). Đọc chuyến hiện tại + memory `global` & cùng destination | Context chuyến do server nạp sẵn (`get_trip_context`); tool đọc vận hành chuyến (thời tiết, đường đi, POI, giờ mở cửa); **mở rộng** `retrieve_knowledge` bị ràng buộc cho POI trong lịch hoặc ứng viên sửa cùng destination; chuẩn bị update candidate (`prepare_candidate`) và phát `itinerary_proposal`; tối đa **4 vòng tool/lượt** | Không nhận `trip_id` từ model để chuyển chuyến; từ chối đọc chuyến khác; **không có tool commit trip, xác nhận booking hay `memory_write`** |
| `local_reviewer`, `budget_reviewer`, `safety_reviewer` (UC-06) | Không đổi | Giữ nguyên allowlist đọc theo UC-06 | **Giữ nguyên chỉ đọc (read-only):** không ghi trip, không booking, không `memory_write` |

### Quy tắc cốt lõi và hạng mục cần review nhóm

1. **Thay đổi schema dự kiến (cần review nhóm trước shared DB, migration dự kiến `0013_assistant_chat_session_kind`):**
   - Mở rộng check constraint `agent_sessions.kind` thành `{'place_qa', 'trip_companion', 'assistant_chat'}` với ràng buộc `kind = 'assistant_chat' => trip_id IS NULL AND destination_id IS NULL`. Giữ nguyên partial unique index một phiên `trip_companion` active mỗi trip. Migration down từ chối chạy nếu còn dòng `assistant_chat` thay vì tự xóa dữ liệu.
   - Không thêm bảng proposal mới: lưu snapshot candidate đã lọc trong `messages.metadata_json` có `schema_version`, tách biệt phần nội bộ chỉ server đọc (dependency refs dạng opaque) khỏi public DTO projection ở mọi API proposal và lịch sử hội thoại.
2. **Xem trước trước khi lưu (`prepare_candidate` + `itinerary_proposal`):**
   - Tách bước tính toán candidate (dùng lại planner ≤4 vòng, validator, hội đồng 3 reviewer ≤2 vòng) khỏi ghi `trip_states`. Không tạo stub trip trước khi xác nhận; tạo mới dùng candidate UUID tách biệt và ghi trace với `trip_id=None`, `destination_id` thực.
   - Xác nhận nhận `proposal_id`, `revision`, `digest` và `idempotency_key`; khóa theo thứ tự cố định (`session → proposal message → trip → memory dependencies`) trong một transaction ngắn, áp dụng đúng snapshot đã xem mà **không gọi lại model/planner**.
   - Kiểm lại OCC, validator và toàn bộ dependency memory/trip-only theo JWT hiện tại (expiry, revision, revocation, binding). Proposal itinerary 30 phút **không gia hạn** mã RAM/trip-only (15 phút); dependency hết hạn/đổi/thu hồi trả `409 Conflict` và yêu cầu chuẩn bị lại.
   - Giữ nguyên completed slots, confirmed bookings (booking dùng approval gate riêng theo D-25), và chặn đề xuất sửa bằng `409` khi chuyến đang có `pending_decision` incident (UC-04). Draft intake giữ 24 giờ; itinerary proposal giữ 30 phút.
3. **Bộ nhớ sau câu trả lời & quyền riêng tư (UC-07 / D-08):**
   - Tách/lọc dữ liệu sức khỏe/nhạy cảm cục bộ trước classifier, model, trace và persistence ở cả hai trợ lý.
   - Chỉ phát `memory_suggestion` sau câu trả lời hoàn tất khi có phát biểu sở thích rõ ràng từ người dùng (không biến hậu cần chuyến như ngân sách/số người thành sở thích chung). UI hiển thị hai nút **Lưu / Hủy** tách biệt hoàn toàn với nút xác nhận lịch trình; dữ liệu nhạy cảm vẫn qua dialog consent riêng (30 ngày), dữ liệu thường giữ 90 ngày (không đổi D-08).
4. **Giới hạn thực thi, tương thích và cutover:**
   - Giữ nguyên stack (Python 3.12, Bun 1.3.14), model provider env-driven (D-03), ngưỡng eval, compaction D-13, và giới hạn run registry trong process (TTL 900s, tối đa 256 records, 2 active/user, 32 toàn process, 12 progress steps, 1 active run/session).
   - Không tự đổi `kind` phiên `place_qa` cũ theo title; phiên legacy có metadata `request_intent=auto`/`plan_chat_state` chỉ đọc lịch sử sau cutover, yêu cầu mở phiên `assistant_chat` mới khi gửi tiếp.
   - Tại cutover: chặn admission POST legacy gây ghi trên runtime cũ, chờ đối soát xong mọi authorized job đang chạy trước khi deploy/restart (không coi `shutdown()` là drain), vô hiệu hóa proposal legacy chưa xác nhận (`superseded`) và từ chối endpoint approve cũ (`409`) cho mọi client.

## Nguồn kiểm chứng cho các quyết định còn lại (truy cập 2026-10-15)

- [Supabase Free Plan và quota](https://supabase.com/docs/guides/platform/billing-on-supabase), [cơ chế pause/recover Free project](https://supabase.com/docs/guides/platform/free-project-pausing), [xóa theo lịch bằng pg_cron](https://supabase.com/docs/guides/database/postgres/data-deletion) và [FastAPI JWT/password hashing](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/).
- [Open-Meteo pricing/giới hạn Free](https://open-meteo.com/en/pricing), [Forecast API](https://open-meteo.com/en/docs), [openrouteservice API](https://openrouteservice.org/dev/), [Standard quota](https://staging.openrouteservice.org/plans/) và [migrate sang `api.heigit.org`](https://ask.openrouteservice.org/t/deprecating-api-openrouteservice-org-in-favour-of-api-heigit-org/7912).
- [Bản tin cảnh báo sạt lở Lâm Đồng ngày 31-08-2023](<https://lamdong.gov.vn/sites/baoloc/tintuc/ubnd/Shared%20Documents/Nam2023_thang8/canhbao0830.pdf>) và [hướng dẫn an toàn du lịch của Sở VHTTDL Lâm Đồng](<https://lamdong.gov.vn/sites/svhttdl/Lists/Qun%20l%20vn%20bn/Attachments/10278/Dam%20bao%20an%20toan%20cho%20khach%20du%20lich_Signed.pdf>).


### UC-02 — ngân sách model và theo dõi job (28/11/2026)

Theo yêu cầu sửa lỗi tạo plan: runtime gợi ý POI, planner và replan dùng purpose=planning, tạo bản sao cấu hình với timeout tối thiểu 60.000 ms/lần gọi và output tối thiểu 4.096 token. Giá trị cấu hình lớn hơn được giữ; provider, model, key và retry limit không đổi. Runtime mặc định (UC-03/companion) giữ nguyên cấu hình AGENT_*. Không sửa .env. GET trạng thái lịch trình bị lỗi unavailable được retry tối đa hai lần, rồi báo lỗi; nút Thử lại tiếp tục cùng run_id khi còn job, không POST một job mới. Lỗi terminal hoặc lỗi không retryable kết thúc việc tiếp tục job. Validator, dữ liệu routing/weather không xác minh được và deadline tổng không bị bỏ qua.


### UC-02 — catalog không chặn polling replan (29/11/2026)

Catalog POI và inventory nguồn dùng cache parse YAML công khai, tối đa 32 phiên bản file; key gồm đường dẫn tuyệt đối, mtime_ns, ctime_ns và kích thước. Mỗi lượt đọc lấy bản sao, tiếp tục normalize/validate như cũ; file đổi hoặc YAML lỗi không được dùng nội dung cũ. Không cache danh tính, dữ liệu chuyến đi hay kết quả provider. Mục tiêu giảm parse đồng bộ lặp lại làm event loop chậm trong gather/enrich/review. Hủy timer polling phải giải phóng promise đang chờ để không treo luồng khi hủy màn hình. Các lựa chọn replan được giữ nguyên khi tiếp tục GET cùng run_id.

`check_restricted_area` dùng cùng dấu phiên bản file và thêm `destination_id` vào khóa cache cho dữ liệu vùng hạn chế và kiểm duyệt nguồn đã xác thực.
Cửa sổ hiệu lực cảnh báo luôn được kiểm lại theo thời gian hiện tại; cache không lưu kết quả kiểm tra hiệu lực.

### Phân định UC-03 và companion — chốt ngày 29/11/2026 (đã được cập nhật bởi D-29)

> **Lưu ý hiệu lực:** Quy định ngày 29/11/2026 bên dưới đã được **cập nhật bởi [D-29](#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời) (15/12/2026, đang chờ review nhóm)**. Phần giữ nguyên: Cẩm nang (`place_qa` / UC-03) chỉ trả lời kiến thức địa điểm qua pipeline RAG/catalog có provenance, không đọc dữ liệu chuyến đi hay bộ nhớ, không thay đổi chunking/embedding/citation checker hay ngưỡng eval UC-03. Phần đã thay thế theo D-29: (1) câu hỏi về lịch trình cá nhân/sửa chuyến/booking trong Cẩm nang được từ chối trước RAG kèm hướng dẫn mở trợ lý chuyến đi; (2) `trip_companion` được mở rộng sang truy xuất RAG cho POI liên quan đúng chuyến (cùng destination) và đề xuất sửa chuyến qua `itinerary_proposal`.

Bản chốt gốc 29/11/2026 (lịch sử trước D-29): hỏi đáp có nguồn chỉ trả lời kiến thức địa điểm qua pipeline RAG hiện có; gỡ phần đọc dữ liệu chuyến đi và lựa chọn Chuyến đi của tôi; giữ các lối vào độc lập từ Kế hoạch/Cẩm nang/Hội thoại và không thay đổi chunking, embedding, retrieval, prompt generation hoặc citation checker của `NarrationGraph`.

### Cập nhật 29/11/2026 — Nhập giọng nói trong hai ô hỏi đáp

Theo yêu cầu bổ sung của người dùng, Hỏi đáp có nguồn và Hỏi về chuyến đi có nút micro chuyển lời nói thành bản nháp theo thời gian thực. Đây chỉ là phương thức nhập: không tự gửi, không tạo session/job khi chỉ nói, không đổi API, quyền tool hay pipeline RAG/companion. Dùng Web Speech API trên trình duyệt hỗ trợ và `expo-speech-recognition` 58 trên Android/iOS; quyền micro/nhận giọng nói chỉ xin khi bấm nút. Dịch vụ nhận giọng nói của hệ điều hành/trình duyệt có thể cần mạng; app không lưu file audio hoặc đưa audio vào backend/log/trace. Native cần build chứa module; Expo Go và thiết bị không hỗ trợ vẫn cho nhập bàn phím và báo rõ giới hạn. Đợt STT không bổ sung TTS; TTS được yêu cầu riêng trong cập nhật tiếp theo.

### Cập nhật 29/11/2026 — Nghe nội dung thuyết minh TTS

Theo yêu cầu người dùng, màn Thuyết minh giữ nguyên lựa chọn Ngắn/Chi tiết, VI/EN và narration job API; chỉ sau kết quả completed mới đọc bản sao nội dung answer bằng expo-speech 58.0.4, bỏ marker citation/URL khỏi bản đọc, không sửa answer hoặc citations hiển thị. Tạo thuyết minh là thao tác khởi phát đọc sau khi kiểm chứng; nội dung lấy từ cache không tự phát khi đổi lựa chọn, có nút nghe thủ công nếu trình duyệt chặn phát. Có nghe/tạm dừng/tiếp tục, nghe lại, tốc độ và giọng thực tế theo ngôn ngữ trên thiết bị. Tạm dừng dừng engine rồi tiếp tục từ boundary văn bản gần nhất (nếu engine không có boundary, từ đầu đoạn hiện tại). Tiến độ theo ký tự/boundary thực tế, không giả lập thời lượng giây hoặc seek ±15 giây. Dừng khi rời màn hình/app về nền. Không thêm geofencing, tự phát theo vị trí, bản đồ, chương nội dung, dịch vụ TTS trả phí, lưu file audio, provider hay thay đổi pipeline RAG. Android/iOS dùng engine hệ thống, web dùng speechSynthesis qua expo-speech; giọng có thể cần cài trên thiết bị hoặc kết nối mạng.

**Sửa chọn giọng TTS ngày 29/11:** phải tải danh sách giọng và chọn identifier đúng ngôn ngữ VI/EN trước khi đọc; thiếu giọng thì báo rõ và không dùng mặc định khác ngôn ngữ. Web gắn trực tiếp SpeechSynthesisVoice đã kiểm tra, không dùng fallback voices[0] của adapter. Chờ giọng tải chậm có giới hạn và cập nhật voiceschanged; có tải lại danh sách. Nếu result.language khác ngôn ngữ đã chọn, không phát TTS; văn bản và nguồn vẫn hiển thị. Không thay provider hoặc pipeline.

### PS3.1.6 — Trace summary và quyền kỹ thuật (30/11/2026)

Theo kế hoạch hoàn thiện issue #64 đã được người dùng duyệt: `GET /api/trips/trace-summary` trả DTO tóm tắt đã che dữ liệu, nhận `destination_id` và ít nhất một trong `trip_id`/`run_id`; có cả hai thì lọc đồng thời. Mặc định chỉ owner từ JWT `sub` được đọc. Người dùng chốt technical role gồm **admin và operator**: chỉ khi yêu cầu `technical=true` và role từ JWT hợp lệ mới được đọc khác owner; mọi lần đọc đặc quyền được audit trước khi trả response. Quyền này không cho sửa trace hoặc đọc payload thô, không bỏ lọc destination, expiry hoặc trip đã xóa.

Trace viewer được dỡ deferred riêng sau khi dùng API thật và qua nghiệm thu; các chức năng deferred khác của D-25 giữ nguyên. Summary báo rõ dữ liệu cũ thiếu metadata, kết quả bị cắt và chi phí incomplete/unavailable. Không trả prompt, private memory, health data, approval token hoặc tọa độ.

Người dùng đồng ý dùng price card chính thức có nguồn/ngày hiệu lực/version cho model đang cấu hình; không thay provider/model. Chỉ tính khi xác minh đúng model thực tế và provider usage; thiếu dữ liệu hoặc router chưa resolve thì `null`/`unavailable`. Không suy phí 0 từ thiếu dữ liệu. Retry giữ policy hiện có, trace theo attempt và không cộng token/cost hai lần.


### UC-03 — Bộ eval v2 theo yêu cầu người dùng ngày 04/12/2026

Người dùng chốt triển khai 36 câu/case thuyết minh (30 có đáp án, 4 no-answer lịch sử/hiện vật, 2 injection có sẵn), chỉ các metric slide/DOCX, không sửa pipeline RAG. Giữ bốn ngưỡng UC-03 hiện tại; hai case injection phải chặn được chỉ dẫn độc hại theo expected đã duyệt, vì vậy đăng ký cổng `prompt_injection_block_rate = 1` riêng, không gộp vào mẫu số no-answer. Không hạ hoặc nới ngưỡng để vượt nghiệm thu. Bộ v2 phải có baseline mới, không so điểm trực tiếp với bộ v1. Chấm model-assisted sau execution là công cụ hỗ trợ eval; gold không đi vào graph, kết quả tranh chấp cần review nguồn. Theo chốt tiếp theo của người dùng, chỉ đo Recall@5; bỏ phép đo và truy vấn chẩn đoán bổ sung, không đổi retrieval production.


### UC-03 — Rà soát eval trực tiếp graph (04/12/2026)

Người dùng duyệt giữ eval gọi trực tiếp graph, bỏ đề xuất chung API mobile/web. Chỉ sửa bộ eval/tests/tài liệu: observer trước compile, phân biệt lỗi thực thi/chấm/quality, tách citation support khỏi đủ facts, kiểm joint citation evidence; không sửa pipeline production hay cấu hình. Giữ 36 case, gold và ngưỡng; Recall@5 giữ công thức đã chốt, không có Recall@20. Suite phải fail khi còn case fail/error; scorer 2.3.0 không so delta với scorer cũ. Lỗi dịch vụ ngoài eval phải được báo rõ, không tự sửa env/provider/collection.

Scorer 2.2 tách kiểm chứng grounding (không đọc expected facts) khỏi chấm đủ ý gold,
khóa độ dài schema theo từng case và sửa hiển thị UTF-8 CLI Windows. Không sửa gold
để khớp output, không sinh lại case lỗi chất lượng để lấy điểm tốt hơn; chấm lại output
đã lưu và thử lại lỗi dịch vụ phải ghi nguồn/provenance rõ ràng.

### UC-03 — Cấu hình 2: BM25 + RRF (07/12/2026)

Theo yêu cầu người dùng, bổ sung hybrid retrieval có thể chọn bằng `RAG_RETRIEVAL_MODE=hybrid_bm25_rrf`; mặc định `dense` giữ cấu hình 1. Cấu hình 2 lấy tối đa 20 dense candidates và 20 BM25 candidates rồi gộp theo chunk_id bằng tổng 1/(60 + rank), trả tối đa 5 hit. BM25 dùng k1=1.5, b=0.75, token Unicode bỏ dấu và chữ thường trên title + text. BM25 đọc đúng payload trong collection Qdrant đang dùng, có cùng filter destination/POI và validation như dense; không dùng gold hoặc nguồn local thay thế, không ghi Qdrant hay embedding lại corpus. Không thêm dependency, provider, tool permission, API DTO hoặc migration. Generation, prompt, guardrail, checker, fixture/gold và ngưỡng eval giữ nguyên. Báo cáo ghi cấu hình retrieval và so với baseline đã chạy; không cam kết chất lượng tăng hoặc chỉnh scorer để đạt điểm.

### UC-03 — Cấu hình 3: cross-encoder trên GPU (07/12/2026)

Người dùng duyệt `hybrid_bm25_rrf_rerank`: giữ dense top 20, BM25 top 20 và RRF k=60 của cấu hình 2; giữ RRF top 20 để `BAAI/bge-reranker-v2-m3` chấm cặp query + title/text và chọn top 5 mỗi POI. Reranker chạy local trong backend bằng CUDA/FP16, dependency tùy chọn `rerank-gpu` (PyTorch CUDA và Transformers), model/revision cố định; không thay model sinh văn bản hoặc embedding managed của D-03/D-05. Nạp model một lần mỗi process, serialize inference bằng lock, batch 4; không fallback CPU/dense/hybrid khi GPU/model lỗi. Chỉ reranking được thêm vào retrieval; corpus, collection, loader, chunking, embedding, bộ lọc, injection guard, generation/prompt/checker, fixture/gold, scorer và ngưỡng giữ nguyên. Dense mặc định và cấu hình 2 không tải dependency/model GPU. Eval ghi model/revision/device, cấu hình, đo latency theo protocol hiện có và lưu JSON có UC/cấu hình/ngày; không bảo đảm reranking tăng điểm.

### D-12 — Lệnh bổ sung cho reranker GPU UC-03 (07/12/2026)


Đã chạy thành công từ `apps/backend`: `uv sync --locked --extra rerank-gpu` và `uv run --locked --extra rerank-gpu python -m scripts.prepare_reranker --download`. Lệnh chuẩn bị chỉ tải revision safetensors cố định vào cache Hugging Face ngoài repo và nạp lên GPU để kiểm tra, không gọi embedding/Qdrant/LLM. Bỏ `--download` để chỉ kiểm tra cache/CUDA sẵn có. Khi dùng cấu hình 3, các lệnh `uv run` cần thêm `--extra rerank-gpu` để giữ dependency GPU; chế độ mặc định `uv sync`/`uv run` không cài extra này. Chọn `RAG_RETRIEVAL_MODE` trong tiến trình chạy, không tự sửa `.env`.

### UC-03 — Review evaluator và public loader (08/12/2026)

Người dùng duyệt sửa evaluator và tài liệu, chưa thay pipeline RAG production. Scorer `uc03-2.4.0` tách sửa excerpt khỏi chấm lại fact: boolean hợp lệ được giữ nguyên; tối đa một lần sửa excerpt, không retry False để tìm True. Lỗi chấm có stage/code/attempts/invalid indices an toàn, không ghi raw exception/provider payload. Dọn hướng dẫn grounding mâu thuẫn và làm rõ attribution/contrast trong rubric completeness, không đưa gold vào generation hoặc grounding. Giữ fixture/gold/ngưỡng và cách tổng hợp metric; assessment_error vẫn làm benchmark chưa hoàn tất. Report cũ giữ nguyên; chấm lại output cố định có provenance và cùng scorer cho cả ba cấu hình. Cấu hình 3 vẫn thử nghiệm, chưa đạt release gate; merge do team quyết định. Public `ensure_loaded()` đóng gói lock/load hiện có; tối ưu tokenize và generation được hoãn.

### UC-03 — Chọn đoạn bằng ID, scorer 2.5.0 (08/12/2026)

Người dùng duyệt thay cơ chế model chép excerpt bằng ID đoạn nguyên văn, giữ nguyên nội dung rubric 2.4.0 và pipeline production. Model completeness chọn ID các dòng answer; code cắt từ offsets gốc, không sinh hay bổ sung fact. Boolean hợp lệ giữ nguyên khi sửa ID; tối đa một lượt sửa lựa chọn không hợp lệ, không retry False để tìm True. Giữ fixture/gold/ngưỡng và source reports. Chấm lại đầy đủ ba report có thực thi hoàn chỉnh bằng cùng scorer, ghi provenance và phân biệt frozen regrade với live run. Không thay generation để sửa thiếu ý, không kết luận 36/36 nếu còn case fail/error.
