# P1.3 — Nền Application API và LangGraph

**Mục tiêu:** Hoàn thiện Application API và LangGraph còn thiếu sau P1.2, chia 18 bảng cho đúng phase và chuẩn bị cho P2/P3.

**Thời điểm:** Thực hiện ngay sau P1.2 và trước khi khóa contract P2.1. Công việc có thể chia song song theo dependency bên dưới; không sửa kế hoạch hoặc contract P1.2 khi P1.2 đang chạy.

**Chủ trì:** Minh (FastAPI/auth/LangGraph), An (database/privacy), Khánh (OpenAPI/mobile integration), các chủ UC review graph contract liên quan.

**Phụ thuộc:** P1.2 đã khóa `TripProfile` API và hoàn tất luồng UC-01 hiện tại; D-18/D-19 đã được ghi trong `docs/product/decisions.md`; schema đề xuất 18 bảng nằm tại `docs/DATABASE.txt`.

> P1.2 đã bắt đầu auth/session, hội thoại và intake LangGraph. P1.3 chỉ kiểm tra và hoàn thiện phần chưa xong; không tạo lại endpoint, model, migration hoặc graph đã đạt test ở P1.2.

## Ranh giới kiến trúc

- Giữ một deployable tại `apps/backend/`; không tạo top-level `ai/` hoặc service AI riêng.
- FastAPI router gọi service; service gọi LangGraph khi luồng cần agent/model.
- Auth, CRUD, permission, validator, approval, retention và audit là code deterministic, không chạy qua LLM node.
- LangGraph code nằm tại `apps/backend/src/agentic/` và không được thay thế DTO/OpenAPI hoặc trả raw graph state cho mobile.
- Mỗi endpoint lấy owner từ JWT `sub`, nhận `AsyncSession` theo request, commit/rollback tại ranh giới use case và không giữ transaction khi graph interrupt chờ người dùng.
- P1.3 không đổi hành vi UC-01 đã được P1.2 khóa; việc bọc UC-01 vào graph phải giữ nguyên HTTP request/response và error envelope.

## Các luồng chạy song song

| Workstream          | Phạm vi                                                                                            | Mốc đồng bộ                                                                       |
| ------------------- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| Application API     | Auth/session, profile, agent session/message, API inventory, database model/migration và OpenAPI   | Contract API foundation khóa trước khi mobile tích hợp các màn hình ngoài UC |
| Agentic/LangGraph   | Graph state/node, checkpoint/interrupt và trace                                                    | UC-01 giữ contract cũ; nền graph sẵn sàng cho UC-02/03/04/06                     |
| Data/Infrastructure | Kế hoạch migration cho 18 bảng, test schema cô lập, retention và quyền database role FastAPI | Mỗi nhóm bảng có phase phụ trách và rollback trước khi sử dụng             |
| QA/API Integration  | Contract test, auth A/B, graph parity, OpenAPI generated client và E2E                             | Không cho P2 bắt đầu nếu auth/owner hoặc graph parity chưa qua                 |

## PS1.3.1 — Khóa danh sách API và kế hoạch migration 18 bảng

- [x] Lập ma trận endpoint → DTO → service/workflow → bảng → phase → test cho toàn bộ chức năng application đã duyệt; sáu UC chỉ là một phần của ma trận.
- [x] Phân bổ bảng theo phase: P1.3 sở hữu `users`, `user_sessions`, `user_profiles`, `agent_sessions`, `messages`, `media_files`; P2.3 sở hữu `trip_alerts`, `trip_summaries` và hardening `trip_states`/`approval_records`; P3.1 sở hữu `place_reviews`, `review_reports`, `review_moderation_logs`, `operator_proposals`, `audit_access_logs`, `system_configs`; bốn bảng baseline được tái sử dụng.
- [x] Đồng bộ `docs/DATABASE.txt` với `docs/design/database.md`, D-18/D-19 và migration hiện có; 18/18 bảng có DDL/model trong repo và hiện diện trên shared Supabase theo `docs/reports/PS1.3.1-supabase-verification-2026-11-12.md`. E2E toàn ứng dụng vẫn chưa xác nhận.
- [x] Định nghĩa quy tắc migration: up/down versioned, chạy lặp an toàn trên database mới, không sửa migration đã áp dụng, và có schema integration-test tương ứng.
- [x] Xác định foreign key/owner/destination/retention cho từng bảng; không chấp nhận bảng người dùng thiếu owner filter hoặc dùng `user_id` từ request body.
- [x] Ghi media binary unavailable vì thiếu provider/quyền object/retention đã duyệt; stub hiện có trả 503 và chưa chứng minh upload/download.
- [x] Cập nhật ma trận độ phủ trong `docs/plans/README.md` và cổng P3.2 để mọi bảng/API có phase owner và yêu cầu bằng chứng E2E.

