## Final gate snapshot ? 2026-12-01

The unchanged --all gate passed on the frozen 904-file source: 1,039 offline, 132 backend integration, 511 Jest, 7 Bun integration and 38 controlled Playwright. Separate live narration passed 2/2. All approved evidence gaps are filled; accepted commit identity is deferred by the user?s explicit request to keep the working tree uncommitted. See `docs/reports/PS3.2.3-release-candidate.md` and the exact 13-item phase checklist.

﻿# PS3.2.3 — Release candidate #70

## Execution refresh — 2026-12-01

User authorized implementation of issue #70, prioritizing existing bugs; ask before adding missing scope. Preserve pre-existing edits. Baseline HEAD: `ef7d195`.

| Task | Dependencies / scope | Acceptance and verification |
| --- | --- | --- |
| DEC-01 tooling (S) | None; models export, contract checker, attributes | Duplicate import removed; LF/CRLF normalize without hiding content drift; Ruff and contract checks pass with existing Bun 1.3.14. |
| DEC-02 shared schema (S) | None; existing 0011 pair and schema evidence | Read-only verify public ledger/table/column/privileges; isolated lifecycle passes. If missing, prepare concrete rollout review and ask for D-28 approval before writes. |
| DEC-03 integration defects (M per defect) | DEC-01; affected service and regression tests | Strict full DB suite runs serially; reproduce failures before fixes; preserve ownership, rollback and no-skip gates. |
| Checkpoint 1 | DEC-01–03 | Fresh Ruff/types/integration evidence; infrastructure failures recorded separately. |
| DEC-04 API/permission/audit (M) | DEC-03; existing tests and operation ledger | Link current operations to executed tests; add only confirmed missing assertions within approved scope; distinguish static links from runtime calls. |
| DEC-05 provider/browser (M per defect) | DEC-03; existing host and E2E specs | Complete controlled mobile/tablet Playwright; seven dependency faults, safe UI, retry/resume without duplicate effects. |
| Checkpoint 2 | DEC-04–05 | Read-only review-agent pass over complete diff and affected callers; repair confirmed regressions. |
| DEC-06 release evidence (M) | All; report/JSON and phase checklist | Unmodified `./scripts/run-ci.sh --all` passes using Bun 1.3.14; tested HEAD plus file hashes recorded; tick only evidenced criteria. Working-tree run is not clean-commit acceptance. |

Risks: DB/browser suites share isolated truncating setup and must run sequentially. D-28 requires team review for shared rollout. Do not commit existing edits without authorization. No new provider/schema/retention/dependency/product scope is authorized.

## Historical baseline

Baseline 2026-11-28: dev = origin/dev 6db8f7f; working tree includes pre-existing auth, mobile and generated changes. Preserve them. Prior targeted audit: 119 backend tests passed, 74 OpenAPI paths and matching generated hashes; release E2E not established.

