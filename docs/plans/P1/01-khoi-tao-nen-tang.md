# P1.1 — Khởi tạo nền tảng dự án

**Mục tiêu:** Dựng repo có thể phát triển và kiểm thử được, gồm FastAPI, React Native, CI, schema chung, tool registry, skill registry và trace nền.

**Thời lượng dự kiến:** Tuần 1 của P1.

**Chủ trì:** Minh (backend/harness), Khánh (mobile/CI). Thái, Nhân và An review contract thuộc phần mình sở hữu.

**Tài liệu đầu vào:** `docs/product/spec.md`, `docs/product/decisions.md`, `docs/design/architecture.md`, `docs/design/contracts.md`, `docs/quality/observability.md`.

## Kế hoạch chạy song song

| Luồng | Bắt đầu sau | Kết quả cuối tuần |
| --- | --- | --- |
| Backend | Step 1 khóa cấu trúc/contract tối thiểu | FastAPI health/auth, schema, tool/skill registry |
| Frontend | Có OpenAPI skeleton và mock health/profile | React Native navigation, API adapter và screen nền |
| Data/Infrastructure | Bắt đầu ngay ngày đầu | Supabase/Qdrant dev, migration nền, source inventory |
| QA/API Integration | Có manifest và fixture đầu tiên | CI, contract test, smoke E2E FE → BE |

Step Backend và Step Frontend được thực hiện trong cùng tuần. Không chờ endpoint hoàn chỉnh mới dựng màn hình.

## Step 1 — Khóa quyết định trước khi scaffold

- [ ] Cả nhóm duyệt phạm vi sáu UC và xác nhận không thêm thành phố hoặc UC mở rộng.
- [ ] Rà soát sáu file `docs/use-cases/UC-*.md`, bổ sung phần còn thiếu và xác nhận mỗi UC đã có đầu vào, đầu ra, luồng, lỗi, phụ thuộc, case tối thiểu và điều kiện chấp nhận.
- [ ] Chốt cách scaffold React Native (Expo hoặc React Native CLI) dựa trên nhu cầu bản đồ, vị trí và khả năng build demo; ghi quyết định vào `docs/product/decisions.md`.
- [ ] Chốt package manager và phiên bản Node.js; khóa Python ở phiên bản 3.12.
- [ ] Chốt contract mock booking theo luồng hold → hiển thị giá/chính sách → tạo approval → confirm/cancel.
- [ ] Khóa OpenAPI skeleton cho health, auth error và UC-01 `TripProfile`; tạo mock JSON đầu tiên để FE bắt đầu cùng ngày.
- [ ] Thống nhất error envelope và danh sách trạng thái UI tối thiểu: loading, success, empty, validation error, unauthorized, conflict, unavailable.
- [ ] Chỉ định người chịu trách nhiệm duy trì các lệnh root của D-12.
- [ ] Cập nhật các mục chưa chốt tương ứng trong `docs/meetings/meeting-buoi-1.md`.

## Step 2 — Backend: scaffold FastAPI và cấu trúc repo

- [ ] Tạo `backend/` với ứng dụng FastAPI tối thiểu và endpoint health check.
- [ ] Tạo các thư mục `data/`, `skills/`, `mocks/`, `evals/` và `docs/traces/` theo trách nhiệm trong `docs/plans/README.md`.
- [ ] Tạo package `api`, `domain`, `workflows`, `tools`, `repositories` và `core/config` trong backend.
- [ ] Tạo auth dependency đọc JWT `sub` và một fake auth provider chỉ dùng trong test/local dev.
- [ ] Tạo file cấu hình môi trường mẫu; chỉ ghi tên biến, không ghi secret thật.
- [ ] Khóa dependency Python trong manifest/lockfile và xác nhận Python 3.12.
- [ ] Thêm kiểm tra không commit `.env`, API key, token hoặc file credential.

## Step 3 — Frontend: scaffold React Native song song