> Bằng chứng PS1.3.1: `docs/design/application-api-matrix.md` (danh mục route và trạng thái), `docs/design/database.md` §1.1–1.2 (sổ cái 18 bảng, FK/owner/destination/retention và quy tắc migration), `docs/DATABASE.txt` (schema), `docs/reports/PS1.3.1-supabase-verification-2026-11-12.md` (shared Supabase), ma trận `docs/plans/README.md`, cổng `PS3.2.3`. Checklist này xác nhận **kế hoạch và schema đã đối chiếu**, không xác nhận mọi API/E2E đã hoàn thành.

## PS1.3.2 — Database: auth, profile và conversation foundation

- [X] Tạo migration kế tiếp cho `users`, `user_sessions`, `user_profiles`, `agent_sessions`, `messages`, `media_files` đúng schema đã duyệt; không sửa `0001_init.sql` đã tồn tại.
- [X] Thêm foreign key owner từ các bảng application mới và hardening phù hợp cho bốn bảng hiện có bằng migration mới; giữ kiểu `user_id VARCHAR(128)` tương thích JWT `sub`.
- [X] Không dùng `auth.uid()` hoặc Supabase Auth policy; thu hồi Data API/public role và chỉ cho database role FastAPI truy cập theo quyết định D-18.
- [X] Tạo SQLAlchemy model tương ứng trong `apps/backend/src/models/`; endpoint không trả model trực tiếp.
- [X] Cập nhật setup schema integration test để tạo đủ nhóm bảng P1.3 và giữ public schema không thể bị test role ghi nhầm.
- [X] Viết test constraint cho email normalized unique, password/refresh token chỉ lưu hash, session revoked/expired, owner foreign key, cascade hợp lý và message ordering.
- [X] Viết rollback test cho migration mới; downgrade không được xóa hoặc thay đổi bốn bảng P1 đã có.
- [X] Cập nhật retention procedure cho session hết hạn và dữ liệu application được duyệt; không tự đặt TTL cho bảng chưa có quyết định.

> Bằng chứng: `0005_application_schema` (bảng) + `0006_auth_conversation_hardening` (constraint, FK owner P1, retention session, thu hồi quyền D-18); model `apps/backend/src/models/`; `scripts/setup_test_db.py`; test `tests/test_auth_conversation_hardening_migration.py`, `tests/test_models.py`, `tests/test_setup_test_db.py`, `tests/test_retention.py`, `tests/integration/test_auth_conversation_schema.py`. Up/down/re-up đã chạy trên PostgreSQL 15 cục bộ; shared Supabase có 7/7 migration và 18/18 bảng, integration schema đạt 13/13 bài test theo báo cáo PS1.3.1.

## PS1.3.3 — Application API: xác thực tự quản

**Endpoint contract tối thiểu:**

- `POST /api/auth/register`
- `POST /api/auth/login`
- `POST /api/auth/refresh`
- `POST /api/auth/logout`
- `GET /api/auth/session`

