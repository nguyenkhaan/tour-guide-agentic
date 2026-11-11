# P1.1 — Khởi tạo nền tảng dự án

**Mục tiêu:** Dựng repo có thể phát triển và kiểm thử được, gồm FastAPI, React Native, CI, DTO/database model, tool registry, skill registry và trace nền.

**Thời lượng dự kiến:** Tuần 1 của P1.

**Chủ trì:** Minh (backend/harness), Khánh (mobile/CI). Thái, Nhân và An review contract thuộc phần mình sở hữu.

**Tài liệu đầu vào:** `docs/product/spec.md`, `docs/product/decisions.md`, `docs/design/architecture.md`, `docs/design/contracts.md`, `docs/quality/observability.md`.

## Kế hoạch triển khai theo dependency

| Luồng              | Bắt đầu sau                                    | Kết quả cuối tuần                                     |
| ------------------- | ------------------------------------------------- | --------------------------------------------------------- |
| Backend             | `PS1.1.1` khóa cấu trúc/contract tối thiểu | FastAPI health/auth, schema, tool/skill registry          |
| Frontend            | Có health/auth endpoint hoạt động và OpenAPI | React Native navigation, generated client và screen nền |
| Data/Infrastructure | Bắt đầu ngay ngày đầu                       | Supabase/Qdrant dev, migration nền, source inventory     |
| QA/API Integration  | Có manifest và fixture đầu tiên              | CI, contract test, smoke E2E FE → BE                     |

Step Backend và Step Frontend được thực hiện trong cùng tuần, nhưng endpoint nền phải gọi được trước khi Frontend nối dữ liệu.

## PS1.1.1 — Khóa quyết định trước khi scaffold

- [X] Cả nhóm duyệt phạm vi sáu UC, xác nhận hai địa điểm ban đầu là Đà Lạt và Nha Trang, chưa thêm địa điểm khác hoặc UC mở rộng.
- [X] Rà soát sáu file `docs/use-cases/UC-*.md`, bổ sung phần còn thiếu và xác nhận mỗi UC đã có đầu vào, đầu ra, luồng, lỗi, phụ thuộc, case tối thiểu và điều kiện chấp nhận.
- [X] Chốt scaffold React Native bằng Expo dựa trên nhu cầu bản đồ, vị trí và khả năng build demo; ghi quyết định vào `docs/product/decisions.md`.
- [X] Chốt Bun 1.3.14 làm runtime/package manager với `bun.lock`, Node.js `N/A`; khóa Python ở phiên bản 3.12.
- [X] Xác nhận D-15: Pydantic request/response DTO, SQLAlchemy async database model và `AsyncSession` theo request; không tạo thêm lớp truy cập dữ liệu.
- [X] Chốt contract mock booking theo luồng hold → hiển thị giá/chính sách → tạo approval → confirm/cancel.
- [X] Khóa DTO/OpenAPI tối thiểu cho `GET /api/health/liveness` và auth error; DTO của từng UC được định nghĩa tại phase triển khai endpoint tương ứng.
- [X] Khóa schema manifest, `destination_id` và `GET /api/destinations`; workflow không hard-code tên thành phố.
- [X] Thống nhất error envelope `{path, timestamp, detail}` và trạng thái UI tối thiểu: `loading`, `success`, `empty`, `validation_error`, `unauthorized`, `conflict`, `unavailable`; `401` → `unauthorized`, `409` → `conflict`.
- [X] Chỉ định Minh duy trì lệnh root backend và Khánh duy trì lệnh mobile/build của D-12 sau khi scaffold được kiểm chứng.
- [X] Cập nhật các mục đã chốt tương ứng trong `docs/meetings/meeting-buoi-1.md`.

## PS1.1.2 — Backend: scaffold FastAPI và cấu trúc repo

- [X] Tạo `apps/backend/`, ứng dụng FastAPI tối thiểu và endpoint health check.
- [X] Tạo các thư mục `data/`, `skills/`, `mocks/`, `evals/` và `docs/traces/` theo trách nhiệm trong `docs/plans/README.md`.
- [X] Tạo `api/routes`, `api/dtos`, `models`, `services`, `agentic` (model, runtime, state, workflows, tools, skills, trace), `core` (`setting.py`, `qdrant.py`, `migrations.py`), `modules` và `db.py` trong backend.
- [X] Tạo auth dependency đọc JWT `sub`
- [X] Tạo file cấu hình môi trường mẫu; chỉ ghi tên biến, không ghi secret thật.
- [X] Tạo `AGENTS.md` ở root, ghi nguồn sự thật trong `docs/`, quy ước repo, ranh giới an toàn và dẫn tới các lệnh D-12 sau khi được kiểm chứng.
- [X] Khóa dependency Python trong manifest/lockfile và xác nhận Python 3.12.
- [X] Thêm kiểm tra không commit `.env`, API key, token hoặc file credential.