- [ ] Tạo `mobile/` với React Native + TypeScript theo lựa chọn Expo/React Native CLI đã chốt.
- [ ] Tạo navigation, theme/tokens tối thiểu, error boundary và màn hình status.
- [ ] Tạo `ApiClient` interface cùng hai adapter: mock và HTTP.
- [ ] Tạo thư mục generated type từ OpenAPI và cấm sửa tay bằng quy ước/CI.
- [ ] Tạo mock response cho health, auth error, loading, empty và server error.
- [ ] Khóa dependency Node/mobile trong manifest/lockfile.
- [ ] Thêm component test render màn hình status bằng mock adapter.

## Step 4 — Data/Infrastructure: thiết lập database và cloud

- [ ] Tạo Supabase shared-dev project và ghi owner/quyền truy cập của nhóm; không ghi service key vào repo.
- [ ] Tạo `backend/migrations/` và migration nền cho `trip_states`, `memory_items`, `trace_events` và `approval_records` theo contract đã chốt.
- [ ] Thêm khóa chính, `user_id`, timestamp, expiry và index tra cứu cần thiết cho từng bảng.
- [ ] Bật RLS cho bảng có thể được expose; dù dùng server connection, repository vẫn phải lọc owner.
- [ ] Tạo procedure/job retention skeleton để hoàn thiện ở phase sở hữu dữ liệu tương ứng.
- [ ] Tạo Qdrant Cloud dev cluster; lưu URL/key trong backend secret store và ghi quy trình recreate cluster.
- [ ] Tạo biến môi trường cho Gemini, Qdrant, Supabase và openrouteservice; Open-Meteo không cần key.
- [ ] Kiểm kết nối FastAPI → Supabase và FastAPI → Qdrant bằng health check an toàn, không trả secret.
- [ ] Tạo local/fake repository để unit test không phụ thuộc cloud.

## Step 5 — Data: bắt đầu tìm kiếm và kiểm duyệt nguồn

- [ ] Tạo schema inventory nguồn trong `data/sources/` gồm URL, publisher, loại dữ liệu, license, ngày lấy, người thu thập, người kiểm và trạng thái.
- [ ] Lập danh sách nguồn ứng viên cho POI, giờ mở cửa, giá, văn hóa/lịch sử, hotline và vùng rủi ro Đà Lạt.
- [ ] Chia chỉ tiêu thu thập POI và tài liệu cho các thành viên; ưu tiên nguồn chính thức và nguồn có license rõ.
- [ ] Kiểm thử quy trình `candidate → needs_review → approved/rejected` trên ít nhất 5 nguồn.
- [ ] Ghi rõ trường nào được trích từ mỗi nguồn; không dùng một URL chung để suy diễn mọi trường.
- [ ] Tạo script/validator inventory phát hiện URL trùng, thiếu license, thiếu reviewer và trạng thái không hợp lệ.

## Step 6 — QA: thiết lập chất lượng và CI

- [ ] Cấu hình formatter, linter, type checker và test runner cho Python.
- [ ] Cấu hình formatter, linter, type checker và test runner cho TypeScript/React Native.
- [ ] Tạo pipeline CI chạy kiểm tra backend, mobile và kiểm tra secret trên mọi pull request.
- [ ] Đảm bảo CI dừng với exit code khác 0 khi một bước lint, type check hoặc test lỗi.
- [ ] Thêm test smoke gọi health check FastAPI.
- [ ] Thêm test smoke render màn hình status của mobile.
- [ ] Thêm contract check sinh TypeScript type từ OpenAPI và fail khi generated file chưa được cập nhật.
- [ ] Viết README root mô tả cách cài, chạy dev, test, lint, eval và build bằng lệnh thật.
- [ ] Chạy từng lệnh từ root trên máy sạch hoặc CI, sau đó cập nhật D-12 bằng đúng lệnh đã chạy thành công.

## Step 7 — Khóa contract dùng chung