- [x] Định nghĩa request/response DTO riêng cho register/login/refresh/session; không trả `password_hash`, `refresh_token_hash` hoặc database model.
- [x] Chuẩn hóa email và dùng scrypt của Python stdlib với salt ngẫu nhiên; không lưu mật khẩu thô.
- [x] Phát access JWT ngắn hạn có `sub`/`sid`/`exp`; lưu refresh token dạng hash, rotate khi refresh và revoke khi logout/reuse.
- [x] Phân biệt `401` credential/token sai, `409` email tồn tại, `422` input sai và `503` database/config unavailable bằng error envelope chung.
- [x] Rate limit 5 lần login thất bại trong 15 phút theo fingerprint HMAC của email; audit success/failure/lockout không lưu email, password hoặc token thô.
- [x] Viết test register/login/refresh rotation/logout/replay, banned/disabled user, expired token, malformed JWT và hai user A/B.
- [x] Phát OpenAPI auth và sinh generated client; `bun run api:check-generated` đạt. Mobile auth UI vẫn thuộc PS1.3.6.

> Bằng chứng: `src/modules/auth/auth_router.py`, `auth_service.py`, `src/app.py`, `tests/test_auth_jwt_flow.py`, `tests/integration/test_auth_jwt_api.py` và generated OpenAPI/TypeScript. Kiểm thử HTTP auth/role/A-B chạy bằng `app_test_role` trên schema `integration_test`; mobile auth UI/E2E toàn luồng vẫn thuộc PS1.3.6.

## PS1.3.4 — Application API: profile, hội thoại và media metadata

**Endpoint contract tối thiểu:**

- `GET/PATCH /api/profile`
- `GET/POST /api/agent-sessions`
- `GET/PATCH/DELETE /api/agent-sessions/{agent_session_id}`
- `GET/POST /api/agent-sessions/{agent_session_id}/messages`
- [X] Media object storage: phê duyệt MinIO S3-compatible cho local/dev (D-20); multipart upload POST /api/media, detail GET /api/media/{id} với presigned URL (hỗ trợ STORAGE_PUBLIC_URL_PREFIX cho mobile), DELETE /api/media/{id} và user media cleanup, cô lập chủ sở hữu 404 anti-leak, rollback bồi hoàn khi DB lỗi.

- [X] Tạo DTO cho profile, session summary/detail, message page/create và media metadata; owner không có trong request/response công khai.
- [X] Tạo service truy vấn trực tiếp bằng request-scoped `AsyncSession`, luôn lọc owner và destination khi có.
- [X] Dùng pagination/cursor ổn định cho session/message list; không tải toàn bộ lịch sử vào một response hoặc graph prompt.
- [X] Redact nội dung nhạy cảm trước khi lưu summary/metadata; message raw không tự động trở thành instruction hoặc memory dài hạn.
- [X] Archive/delete session theo policy đã duyệt; không cascade xóa trip state nếu session hội thoại bị xóa.
- [X] Viết test cross-user existence leak, pagination, archive, empty state, message order, invalid destination và database rollback.
- [X] Phát OpenAPI và generated client; thêm contract test bảo đảm mobile không tự định nghĩa type song song.

> Bằng chứng PS1.3.4: `apps/backend/src/modules/profile/`, `apps/backend/src/modules/conversation/`, `apps/backend/src/modules/media/`; test `tests/test_profile_api.py`, `tests/test_conversation_api.py`, `tests/test_media_api.py`; mobile client wrapper `apps/mobile/src/api/client/tourGuideApi.ts` và generated schema `apps/mobile/src/api/generated/schema.ts` đồng bộ 0 contract drift.

## PS1.3.5 — Nền LangGraph trong FastAPI

**Cấu trúc tạo mới:**

```text
apps/backend/src/agentic/
  runtime/            # AuthenticatedRunContext, dependency và lỗi; không chứa secret/raw token
  state/              # Shared graph state contracts, không phải ORM model
  model/              # Lớp LangChain multi-provider và structured output
  workflows/          # Graph LangGraph và node theo từng luồng
  tools/ skills/ trace/ memory/
```