## Ordered tasks and verification
| Task | Scope / dependencies | Acceptance and verification |
| --- | --- | --- |
| RC-01 | Baseline, git fetch and compare; no dependencies | HEAD equals remote dev; inventory outstanding changes, contract and test evidence |
| RC-02a | AuthContext, HTTP transport, privacy bulk delete; RC-01 | A request/refresh cannot cross login generations; delayed logout cannot clear a newer login; stale bulk delete stops. Jest AuthContext, tourGuideApi and privacy tests |
| RC-02b | AuthService, login audit; RC-01 | Throttled attempts audited without extending failure window; backend auth tests |
| RC-03a | Incident DTOs, graph, checkpoint and pending decision; RC-01 | Report persists 1–3 validated alternatives, completed slots/booking preserved; test 8+ incidents, ≥85% validator pass |
| RC-03b | Incident decision/resume API and OCC; RC-03a | Restart restores exact decision, atomic confirm, stale/concurrent 409; integration tests |
| RC-04 | Incident mobile UI and typed client; RC-03b | Real data, error/retry, restart and pending decision; component + HTTP E2E |
| RC-05a | Trip trace DTO, owner-scoped query and route; RC-01 | Redacted fields, expiry and stable cursor; A/B/foreign-run tests |
| RC-05b | TraceSummary real API, trip selector and pagination; RC-05a | No demo trace, explicit loading/error/empty, component and real HTTP tests |
| RC-06 | Memory suggestion, consent, trip-only and cross-trip; RC-02a | No auto-persistence, correct destination, conflict/expiry/delete; UC-07 eval, API and UI tests |
| RC-07 | Real FastAPI+isolated PostgreSQL E2E harness; RC-01 | Reuse narration integration fixture, synthetic users and controlled provider-boundary failures; run both cities |
| RC-08 | Connected UC-01→02→06, UC-03/04/07 on same user; RC-03–07 | Both cities, three reviewer reports, VI/EN citations, new trip on destination switch |
| RC-09 | A/B isolation; RC-02,05,06,07 | Trip, memory and trace permission, account-switch and destination cases |
| RC-10 | Seven dependency fault cases; RC-07 | Model/Gemini/Qdrant/Supabase/weather/routing/mock booking safe UI, rollback, explicit unavailable |
| RC-11 | Booking changed-price and retry/restart; RC-07 | Stale approval rejected, one effect, correct spend and persisted state |
| RC-12 | Register/login/profile/session/messages/trip/refresh/logout; RC-02,07 | D-18 stateless and D-28 password-reset revocation verified; no unapproved token architecture changes |
| RC-13 | Community and operations role E2E; RC-07 | User/moderator/operator/admin positive and negative, audit logs redacted |
| RC-14a | 18 baseline tables plus 0008 and pending 0011; RC-01 | Table/model/migration/permissions/endpoint ledger; verify shared schema read-only, up/down/re-up isolated |
| RC-14b | D-20 media capability and retention; RC-01 | MinIO live round-trip, cross-owner, rollback or explicit blocker; reconcile obsolete stub documentation |
| RC-15 | API matrix and generated client; RC-02–14 | Each approved endpoint maps DTO/OpenAPI/client/permissions/E2E, no generated diff against release commit |
| RC-16 | Release gate, evidence, issue closure; all | Full CI/evals/E2E passed, no mandatory skips, record commit/API/data/build/migration/model and hashes; close only when verified |

## Checkpoints
- Foundation: RC-01–02; run focused auth tests and mobile typecheck.
- Core: RC-03–06; regenerate API, run affected backend/mobile tests and UC evals.
- E2E: RC-07–13; record controlled vs live results, both cities and both languages.
- Release: RC-14–16; isolated migration checks, full CI, clean generated artifacts and release evidence.

## Risks
- Shared Supabase may differ from local migration ledger. Do not downgrade public schema or apply pending 0011 without team review.
- Existing working-tree changes belong to parallel work; do not discard or stage them as this task.
- D-18 logout does not invalidate a refresh JWT server-side; verify D-28 semantics and escalate if issue requires immediate revocation.
- Media docs conflict with D-20; verify approved retention and actual storage before claiming binary E2E.
- Provider credentials and infrastructure may be unavailable; record skips as unresolved release gates.

Frontend follows current Expo tokens, accessible Vietnamese labels and safe explicit loading/empty/error states. Backend-first generated client workflow; no new dependencies.

## Audit bổ sung và kế hoạch thực thi chi tiết — 2026-11-28

**Kết luận: NO-GO.** HEAD tại thời điểm kiểm tra là `6db8f7f`. Working tree chứa thay đổi chưa commit, trong đó có cả `apps/mobile/openapi.json` và `apps/mobile/src/api/generated/schema.ts` (2.124 dòng thêm, 158 dòng xóa theo git diff). Không dùng trạng thái checklist hoặc test lịch sử để chứng nhận release. Giữ nguyên các thay đổi hiện có. Các trạng thái dưới đây mô tả mức độ bao phủ quan sát được, không phải kết quả chạy test mới.

Kiểm chứng mới trên working tree: `apps/backend/.venv/Scripts/python.exe -B -m unittest tests.test_incident_service tests.test_auth_jwt_flow tests.test_booking_state tests.test_memory_proposals` trả `Ran 50 tests in 343.719s`, `OK`, exit 0. Lệnh `uv run --locked` ban đầu bị từ chối truy cập file lock trong cache uv (os error 5); sử dụng Python trong venv hiện có để chạy nhóm test. Chưa có full CI, E2E, shared schema hoặc live provider evidence mới. Hai reviewer độc lập đã được khởi tạo nhưng các lượt wait đều timeout, chưa có kết quả để tổng hợp; ma trận dựa trên audit trực tiếp và test nêu trên.