- [ ] Định nghĩa Pydantic model cho `TripProfile`, `Itinerary`, `Slot`, `ReviewReport`, `TripState`, `MemoryItem` và tool error envelope.
- [ ] Mô tả rõ ba nhánh hợp lệ của `TripProfile`: `plan`, `ask_user`, `unsupported`.
- [ ] Dùng ISO 8601 và múi giờ `Asia/Ho_Chi_Minh` cho trường ngày/giờ.
- [ ] Phân biệt giá miễn phí đã xác minh (`0`) với giá chưa biết (`null`).
- [ ] Phát OpenAPI schema từ FastAPI và tạo kiểu TypeScript cho mobile từ schema đó.
- [ ] Thêm contract test để phát hiện backend schema và kiểu mobile không đồng bộ.
- [ ] Thêm test cho dữ liệu sai: quá 5 ngày, quá 6 người, giá âm, `slot_ref` không tồn tại và tool error thiếu `code`.

## Step 8 — Backend: dựng harness tối thiểu

- [ ] Tạo Gemini client phía FastAPI với timeout, retry tối đa một lần và output theo JSON Schema.
- [ ] Tạo tool registry có schema input/output và quyền rõ ràng.
- [ ] Cài bản mock hoặc fixture cho ít nhất hai tool: `search_poi` và `get_weather_forecast`.
- [ ] Tạo skill registry chỉ nạp skill trong allowlist.
- [ ] Tạo contract đầu tiên cho `skills/itinerary-planning/` gồm khi dùng, input/output, bước làm, ràng buộc, ví dụ và final check.
- [ ] Ghi event mỗi lần workflow gọi model, tool hoặc skill; mỗi run có `run_id` và mỗi chuyến có `trip_id`.
- [ ] Che secret, approval token, dữ liệu sức khỏe và tọa độ chính xác trước khi ghi trace.
- [ ] Thêm test chứng minh tool ngoài allowlist và skill ngoài allowlist bị từ chối.

## Step 9 — QA/Data: tạo nền cho mock và eval

- [ ] Tạo mock weather HTTP có chế độ success, timeout, `429` và dữ liệu bất thường.
- [ ] Tạo mock booking HTTP có search, hold, confirm và cancel; confirm/cancel thiếu approval phải bị từ chối.
- [ ] Tạo format fixture eval có `case_id`, input, expected, version và cờ synthetic.
- [ ] Tách gold answer vào phần chỉ eval runner đọc được.
- [ ] Tạo runner tối thiểu có thể chạy một case và xuất kết quả JSON có `case_id`, `run_id`, pass/fail và latency.
- [ ] Thêm fixture dữ liệu Đà Lạt nhỏ đủ để test tool registry; mọi record phải có nguồn hoặc nhãn synthetic rõ ràng.

## Step 10 — API Integration: ghép FE và BE sớm

- [ ] Sinh OpenAPI và TypeScript client từ backend scaffold.
- [ ] Cho mobile gọi health/auth endpoint thật qua HTTP adapter trong shared dev.
- [ ] Chạy lại cùng component flow bằng mock adapter để bảo đảm FE không phụ thuộc mạng khi test.
- [ ] Kiểm lỗi `401`, timeout và error envelope được frontend map đúng trạng thái.
- [ ] Chạy smoke E2E React Native → FastAPI → fake repository và lưu kết quả CI.
- [ ] Ghi danh sách contract chưa khóa để xử lý đầu P1.2; không để FE/BE tự tạo tên field khác nhau.

## Cổng hoàn thành

- [ ] Sáu use case đã được nhóm duyệt và không còn thiếu contract hoặc điều kiện chấp nhận làm chặn triển khai.
- [ ] Backend và mobile khởi động bằng lệnh root đã ghi ở D-12.
- [ ] CI chạy lint, type check, test và secret scan thành công.
- [ ] OpenAPI contract sinh được kiểu TypeScript và contract test qua.
- [ ] Mobile chạy được bằng mock adapter và gọi được FastAPI thật qua HTTP adapter.
- [ ] Supabase/Qdrant shared dev được cấu hình; backend health check kết nối được mà không lộ secret.
- [ ] Có source inventory, quy trình duyệt và ít nhất 5 nguồn đã được phân loại.
- [ ] Một agent run thử gọi được ít nhất hai tool, một skill và tạo trace theo đúng thứ tự.
- [ ] Mock booking từ chối confirm khi thiếu approval.
- [ ] Không có secret hoặc tọa độ người dùng chính xác trong repo và trace mẫu.