- [X] Khóa `AuthenticatedRunContext(user_id, run_id, trip_id?, destination_id?, actor_role)` và cấm graph/node nhận `user_id` từ model output hoặc request body.
- [X] Service gọi graph bằng Pydantic input + authenticated context + request-scoped session và nhận Pydantic result/progress; router không import graph node trực tiếp.
- [X] Bọc luồng intake UC-01 đã hoàn thành vào LangGraph nhưng giữ nguyên HTTP DTO, status code, error envelope và giới hạn hai lần sửa schema.
- [X] Tách deterministic validation/router rule khỏi LLM node; node chỉ nhận tool/service capability được cấp.
- [X] Tích hợp checkpoint adapter với `trip_states.version`; interrupt phải commit checkpoint rồi đóng transaction trước khi trả response.
- [X] Ghi trace cho graph/node/edge/interrupt/resume mà không ghi prompt, credential hoặc state nhạy cảm thô.
- [X] Dùng lại fixture P1.2 để đối chiếu output/route/status trước và sau khi bọc graph; timeout/invalid output không làm mất profile đã commit.
- [X] Viết test node không thể gọi tool ngoài allowlist, reviewer context không có write capability và graph không tạo session database global.

> Bằng chứng PS1.3.5: `apps/backend/src/agentic/`; graph tests `tests/test_intake_agent.py`, `tests/test_trip_workflow_graph.py`, `tests/test_trip_workflow_service.py`, `tests/test_trip_profile_workflow.py`, `tests/test_trip_workflow_limits.py`.

> Tiến độ 12/11/2026 (D-21): `AuthenticatedRunContext`, service gọi graph `trip` với context đã xác thực và session theo request đã có cho lệnh `intake` và `plan`; mobile đã gọi `POST/PATCH /api/trips` qua generated client. Checklist chưa tick vì chưa chạy E2E đầy đủ.

## PS1.3.6 — Mobile/API integration foundation

- [x] Sinh lại TypeScript client sau khi auth/profile/session contracts được khóa.
- [x] Tạo navigation guard dựa trên auth session từ FastAPI; không kết nối Supabase trực tiếp.
- [x] Tích hợp register/login/logout/refresh và xử lý token expiry/retry mà không ghi token vào log.
- [x] Tạo màn hình profile và danh sách hội thoại tối thiểu bằng generated client.
- [ ] Giữ luồng UC-01 đang có; chỉ thay adapter gọi API nếu generated contract yêu cầu và không đổi UI behavior đã kiểm.
- [ ] Chạy E2E register → login → tạo agent session → UC-01 → reload session; user B không đọc session/trip của A.
- [ ] Thêm component/integration test cho `401`, refresh success/failure, empty conversation, archived session và backend unavailable.

## PS1.3.7 — Cổng foundation trước P2

- [X] Auth/session/profile/conversation API gọi được, có OpenAPI và generated client không drift.
- [X] P1.2 UC-01 chạy qua LangGraph mà vẫn đạt toàn bộ contract/eval gate P1.2.
- [X] Migration mới chạy up/down trên schema test; bốn bảng hiện có không bị nhân bản hoặc mất dữ liệu.
- [X] Test A/B cho users, sessions, conversations, trip state và trace có 0 cross-user leak.
- [X] Không có plaintext password/refresh token, JWT, secret, precise coordinate hoặc health data trong database log/trace/fixture.
- [X] `apps/backend/src/agentic/` là vị trí duy nhất của LangGraph orchestration; không có top-level `ai/` hoặc provider call từ mobile.
- [X] README kế hoạch và các P2/P3 đã chỉ rõ workstream Application API và Agentic/LangGraph song song.

> Bằng chứng PS1.3.7: `docs/reports/PS1.3.7-foundation-gate.md`; test suite toàn diện `apps/backend/tests/test_ps1_3_7_foundation_gate.py` và eval runner `scripts/run_eval.py` vượt qua 15/15 fixture UC-01.