## PS1.1.3 — Frontend: scaffold React Native sau API nền

- [X] Tạo `apps/mobile/` với React Native + TypeScript bằng Expo đã chốt.
- [X] Tạo navigation, theme/tokens tối thiểu, error boundary và màn hình status.
- [X] Sinh HTTP client từ OpenAPI và cấu hình base URL, auth header, timeout cùng error mapping.
- [X] Tạo thư mục generated type từ OpenAPI và cấm sửa tay bằng quy ước/CI.
- [X] Kết nối màn hình status với health/auth endpoint thật và hiển thị loading, unauthorized, unavailable cùng server error từ API.
- [X] Khóa dependency Node/mobile trong manifest/lockfile.
- [X] Thêm component test cho màn hình status và integration test gọi FastAPI local.

## PS1.1.4 — Data/Infrastructure: thiết lập database và cloud

- [X] Tạo dự án Supabase. Cấu hình kết nối đến database trong backend thông qua connection string.
- [X] Tạo `apps/backend/migrations/`, cấu hình công cụ migration và kiểm tra một migration rỗng có thể upgrade/downgrade; migration bảng được thêm tại phase sở hữu dữ liệu đó.
- [X] Trong `db.py`, tạo async engine, session factory và `get_db()` sinh một `AsyncSession` cho từng request; không tạo session global.
- [X] Tạo Qdrant Cloud dev cluster; lưu URL/key trong backend secret store và ghi quy trình recreate cluster.
- [X] Tạo biến môi trường cho lớp model LangChain đa provider (`AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`, `SUPPORTED_PROVIDERS`, `AGENT_TIMEOUT_MS`, `AGENT_MAX_RETRIES`, `AGENT_TEMPERATURE`, `AGENT_MAX_OUTPUT_TOKENS`), key embedding D-05, Qdrant, Supabase và openrouteservice; Open-Meteo không cần key.
- [X] Kiểm kết nối FastAPI → Supabase và FastAPI → Qdrant bằng health check an toàn, không trả secret.
- [X] Tạo schema và tài khoản test cô lập trên Supabase shared dev; integration test override `get_db()` bằng session cô lập, unit test không gọi database.

## PS1.1.5 — Data: bắt đầu tìm kiếm và kiểm duyệt nguồn

- [X] Thống nhất cấu trúc cho dữ liệu cần thu thập.  Tạo schema inventory nguồn trong `data/sources/` gồm URL, publisher, loại dữ liệu, license, ngày lấy, người thu thập, người kiểm và trạng thái.
- [X] Lập danh sách nguồn ứng viên riêng cho POI, giờ mở cửa, giá, văn hóa/lịch sử, hotline và vùng rủi ro của Đà Lạt và Nha Trang.
- [X] Chia chỉ tiêu theo từng địa điểm: ≥30 POI, ≥5 vùng hạn chế/nguy hiểm có nguồn và ≥60 tài liệu; ưu tiên nguồn chính thức và license rõ.
- [X] Kiểm thử quy trình `candidate → needs_review → approved/rejected` trên ít nhất 5 nguồn.
- [X] Ghi rõ trường nào được trích từ mỗi nguồn; không dùng một URL chung để suy diễn mọi trường.
- [X] Tạo script/validator inventory phát hiện URL trùng, thiếu license, thiếu reviewer và trạng thái không hợp lệ.

## PS1.1.6 — QA: thiết lập chất lượng và CI

- [X] Cấu hình formatter, linter, type checker và test runner cho Python.
- [X] Cấu hình formatter, linter, type checker và test runner cho TypeScript/React Native.
- [X] Tạo pipeline CI chạy kiểm tra backend, mobile và kiểm tra secret trên mọi pull request.
- [X] Đảm bảo CI dừng với exit code khác 0 khi một bước lint, type check hoặc test lỗi.
- [X] Thêm test smoke gọi health check FastAPI.
- [X] Thêm test smoke render màn hình status của mobile.
- [X] Thêm contract check sinh TypeScript type từ OpenAPI và fail khi generated file chưa được cập nhật.
- [X] Viết README root mô tả cách cài, chạy dev, test, lint, eval và build bằng lệnh thật.
- [X] Chạy từng lệnh từ root repo trên môi trường sạch/CI, kiểm tra khả năng chạy local, sau đó cập nhật D-12 bằng đúng lệnh đã chạy thành công.

## PS1.1.8 — Backend: dựng harness tối thiểu