### Ma trận nghiệm thu PS3.2.3

Nguồn: `docs/plans/P3.HoanThienVaNop/02-regression-bao-cao-va-demo.md:42`, gồm 13 tiêu chí (issue #70 hiển thị 10 tiêu chí đầu).

| # | Tiêu chí | Trạng thái / bằng chứng hiện có | RC |
| --- | --- | --- | --- |
| 1 | Sinh client và Git sạch | FAIL: generated files khác HEAD; `apps/mobile/scripts/check-generated.ts:8` chỉ so sánh trước/sau generation. | 15 |
| 2 | Sáu UC trên cùng user | PARTIAL: `tests/integration/test_rc_linked_api.py:228` liên kết intake/planner/review; UC-03/04/07 có suite riêng. | 04,06,08 |
| 3 | Hai hành trình và đổi destination | PARTIAL: linked API test tạo hai trip và kiểm tra destination; thiếu đủ sáu UC ở mỗi hành trình mobile. | 08 |
| 4 | A/B trip, memory, trace | PARTIAL: linked API test :261 và auth tests đã có; cần chạy lại trên RC và test đổi tài khoản trên UI. | 09 |
| 5 | Bảy provider lỗi, UI an toàn | PARTIAL: narration HTTP, incident, tool gateway có lỗi kiểm soát; chưa có ma trận UI đầy đủ, nhất là DB và mock booking. | 10 |
| 6 | Changed price, retry/resume | PARTIAL: `test_booking_api.py` có 13 test được ghi nhận đã pass; cần chạy lại và kiểm chứng UI/DB cùng nhau. | 11 |
| 7 | Version và release gate | FAIL: `scripts/run-ci.sh:37,53` chạy DB/Bun integration có điều kiện; chưa chạy Playwright bắt buộc hoặc ghi manifest RC. | 15,16 |
| 8 | Foundation E2E/revocation | PARTIAL: auth và conversation integration riêng; thiếu một chuỗi từ register qua logout/refresh; giải quyết semantics D-18/D-28. | 12 |
| 9 | Role/audit | PARTIAL: `test_community_ops_api.py` có 2 test integration đã được ghi nhận; chạy lại và bổ sung ca role/endpoint còn thiếu. | 13 |
| 10 | Inventory 18 bảng | PARTIAL: `docs/reports/PS3.2.3-schema-coverage.md` đã liệt kê 18 bảng + 2 extension; chưa có kết quả permission test gắn RC. | 14a |
| 11 | API matrix đầy đủ | PARTIAL: `docs/design/application-api-matrix.md` có inventory; cần đối chiếu từng operation với OpenAPI/client/test và trạng thái E2E thực tế. | 15 |
| 12 | Shared schema + migration lifecycle | NOT VERIFIED: chưa có snapshot read-only của shared Supabase và bằng chứng up/down/re-up trên schema cô lập của RC. | 14a |
| 13 | Media capability | NOT VERIFIED: D-20 đã duyệt object storage, matrix đã mô tả MinIO/S3/R2; phase wording còn cũ; thiếu xác nhận retention và live binary E2E của RC. | 14b |

### Wave 1 — Chốt baseline và hoàn thiện tích hợp UI

**RC-01b (P1, prerequisite)** — Kiểm kê branch, HEAD, working tree, generated artifacts, migration ledger, dependency versions và test inventory; xác định commit ứng viên sau khi các thay đổi đang làm được tích hợp. Chạy baseline offline và ghi pass/fail/skip. Không reset/stage thay đổi song song. Nếu dependency hoặc cache lỗi, sửa môi trường hoặc ghi blocker; không đánh dấu PASS dựa trên log cũ. Đầu ra: baseline có commit và danh sách gate còn thiếu.

**RC-04 (P1, sau RC-03b)** — Rà `apps/mobile/src/features/incident/screens/IncidentReportScreen.tsx`, `src/api/client/tourGuideApi.ts`, `tests/IncidentReportScreen.test.tsx` và backend `tests/integration/test_incident_api.py`. Tái sử dụng endpoint report/pending/resume/choose và version hiện có. Kiểm thử report → pending → đóng/mở app → resume → choose; refresh trạng thái từ server khi 409; giữ checkpoint khi weather/model lỗi; giữ completed slots/confirmed booking; A/B không xem được incident của nhau. Component test + real HTTP UI; không thêm demo fallback. Done khi UI và server state đồng nhất sau restart/retry/concurrency ở cả hai destination.

**RC-06 (P1, sau RC-02a)** — Rà `MemoryListScreen.tsx`, `PrivacyCenterScreen.tsx`, `memoryApi.ts`, `MemoryPrivacyScreens.test.tsx`, `tests/integration/test_memory_api.py`. Chứng minh proposal không ghi DB trước consent; confirm ghi đúng owner/scope; decline, expiry, trip-only, update/OCC và delete; tạo trip tiếp theo để chứng minh planner dùng đúng memory đã cho phép; account switch không giữ dữ liệu cũ. Chạy UC-07 eval và real HTTP UI cùng generated client. Done khi không persist ngoài consent và không leak giữa user/destination.

### Wave 2 — Hành trình và lỗi end-to-end

**RC-08 (P1, sau RC-04/06/07)** — Mở rộng `apps/backend/tests/integration/test_rc_linked_api.py` và reuse `apps/mobile/e2e/narration-http.fixture.ts`, `narration-http.spec.ts`, `tests/narration_http_server.py`. Mỗi thành phố: register/login, create trip UC-01, plan UC-02, đọc ba reviewer UC-06, narration VI/EN có citation/no-answer UC-03, incident/resume UC-04, memory consent và trip tiếp theo UC-07. Khi đổi destination phải sinh trip mới, trip cũ không đổi. Xác nhận trip/user/destination/run IDs và state DB qua cả chuỗi; giữ một biến identity xuyên suốt, tránh synthetic JWT cho test foundation. Phân biệt ASGI/API integration, Playwright real HTTP và live provider; báo riêng. Done khi cả hai journey pass và có trace đã redacted.

**RC-09 (P1, regression sau RC-04/06/08)** — Tái sử dụng test A/B hiện có. Thử list/detail/update/delete/review/trace/memory, foreign run ID, cursor và cross-destination; thử logout/login B khi request A đang pending và retry/refresh trễ. Assert 404 hoặc permission status đúng contract, dữ liệu gốc không đổi và UI không lộ cache A. Đầu ra: permission matrix theo endpoint/screen và kết quả final revision.

**RC-10 (P1, sau RC-07/08)** — Chèn lỗi ở dependency boundary của harness hiện có, không mock response tại UI cho suite real HTTP. Model: timeout/429, không bịa itinerary; Gemini Embedding: 429, không tạo citation giả; Qdrant: timeout, no-answer/unavailable; Supabase: DB failure/rollback, không phantom success; weather: unavailable, không bịa forecast và giữ checkpoint; routing: fallback đã duyệt hoặc explicit unavailable, không bịa duration; mock booking: timeout/failure khi hold/confirm, không ghi confirmed hoặc tăng spend sai, retry không duplicate. Với từng lỗi assert HTTP envelope/status, trạng thái loading/error/retry của UI, dữ liệu DB trước/sau, trace và recovery. Chạy hai destination khi logic liên quan; test live smoke riêng nếu cấu hình sẵn. Done khi đủ bảy nhóm và không có silent success, dữ liệu bịa hoặc side effect lặp.

**RC-11 (P1, regression sau RC-10)** — Dùng `tests/integration/test_booking_api.py` làm base. Hold → price change → approval cũ bị từ chối → hiển thị giá mới → approval mới → confirm, kiểm tra cancel, restart/replay và concurrent retry. Assert token single use, đúng user/trip/hold/action/price, đúng booking count và spend. Chỉ mock booking; không phát sinh thanh toán. Done khi backend và UI E2E chứng minh một side effect hợp lệ.

**RC-12 (P1, sau RC-02/07)** — Viết một chuỗi HTTP dùng JWT từ register/login thực, PATCH/GET profile, create/list agent session, send/read messages, trip list/detail, refresh, logout và kiểm chứng semantics revocation. Tái sử dụng `test_auth_jwt_api.py`, `test_profile_conversation_isolation.py`, mobile auth/conversation tests. D-18 stateless logout và D-28 password reset có semantics khác nhau: test refresh sau reset, access expiry/role/inactive user, UI xóa session/cache. Nếu yêu cầu immediate server-side revocation khi logout thì cần team thống nhất trước thay đổi kiến trúc. Done khi approved semantics được tài liệu/test chứng minh; không tự thêm blacklist.

**RC-13 (P1, sau RC-07)** — Rà `test_community_ops_api.py` và role middleware. Test user tạo review/report, moderator xử lý, operator gửi proposal, role có quyền duyệt, admin quản lý config/audit; kiểm tra role trái phép, destination/owner, duplicate report, redaction và persisted `audit_access_logs`. Với UI đã duyệt, chứng minh màn hình gọi API thật; các endpoint vận hành không có UI dùng HTTP E2E. Done khi positive/negative role matrix và audit record có bằng chứng trên RC.

### Wave 3 — Schema, media, contract và freeze

**RC-14a (P1, có thể song song với wave 2)** — Dùng `docs/reports/PS3.2.3-schema-coverage.md`, `docs/DATABASE.txt`, `docs/design/database.md` §1.1 và migration files làm ledger. Thêm kết quả thực tế cho 18 bảng baseline và hai extension, đối chiếu cột, FK owner/destination, constraints/index, retention và permission tests. Đọc metadata shared Supabase qua query read-only; không truncate hay downgrade public. Chạy lifecycle up/down/re-up trên schema cô lập, test cleanup, permissions và migration parity. Migration 0011 chỉ lên shared sau review team. Done khi snapshot diff giải quyết hoặc có blocker cụ thể; có output migration/permission tests.

**RC-14b (P1, song song RC-14a)** — Dùng `test_minio_storage.py` để xác nhận upload/retrieve/download/delete, MIME/size, expiry của URL, cross-owner 404, DB failure compensation và provider unavailable. Đối chiếu D-20 và retention đã duyệt; cập nhật phase wording cũ sau khi xác nhận. Chỉ thử bằng synthetic object trong test storage; không xóa object production. Nếu storage/config/retention chưa sẵn sàng, ghi blocker với biến cấu hình hoặc quyết định thiếu. Done khi live binary round-trip và safety assertions pass, hoặc capability blocker được ghi đúng quy trình.

**RC-15 (P1, sau RC-04–14)** — Với từng method/path trong `docs/design/application-api-matrix.md`, đối chiếu router, explicit DTO, OpenAPI operation, generated TypeScript, client consumer (khi UI được duyệt), permission/error-envelope test và E2E result. Tách planned/retired endpoint có quyết định khỏi endpoint required; không đánh dấu pass chỉ vì route tồn tại. Sau khi backend contract freeze, `bun run api:generate`, `bun run api:check-generated`, `bun run typecheck`; kiểm tra staged và unstaged generated diff. Sau khi nhóm tích hợp commit, kiểm tra `git diff --exit-code HEAD -- apps/mobile/openapi.json apps/mobile/src/api/generated/schema.ts` trên candidate sạch và lưu hashes. Done khi mọi operation bắt buộc có evidence, generated artifacts ở đúng commit và không drift.

**RC-16 (P1, sau toàn bộ)** — Tái sử dụng `scripts/run-ci.sh` và scripts E2E. Bổ sung gate bắt buộc cho full integration, Playwright real HTTP, narration controlled/live theo yêu cầu đã duyệt, eval cần thiết và checks version; phát hiện mandatory skipped tests thay vì chỉ đọc exit code. Chạy trong clean checkout đúng RC, schema test cô lập; tránh suite DB chạy song song nếu dùng chung schema truncate. Lưu report `docs/reports/PS3.2.3-release-candidate.md` và JSON evidence `docs/reports/PS3.2.3-release-evidence.json` (đề xuất tên). Ghi commit, OpenAPI/generated hashes, API/build/data/corpus/fixture/migration/model/graph versions, commands, run/destination IDs, controlled/live, pass/fail/skip, blockers; redacted. Done khi không contract drift, không mandatory fail/skip, không privacy/approval violation, đủ 13 tiêu chí được kiểm chứng hoặc quyết định blocker theo team; chỉ khi đó đề xuất đóng issue.

### Lệnh kiểm chứng (từ D-12, package scripts)

```powershell
# Backend (apps/backend)
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy --explicit-package-bases src
uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v
# Mobile (apps/mobile)
bun run api:generate
bun run api:check-generated
bun run typecheck
bun run lint
bun run test
bun run test:integration
bun run test:e2e
bun run test:e2e:narration
```

Từ root chạy `./scripts/run-ci.sh --all` bằng Git Bash, sau đó các E2E/eval bắt buộc chưa có trong CI. Narration suite có opt-in `NARRATION_E2E_HTTP=1`/`NARRATION_E2E_LIVE=1`; kiểm tra launcher và phân biệt live/controlled. Các lệnh generation/DB test chỉ chạy trong candidate/test environment thích hợp. `uv` cần cache truy cập được. Tên biến cấu hình thiếu phải được ghi nhận, không in giá trị bí mật.

Thứ tự dependency chính: RC-01 → RC-04/06 → RC-08 → RC-09/10/11/12/13 → RC-15 → RC-16. RC-14a/b có thể tiến hành song song với các test tích hợp, nhưng phải hoàn thành trước RC-15/16. RC-02/03/05/07 đã có bằng chứng lịch sử, chỉ mở lại nếu regression cụ thể yêu cầu.

## Kết quả thực thi và các lát cắt còn lại — 2026-11-29

Trạng thái mới nhất ở [release report](../docs/reports/PS3.2.3-release-candidate.md), [version/hash evidence](../docs/reports/PS3.2.3-release-evidence.json) và [snapshot schema chỉ đọc](../docs/reports/PS3.2.3-schema-snapshot.json). Các bảng audit phía trên là baseline lịch sử. **Chưa đủ điều kiện đóng #70.**

Đã triển khai/kiểm chứng: RC-08 API liên kết đủ sáu UC trên cùng JWT đăng ký thật cho hai destination; RC-12 foundation HTTP và reset revocation; sửa test-schema RLS cho reset; RC-14a lifecycle trong transaction/schema tạm; RC-16 chặn skip/expected-failure/empty suite, kiểm Bun/generated tại HEAD, gọi Playwright controlled và sửa exit status của eval thất bại. Component mobile 12/12, toàn bộ Jest 454/454, client HTTP 6/6, narration real-HTTP Playwright 6/6 đã có kết quả. Xem report để phân biệt từng lượt chạy, controlled/live và các giới hạn.

Follow-up 29/11: controlled Playwright toàn bộ **34/34** (mobile/tablet, strict reporter), Jest **463/463**, backend liên quan **82/82**, booking integration **14/14**, storage live **7/7**; Bun 1.3.14 cục bộ đã xác minh. Booking UI/generated client đã nối API, có GET history owner-scoped để mở lại. Bản snapshot schema chi tiết mới ghi nhận 19/20 bảng ORM hiện diện, chỉ thiếu bảng/cột 0011; các cột đang có không lệch type/nullable. Chưa tạo hoặc áp dụng migration mới. Default/check/index/RLS cần đối chiếu ngữ nghĩa; full API ledger, live eval/device và candidate sạch vẫn mở.

Kết quả chốt: backend offline **1.060/1.060**, 91 module, không fail/error/skip (515,929 giây); live narration **2/2** mobile/tablet (56,7 giây). Đã đối chiếu 15 default SQL là tương đương; constraint/index/quyền vẫn cần review. API inventory 97 operations có 79 liên kết test HTTP tĩnh và 12 dòng runtime evidence, chưa phải chứng nhận mọi API. Xem report để biết các lỗi fixture của lượt backend đầu và kết quả chạy lại, không gộp lượt lỗi thành PASS.

Giữ nguyên RC-01…RC-16; hậu tố dưới đây chỉ chia nhỏ parent, không tạo backlog cạnh tranh. Mỗi slice có tối đa ba điều kiện nghiệm thu và khoảng 3–5 file; mở thêm slice nếu khi triển khai vượt phạm vi này.

| Slice / dependencies / scope | File chính | Ba điều kiện nghiệm thu và kiểm chứng |
| --- | --- | --- |
| RC-01 candidate; prerequisite; S | `tasks/todo.md`, report/evidence, generated artifacts | Tích hợp thay đổi đã review; Bun đúng 1.3.14; HEAD và hashes xác định, generated không diff. `bun run api:check-generated`, `git diff --exit-code HEAD -- apps/mobile/openapi.json apps/mobile/src/api/generated/schema.ts` |
| RC-04 UI HTTP; RC-03b/07; M | `e2e/rc-journey.spec.ts` (dự kiến), test host/fixture tái sử dụng, Incident screen/test nếu có lỗi | Report/pending/choose đi API thật; mở lại/409 đọc đúng decision server; lỗi provider giữ checkpoint. Chạy `bun run test:e2e -- e2e/rc-journey.spec.ts` sau khi spec tồn tại |
| RC-06 UI HTTP; RC-02a/07; M | Cùng journey spec/fixture, Memory/Privacy screens và test nếu cần | Trước confirm DB chưa có memory; trip-only/consent/delete đúng scope; đổi account/destination không lộ memory. Component + API integration + real HTTP UI |
| RC-08 UI linkage; RC-04/06; M | Journey spec và fixture/host, `test_rc_linked_api.py` | Một identity xuyên sáu UC; mỗi city có ba reviewer và VI/EN citation/no-answer; tạo trip mới khi switch và giữ trip trước. API và controlled UI slices đã pass; live model quality thuộc RC-16 |
| RC-09 fresh matrix; RC-08; S | `test_rc_linked_api.py`, `AuthContext.test.tsx`, evidence | Đọc/ghi foreign trip/memory/trace bị chặn; late refresh/account switch không lộ A; query đúng destination. Chạy suite isolation hiện có và ghi fresh revision |
| RC-10a model; RC-07/08; M | Journey host, spec fault, planner/narration boundary test | Timeout/429 trả lỗi an toàn; UI retry có kiểm soát; không itinerary/citation bịa hoặc phantom write |
| RC-10b Gemini/Qdrant; RC-07; S | `narration-http.spec.ts`, host, evidence | Controlled HTTP UI đã pass lỗi Gemini/Qdrant/checker; giữ no-answer/citation checks; thêm model-specific case nếu acceptance yêu cầu. Không suy ra live quality từ fixture |
| RC-10c database; RC-07; M | Host dependency `get_db`, fault spec, API transaction test | Lỗi DB trả envelope; UI không success giả; rollback không giữ dữ liệu một phần |
| RC-10d weather/routing; RC-08; M | Host provider transports, fault spec, itinerary/incident tests | Unavailable/fallback đúng contract; UI không bịa forecast/duration; checkpoint/state được bảo toàn |
| RC-10e mock booking; RC-07; M | Booking boundary trong host, fault spec, `test_booking_api.py` | Hold/confirm failure không ghi confirmed; UI retry hiển thị đúng; spend và booking count không nhân đôi |
| RC-11 booking UI; RC-10e; M | Journey spec/host, booking screen nếu đã được duyệt, booking tests | Approval giá cũ bị từ chối; approval mới gắn đúng giá/action; replay/restart/concurrency tạo đúng một effect. Chỉ mock booking |
| RC-12 deployment check; RC-14a review; S | `test_auth_jwt_api.py`, report/evidence | Hai HTTP tests mới đã pass; shared 0011 được team review/deploy; lặp kiểm refresh/reset sau rollout. Không thêm blacklist/logout revocation trái D-18 |
| RC-13 role ledger; RC-07; M | `test_community_ops_api.py`, role middleware tests, API matrix | Positive/negative theo role đã duyệt; owner/destination đúng; audit persisted/redacted. Không tự thêm role ngoài contract |
| RC-14a parity; RC-01; M | schema coverage/snapshot, DB docs, lifecycle test | Snapshot đã chứng minh shared thiếu 0011; lifecycle pass; còn đối chiếu types/defaults/check/index definitions và permission rồi team review shared rollout |
| RC-14b live storage; infrastructure; M | `test_minio_storage.py`, media API tests, report | Health/round-trip/owner/compensation/deleted URL đã pass 7/7; retention theo quyết định hiện có, không tự thêm TTL. Media TTL vẫn cần quyết định nhóm |
| RC-15 operation ledger; RC-04–14; M | `application-api-matrix.md`, contract tests, report/evidence | Mỗi required operation có DTO/client/permission/E2E reference; generate/check/typecheck pass; candidate artifacts khớp HEAD. Không coi endpoint có route là complete |
| RC-16 final evidence; all; M | `run-ci.sh`, release report/JSON, approved eval/build outputs | Chạy `./scripts/run-ci.sh --all` trên candidate sạch không mandatory skip/fail; đủ live eval/device evidence; cả 13 tiêu chí có nguồn. Gate mới đã được unit-tested, full release chưa pass |

### Checkpoint và việc cần nhóm xử lý

Các phần RC-11 đã triển khai để review, giữ nguyên parent ID:

| Slice | Dependencies / file chính | Nghiệm thu và kết quả |
| --- | --- | --- |
| RC-11a | RC-07; booking DTO/router/service và integration test | GET history owner-scoped; 401/404 đúng; không approval/key/raw state. Booking integration 14/14 |
| RC-11b | RC-11a; `bookingApi.ts`, `AuthContext.tsx`, OpenAPI/generated types | Client dùng DTO generated, cùng JWT/session generation; generation/drift/types/lint pass |
| RC-11c | RC-11b; `BookingScreen.tsx`, App/navigation, itinerary quick action, `BookingScreen.test.tsx` | Giá/action rõ trước approval; conflict cần đồng ý lại; retry giữ nguyên key/approval. 7/7 UI unit tests |
| RC-11d | RC-11c; release HTTP host, `rc-journey.spec.ts`, evidence ledger | Real HTTP/DB: giá đổi, khôi phục booking, duyệt hủy riêng, hold failure và mất phản hồi sau commit chỉ có một effect; mobile/tablet pass trong bộ 34/34 |

- RC-08 API và controlled journey UI cho cả hai thành phố đã pass. RC-04/06 vẫn giữ các kiểm chứng bổ sung về fault/resume, trip-only/privacy và eval trong phạm vi parent; không suy ra live quality từ fixtures.
- Sau RC-09–13: đóng ma trận lỗi bảy provider và quyền; suites DB dùng `integration_test` chạy tuần tự. Có thể viết test/doc độc lập song song, không chạy truncate chung song song.
- Trước RC-15/16: team review migration 0011 trước shared deployment; đối chiếu schema detail và chốt media TTL; commit candidate đã review. Bun cục bộ và storage test hiện đã hoạt động; migration pair có sẵn chưa áp dụng public.
- Các lệnh/spec được ghi là dự kiến chỉ là verification mục tiêu, không được đưa vào D-12 như lệnh đã chạy. `--all` đã qua kiểm Bun 1.3.14 và đang chặn generated artifacts chưa có ở HEAD; lỗi prerequisite là BLOCKED, không phải PASS.


### Follow-up RC-12 / RC-13 / RC-14a (29/11)

| Slice | Dependencies / scope | Acceptance and verification |
| --- | --- | --- |
| RC-14a.1 | RC-01; lifecycle integration test, schema evidence; S | Replay migrations in disposable transaction; compare public baseline constraints, indexes, RLS and effective Data API privileges; record discrepancies and missing 0011 separately. |
| RC-12.1 | RC-14a.1; auth integration test, existing 0011 pair; S | Verify reset/refresh/logout on isolated schema, review up/down behavior, commit existing migration pair separately. Shared rollout remains subject to D-28. |
| RC-13.1 | RC-07; community integration test, evidence; S | Exercise anonymous/user/operator/admin role matrix, owner/destination filters and denied mutations; assert persisted audit details and redaction. |

Checkpoint: run isolated DB suites sequentially, record actual outcomes in release evidence, and retain unresolved release gates. Public catalog checks are read-only.