Issue PS1.1.7 tương ứng mục harness này. [Báo cáo harness](../../reports/PS1.1.7-harness.md) là bằng chứng lịch sử của bản cũ; harness hiện là LangGraph graph `load_skill → prepare_facts → generate_result` trong `apps/backend/src/agentic/workflows/harness/`, gọi model qua lớp LangChain đa provider. Skill P1 chuẩn bị facts, chưa thay planner/validator UC-02; persistence cần schema/session của task infrastructure.

- [X] Tạo lớp model LangChain đa provider phía FastAPI (`src/agentic/model/`): provider/model/key chọn qua `.env`, timeout, chỉ retry lỗi tạm thời (timeout, kết nối, 429, 5xx) tối đa một lần và output theo JSON Schema được validate lại bằng Pydantic.
- [X] Tạo tool registry có schema input/output và quyền rõ ràng.
- [X] Tạo `DestinationRegistry` đọc `data/destinations/<destination_id>/manifest.yaml` và endpoint catalog chỉ trả manifest đang bật.
- [X] Triển khai `search_poi` trên dữ liệu seed và `get_weather_forecast` qua HTTP; chỉ dùng mock weather trong test fault injection.
- [X] Tạo skill registry chỉ nạp skill trong allowlist.
- [X] Tạo contract đầu tiên cho `skills/itinerary-planning/` gồm khi dùng, input/output, bước làm, ràng buộc, ví dụ và final check.
- [X] Thêm checker cho mọi skill: đủ tên, mô tả, khi dùng, input/output, bước làm, ràng buộc, ví dụ, final check và không chứa script có thể chạy lệnh tùy ý.
- [X] Ghi event mỗi lần workflow gọi model, tool hoặc skill; mỗi run có `run_id` và mỗi chuyến có `trip_id`. Tool/skill bị từ chối ghi event `guardrail`; tool event là con (`parent_event_id`) của `skill_call`.
- [X] Che secret, approval token, dữ liệu sức khỏe và tọa độ chính xác trước khi ghi trace.
- [X] Thêm test chứng minh tool ngoài allowlist và skill ngoài allowlist bị từ chối.

## PS1.1.9 — QA/Data: tạo dịch vụ fault injection và eval

- [X] Tạo mock weather HTTP có chế độ success, timeout, `429` và dữ liệu bất thường.
- [X] Tạo mock booking HTTP có search, hold, confirm và cancel; confirm/cancel thiếu approval phải bị từ chối.
- [X] Tạo format fixture eval có `case_id`, `destination_id`, input, expected, version và cờ synthetic.
- [X] Tách gold answer vào phần chỉ eval runner đọc được.
- [X] Tạo runner tối thiểu có thể chạy một case và xuất kết quả JSON có `case_id`, `run_id`, pass/fail và latency.
- [X] Thêm fixture nhỏ cho cả Đà Lạt và Nha Trang để test registry/tool; mọi record phải có nguồn hoặc nhãn synthetic rõ ràng.

## PS1.1.10 — API Integration: ghép FE và BE sớm

- [X] Sinh OpenAPI và TypeScript client từ backend scaffold.
- [ ] Cho mobile gọi health/auth endpoint thật qua generated HTTP client trong local và shared dev.
- [X] Chạy component/integration flow với FastAPI local; không duy trì adapter response song song cho FE.
- [ ] Kiểm lỗi `401`, timeout và error envelope được frontend map đúng trạng thái.

## Cổng hoàn thành

- [X] Sáu use case đã được nhóm duyệt và không còn thiếu contract hoặc điều kiện chấp nhận làm chặn triển khai.
- [X] Backend và mobile khởi động bằng lệnh root đã ghi ở D-12.
- [X] CI chạy lint, type check, test và secret scan thành công.
- [X] OpenAPI contract sinh được kiểu TypeScript và contract test qua.
- [X] Mobile gọi được FastAPI thật qua generated HTTP client.
- [ ] Supabase/Qdrant shared dev được cấu hình; backend health check kết nối được mà không lộ secret.
- [X] Có source inventory, quy trình duyệt và ít nhất 5 nguồn đã được phân loại.
- [X] Registry đọc được hai manifest ban đầu; test từ chối destination chưa bật và ID sai namespace.
- [X] Một agent run thử gọi được ít nhất hai tool, một skill và tạo trace theo đúng thứ tự. Đã chạy `cd apps/backend && uv run python scripts/smoke_harness.py` ngày 11/11/2026 với `openrouter` + `openai/gpt-oss-20b`: `da-lat` và `nha-trang` đều pass, trace `skill_call → tool_call(search_poi) → tool_call(get_weather_forecast) → model_call`. Đây là bằng chứng dev, chưa phải model pin cho eval/release.
- [X] Mock booking từ chối confirm khi thiếu approval.
- [ ] Không có secret hoặc tọa độ người dùng chính xác trong repo và trace mẫu.
