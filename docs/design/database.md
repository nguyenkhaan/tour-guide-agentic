# Thiết kế Cơ sở Dữ liệu (Database Design — MVP Specification)

> Tài liệu này đặc tả chi tiết kiến trúc lưu trữ, lược đồ quan hệ (DDL), cấu trúc JSONB, ràng buộc toàn vẹn, chỉ mục (indexes), kiểm soát đồng thời (OCC), quyền truy cập database (D-18), quy trình dọn dẹp dữ liệu (retention purge) và ma trận độ phủ Use Case / User Story / Unit & Integration Test cho cơ sở dữ liệu quan hệ của hệ thống **Tour Guide Agent (MVP)**.

---

## 1. Nguyên tắc thiết kế và Phạm vi lưu trữ

> **Ranh giới tài liệu:** Bốn bảng `trip_states`, `memory_items`, `approval_records`, `trace_events` là baseline persistence cho UC. Lược đồ application đầy đủ có 18 bảng trong `docs/DATABASE.txt`. Migration `0001` tạo bốn bảng baseline; `0005` tạo 14 bảng còn lại, `0006` và `0007` harden constraint/quyền. Kết quả kiểm tra chỉ đọc trên shared Supabase ngày 12/11/2026 ở `docs/reports/PS1.3.1-supabase-verification-2026-11-12.md` xác nhận 18/18 bảng và 7 migration applied; việc này chưa chứng minh API/E2E của phase sở hữu đã hoàn tất.

1. **Hệ quản trị CSDL:** Supabase Postgres (PostgreSQL 15+).
2. **Cơ chế truy cập (D-04, D-15):**
   - `FastAPI` là lớp duy nhất kết nối trực tiếp đến database thông qua `SQLAlchemy (asyncio)` và driver `asyncpg`.
   - Ứng dụng di động (React Native) tuyệt đối không kết nối trực tiếp tới Supabase/Postgres.
   - Không tạo thêm domain layer hay repository layer. `db.py` cung cấp `get_db()` tạo một `AsyncSession` mới cho từng HTTP request và đóng ngay sau khi request kết thúc; transaction được `commit`/`rollback` tại ranh giới của từng use case. Không giữ transaction mở trong lúc chờ người dùng phản hồi (human-in-the-loop).
3. **Phạm vi lưu trữ (D-04, D-05, D-14, D-15):**
   - **Bốn bảng baseline UC trong Postgres (thuộc lược đồ application 18 bảng):**
     1. `trip_states`: Hồ sơ chuyến đi, lịch trình, kết quả review, tiến độ, đặt chỗ giả lập, checkpoint khôi phục phiên và bản tóm tắt nén ngữ cảnh (UC-01, UC-02, UC-04, UC-06).
     2. `memory_items`: Bộ nhớ dài hạn về sở thích và lưu ý của du khách qua nhiều chuyến đi (UC-07).
     3. `approval_records`: Cổng phê duyệt của người dùng (Human Approval Gate) cho các thao tác đặt chỗ/hủy chỗ giả lập (`confirm_booking`, `cancel_booking`).
     4. `trace_events`: Bảng append-only JSONB tối giản lưu nhật ký thực thi, đo lường token/chi phí và vết phối hợp đa tác tử phục vụ màn hình tiến trình trên Mobile và Eval Runner (UC-01..UC-07).
   - **Không lưu trong Postgres:**
     - Danh mục điểm đến (`manifest.yaml`), POI (`pois.json`), vùng hạn chế (`restrictions.yaml`), nguồn (`sources.yaml`) và ma trận di chuyển (`travel_matrix.json`) được quản lý dạng file versioned tại `data/destinations/<destination_id>/` và nạp qua `DestinationRegistry`.
     - Kho tri thức thuyết minh (RAG corpus) được nhúng vector bằng `gemini-embedding-2` (768 chiều) và lưu trên **Qdrant Cloud Free** (D-05).
4. **Cô lập dữ liệu theo Chủ sở hữu và Địa điểm (Data & Destination Isolation — D-09, D-14):**
   - Mọi bảng dữ liệu cá nhân gắn owner trực tiếp hoặc qua bản ghi cha; bảng config/audit nội bộ dùng role thay vì owner phổ thông. Owner lấy từ claim `sub` của JWT đã được FastAPI xác thực. Tuyệt đối không tin `user_id` từ body hoặc query params của client.
   - Mọi truy vấn đọc/ghi dữ liệu cá nhân lọc owner và `destination_id` khi có địa điểm; đối với bảng con thiếu cột destination, join qua bản ghi cha và xác minh cùng owner/destination. Truy vấn public review chỉ đọc bản ghi `status=public` theo `destination_id` và `poi_id`.
   - Từ migration `0006_auth_conversation_hardening`, `user_id` của cả bốn bảng là foreign key tới `users(user_id)` với `ON DELETE CASCADE` (kiểu vẫn là `VARCHAR(128)` khớp JWT `sub`). `trace_events.user_id` vẫn cho phép `NULL` với trace hệ thống. Lược đồ đầy đủ của các bảng application (`users`, `user_sessions`, `user_profiles`, `agent_sessions`, `messages`, `media_files` …) nằm ở `docs/DATABASE.txt` và migration `0005`/`0006`.
5. **Chính sách lưu giữ & xóa dữ liệu (Retention Policy — D-08):**
   - `trip_states`: TTL **30 ngày** kể từ `updated_at`. Khi người dùng xóa chuyến đi trên ứng dụng: đánh dấu soft-delete (`deleted_at = NOW()`) để ẩn ngay lập tức khỏi mọi truy vấn, đồng thời xóa các `trace_events` gắn với chuyến đi đó để không lưu lại payload cá nhân; sau đó job định kỳ hard-delete bản ghi chuyến đi.
   - `memory_items`: TTL **90 ngày** đối với sở thích thông thường (`sensitivity = 'normal'`); **30 ngày** đối với dữ liệu nhạy cảm (`sensitivity = 'sensitive'`, bắt buộc có `consent_at`). Nếu người dùng từ chối consent, dữ liệu nhạy cảm chỉ dùng tạm trong phiên (in-memory), không ghi xuống DB.
   - `approval_records`: Hiệu lực ngắn hạn (**10 phút** cho trạng thái `pending`), chỉ dùng một lần duy nhất (`single-use`). Các bản ghi đã dùng/thu hồi (`consumed`, `revoked`) giữ tối đa **30 ngày** để đối soát hoặc xóa cascade theo chuyến đi.
   - `user_sessions`: từ 2026-11-12 auth dùng JWT stateless (D-18) nên backend không còn ghi bảng này; bảng và hàm purge (`expires_at < NOW()`) được giữ nguyên cho dữ liệu cũ cho tới khi có migration được duyệt. Các bảng application khác (`agent_sessions`, `messages`, `media_files`, …) chưa có quyết định retention nên **không** bị purge tự động.
   - `trace_events`: TTL **14 ngày**. Toàn bộ PII, tọa độ chính xác của người dùng, dữ liệu sức khỏe, approval token thô và secret phải được che mờ (redacted) hoặc làm thô tới mức thành phố trước khi `INSERT`.

---

### 1.1. Sổ cái 18 bảng và phase chịu trách nhiệm

Đây là trạng thái schema trong repo ngày 12/11/2026, đã được đối chiếu chỉ đọc với shared Supabase trong báo cáo PS1.3.1. `0001` có 4 bảng; `0005` đã tạo 14 bảng còn lại sớm để mở đường cho module; `0006` thêm owner/FK/quyền, `0007` harden quan hệ trip. Số bảng chưa có DDL/model trong repo hoặc chưa hiện diện trên shared Supabase là **0**, nhưng nhiều API và E2E còn thiếu. Phase sở hữu dưới đây chịu trách nhiệm kết thúc contract, permission, integration/E2E; không tạo lại bảng đã có.

| Bảng | Phase; migration trong repo | Owner/FK và destination khi truy vấn | Retention đã duyệt |
| --- | --- | --- | --- |
| `users` | P1.3; `0005/0006`, D-28 `0011` | `user_id` là PK do server tạo lúc đăng ký; request sau đăng nhập dùng JWT `sub`; không có destination | Chưa có TTL |
| `password_reset_challenges` | D-28; `0011` hiện diện trên shared, kiểm chỉ đọc 01/12/2026 | PK/FK `user_id → users` cascade; chỉ FastAPI; RLS và revoke Data API | Mỗi tài khoản một dòng, OTP/token hết hạn sau 10 phút, digest bị xóa sau khi dùng |
| `user_sessions` | P1.3; `0005/0006`; không còn được ghi (JWT stateless, D-18) | FK `user_id → users`; chỉ owner | Xóa khi `expires_at` qua hạn |
| `user_profiles` | P1.3; `0005` | PK/FK `user_id → users`; chỉ owner | Chưa có TTL |
| `agent_sessions` | P1.3; `0005/0009/0010/0013` | FK owner → users; lọc `destination_id` nếu có; `assistant_chat` không có `trip_id` hay `destination_id` | Chưa có TTL |
| `messages` | P1.3; `0005/0006` | FK owner → users và FK ghép `(agent_session_id,user_id)` → session; destination qua session | Chưa có TTL |
| `media_files` | P1.3; `0005`, D-20 | FK owner → users, FK nullable message; destination qua message/session nếu gắn message | Chưa có TTL riêng; binary S3-compatible, URL 3600s |
| `trip_states` | P1.1 baseline, P2.3 hardening; `0001/0006/0007` | FK owner → users; lọc destination khi đã xác định, draft có thể NULL | 30 ngày từ cập nhật/soft delete theo D-08 |
| `memory_items` | P1.1 baseline, P3.1 UC-07; `0001/0006` | FK owner → users; `scope=global` không có destination, `scope=destination` phải có | 90 ngày normal; 30 ngày sensitive có consent |
| `approval_records` | P1.1 baseline, P2.3 hardening; `0001/0006/0007` | FK owner → users và FK ghép trip/owner/destination | Pending 10 phút; consumed/revoked tối đa 30 ngày |
| `trace_events` | P1.1 baseline, P3.1 viewer; `0001/0006/0007` | FK nullable owner → users cho trace hệ thống; trip trace có owner; destination khi có | 14 ngày, redact payload |
| `trip_alerts` | P2.3; `0005/0007` | FK ghép trip/owner/destination; lọc cả ba | Cascade khi trip bị xóa; chưa có TTL riêng |
| `trip_summaries` | P2.3; `0005/0007` | FK ghép trip/owner/destination; version phải khớp trip lúc ghi | Cascade khi trip bị xóa; chưa có TTL riêng |
| `place_reviews` | P3.1; `0005` | FK owner → users; `destination_id` và POI phải hợp lệ | Chưa có TTL |
| `review_reports` | P3.1; `0005` | FK `reporter_user_id → users`, FK review; destination qua review | Chưa có TTL |
| `review_moderation_logs` | P3.1; `0005` | FK moderator → users, FK review; role operator/admin, destination qua review | Chưa có TTL |
| `operator_proposals` | P3.1; `0005` | FK submitter/reviewer → users; `destination_id` khi đề xuất gắn địa điểm; role quyết định | Chưa có TTL |
| `audit_access_logs` | P3.1; `0005` | Actor/subject ID là dấu vết, không phải FK; admin-only; không có cột destination, kiểm scope tài nguyên khi có | Chưa có TTL |
| `system_configs` | P3.1; `0005` | FK updater → users; admin-only, global không có destination | Chưa có TTL |
| `poi_images` | P2.1; `0008` | Công khai đã xác minh nguồn/giấy phép; lọc theo `destination_id` và `poi_id`. Hiện **không** được API đọc: ảnh POI chỉ lấy từ `images[]` trong `data/destinations/<id>/pois.yaml` | Chưa có TTL |

Các bảng không có TTL riêng không được tự purge; xóa cascade theo FK vẫn áp dụng. Với `media_files` chưa gắn message và `audit_access_logs` không có destination column, service phải kiểm tra phạm vi qua context/record liên quan khi có và không được suy diễn destination từ ID. Nếu không chứng minh được phạm vi, từ chối thao tác.

### 1.2. Quy tắc migration cho phần việc tiếp theo

1. Mỗi thay đổi schema mới là một cặp `NNNN_name.sql` và `NNNN_name.down.sql` có version trong `schema_migrations`. Không sửa migration đã áp dụng và không nhân bản 18 bảng.
2. Trước khi upgrade shared Supabase, chạy trên schema/database mới cô lập: upgrade từ đầu → kiểm đủ 18 bảng/FK/quyền/retention → chạy lại upgrade không đổi dữ liệu → downgrade đúng cặp mới → upgrade lại. Rollback không được xóa bốn bảng baseline hoặc âm thầm khôi phục policy `auth.uid()`.
3. Mỗi migration có schema integration test cho forward, rollback, re-upgrade, constraint/owner/destination/role/retention liên quan. Dữ liệu không hợp lệ phải làm migration fail rõ ràng; không tự xóa hoặc sửa dữ liệu để qua migration.
4. Kiểm shared Supabase bằng `migrate.py status` và backup/plan rollback trước khi áp dụng; sau upgrade chạy lại schema integration/permission test. Không suy ra deployment từ file migration trong repo.

## 2. Sơ đồ Quan hệ Thực thể (ERD)

```mermaid
erDiagram
    TRIP_STATES ||--o{ APPROVAL_RECORDS : "gắn với"
    TRIP_STATES ||--o{ TRACE_EVENTS : "ghi vết"

    TRIP_STATES {
        uuid trip_id PK
        varchar user_id
        varchar destination_id "NULL khi draft (ask_user/unsupported)"
        varchar requested_destination "Tên địa điểm thô khách nhập"
        varchar title
        date start_date
        date end_date
        varchar status "draft | planned | in_progress | completed | cancelled"
        int version "OCC version (>= 1)"
        jsonb state_json "TripState payload đầy đủ"
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
        timestamptz expires_at "TTL 30 ngày"
    }

    MEMORY_ITEMS {
        uuid memory_id PK
        varchar user_id
        varchar scope "global | destination"
        varchar destination_id "NULL nếu global, NOT NULL nếu destination"
        varchar kind "Phân loại sở thích (dietary_allergy, food, pace...)"
        varchar sensitivity "normal | sensitive"
        jsonb value "Nội dung sở thích có cấu trúc"
        text source "Câu nói/xác nhận gốc của người dùng"
        timestamptz consent_at "Bắt buộc nếu sensitive"
        timestamptz created_at
        timestamptz updated_at
        timestamptz expires_at "TTL 90 ngày (normal) / 30 ngày (sensitive)"
    }

    APPROVAL_RECORDS {
        uuid approval_id PK
        varchar user_id
        uuid trip_id FK
        varchar destination_id
        varchar action "confirm | cancel"
        varchar hold_id "Bắt buộc khi confirm"
        varchar booking_id "Dùng khi cancel booking đã xác nhận"
        bigint displayed_price_vnd "Giá VND hiển thị khi người dùng duyệt"
        varchar idempotency_key "Khóa chống lặp theo user"
        varchar status "pending | consumed | expired | revoked"
        timestamptz created_at
        timestamptz expires_at "TTL 10 phút cho pending"
        timestamptz used_at "Thời điểm tiêu thụ token"
    }

    TRACE_EVENTS {
        uuid event_id PK
        varchar run_id
        varchar feature "Feature chính của run; 0014"
        uuid trip_id "NULL nếu trace ngoài phạm vi trip"
        varchar user_id "NULL cho sự kiện hệ thống"
        varchar destination_id "NULL khi intake chưa rõ điểm đến"
        varchar node "intake | planner | validator | local_expert | ..."
        varchar event_type "workflow_step | model_call | tool_call | ..."
        jsonb payload "Chi tiết event đã che mờ PII/secret/tọa độ"
        timestamptz created_at
        timestamptz expires_at "TTL 14 ngày"
    }
```

---

## 3. Đặc tả chi tiết các Bảng dữ liệu

### 3.1. Bảng `trip_states`
Quản lý vòng đời chuyến đi từ lúc thu thập nhu cầu (UC-01), lập lịch trình (UC-02), hội đồng 3 agent review (UC-06), đến điều chỉnh sự cố, tạm dừng/tiếp tục (resume) và nén ngữ cảnh (UC-04).

| Tên cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `trip_id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Khóa chính định danh chuyến đi. |
| `user_id` | `VARCHAR(128)` | `NOT NULL` | Chủ sở hữu chuyến đi (trích từ JWT `sub`). |
| `destination_id` | `VARCHAR(64)` | `NULL` | Slug điểm đến từ registry (`da-lat`, `nha-trang`). Chỉ được `NULL` khi `status IN ('draft', 'cancelled')` (nhánh `ask_user` chưa rõ điểm đến hoặc `unsupported`); bắt buộc `NOT NULL` khi `status IN ('planned', 'in_progress', 'completed')`. |
| `requested_destination` | `VARCHAR(255)` | `NULL` | Tên địa điểm nguyên văn người dùng yêu cầu (dùng để phản hồi khi `route = 'unsupported'`, ví dụ `"Bangkok"`). |
| `title` | `VARCHAR(255)` | `NULL` | Tên hiển thị chuyến đi (ví dụ: `"Đà Lạt 3N2Đ gia đình"`). |
| `start_date` | `DATE` | `NULL` | Ngày bắt đầu chuyến đi (tối đa 5 ngày tính cả ngày đầu/cuối). |
| `end_date` | `DATE` | `NULL` | Ngày kết thúc chuyến đi (`end_date >= start_date` và không quá 5 ngày). |
| `status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'draft'` | Trạng thái chuyến đi: `'draft'`, `'planned'`, `'in_progress'`, `'completed'`, `'cancelled'`. |
| `version` | `INTEGER` | `NOT NULL DEFAULT 1` | Bộ đếm phiên bản phục vụ **Optimistic Concurrency Control (OCC)** khi cập nhật/resume. |
| `state_json` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | Toàn bộ dữ liệu trạng thái chuyến đi theo schema chuẩn mục 4.1. |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm khởi tạo bản ghi. |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm cập nhật trạng thái gần nhất. |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm người dùng xóa chuyến đi (soft-delete — ẩn ngay lập tức). |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Hạn lưu trữ (mặc định `NOW() + INTERVAL '30 days'`, gia hạn khi cập nhật). |

*Ràng buộc & Chỉ mục:*
```sql
CONSTRAINT ck_trip_dates CHECK (
    end_date IS NULL OR start_date IS NULL OR (
        end_date >= start_date AND (end_date - start_date) <= 4
    )
),
CONSTRAINT ck_trip_status CHECK (
    status IN ('draft', 'planned', 'in_progress', 'completed', 'cancelled')
),
CONSTRAINT ck_trip_destination_by_status CHECK (
    (status IN ('draft', 'cancelled')) OR
    (status IN ('planned', 'in_progress', 'completed') AND destination_id IS NOT NULL)
),
CONSTRAINT ck_trip_version_positive CHECK (version >= 1);

CREATE INDEX idx_trip_states_user_active
    ON trip_states (user_id, updated_at DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_trip_states_user_dest
    ON trip_states (user_id, destination_id)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_trip_states_expiry
    ON trip_states (expires_at, deleted_at);
```

---

### 3.2. Bảng `memory_items`
Quản lý bộ nhớ dài hạn về sở thích và lưu ý của du khách qua nhiều chuyến đi (UC-07). Đồng bộ hoàn toàn với DTO `MemoryItem` trong `docs/design/contracts.md`.

| Tên cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `memory_id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Khóa chính của từng mục bộ nhớ (cho phép xem/sửa/xóa độc lập từng mục). |
| `user_id` | `VARCHAR(128)` | `NOT NULL` | Định danh người dùng sở hữu mục bộ nhớ (từ JWT `sub`). |
| `scope` | `VARCHAR(32)` | `NOT NULL` | Phạm vi áp dụng: `'global'` (mọi điểm đến) hoặc `'destination'` (chỉ áp dụng cho một điểm đến cụ thể). |
| `destination_id` | `VARCHAR(64)` | `NULL` | Bắt buộc `NULL` nếu `scope = 'global'`; bắt buộc `NOT NULL` nếu `scope = 'destination'`. |
| `kind` | `VARCHAR(64)` | `NOT NULL` | Nhóm/loại sở thích: `'dietary_allergy'`, `'food_preference'`, `'pace'`, `'mobility'`, `'visited_poi'`, `'general_note'`. |
| `sensitivity` | `VARCHAR(32)` | `NOT NULL DEFAULT 'normal'` | Mức độ nhạy cảm: `'normal'` hoặc `'sensitive'` (dị ứng thực phẩm, tình trạng sức khỏe). |
| `value` | `JSONB` | `NOT NULL` | Nội dung sở thích có cấu trúc (không được chứa tọa độ GPS chính xác). |
| `source` | `TEXT` | `NOT NULL` | Căn cứ trích xuất (câu nói nguyên văn hoặc hành động xác nhận của người dùng; không lưu suy đoán của model). |
| `consent_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm người dùng đồng ý cho lưu dữ liệu nhạy cảm (bắt buộc `NOT NULL` khi `sensitivity = 'sensitive'`). |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo mục bộ nhớ. |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm cập nhật mục bộ nhớ gần nhất. |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Hạn lưu trữ: `NOW() + INTERVAL '90 days'` cho `normal`; `consent_at + INTERVAL '30 days'` cho `sensitive`. |

*Ràng buộc & Chỉ mục:*
```sql
CONSTRAINT ck_memory_scope CHECK (
    (scope = 'global' AND destination_id IS NULL) OR
    (scope = 'destination' AND destination_id IS NOT NULL)
),
CONSTRAINT ck_memory_sensitivity CHECK (
    (sensitivity = 'normal') OR
    (sensitivity = 'sensitive' AND consent_at IS NOT NULL)
),
CONSTRAINT ck_memory_kind CHECK (
    kind IN ('dietary_allergy', 'food_preference', 'pace', 'mobility', 'visited_poi', 'general_note')
);

-- Phục vụ truy vấn nạp memory còn hạn cho chuyến đi mới (global + đúng destination_id)
CREATE INDEX idx_memory_items_active_lookup
    ON memory_items (user_id, scope, destination_id, expires_at);

CREATE INDEX idx_memory_items_user_kind
    ON memory_items (user_id, kind);

CREATE INDEX idx_memory_items_expiry
    ON memory_items (expires_at);
```

*Cơ chế Quản lý Đa mục & Chống trùng lặp ở tầng Service:*
- Không áp đặt Unique Index cứng trên `(user_id, kind)` để một người dùng có thể lưu nhiều mục độc lập cùng loại (ví dụ: nhiều dị ứng thực phẩm, nhiều món yêu thích, nhiều điểm đã ghé thăm) và dễ dàng sửa/xóa từng mục qua `memory_id` trên màn hình **Sở thích và riêng tư** (UC-07).
- Trước khi thêm mục mới, tầng `MemoryService` kiểm tra các bản ghi còn hạn của cùng `(user_id, scope, destination_id, kind)`: nếu trùng toàn bộ nội dung chuẩn hóa thì dùng lại mục hiện có và có thể làm mới `expires_at` cho một hành động lưu mới; nếu request chỉ lặp một tập con các fact đã biết thì trả nguyên mục cũ, giữ source/expiry và những chi tiết không được gửi lại. Thiếu trường tùy chọn không phải mâu thuẫn. Nếu khác fact đã biết (ví dụ `pace = relaxed` so với `packed`) hoặc vừa thêm vừa bỏ chi tiết thì hỏi lại/cập nhật sau khi người dùng xác nhận, không tự ghi đè.

---

### 3.3. Bảng `approval_records`
Quản lý cổng phê duyệt đặt chỗ/hủy chỗ giả lập (Human Approval Gate cho Mock Booking). Đảm bảo agent không bao giờ tự ý xác nhận chi tiền hoặc hủy đặt chỗ khi chưa có quyết định của người dùng.

| Tên cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `approval_id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Token phê duyệt ngắn hạn dùng một lần (`single-use`). |
| `user_id` | `VARCHAR(128)` | `NOT NULL` | Chủ sở hữu phê duyệt (kiểm tra chéo với JWT `sub`). |
| `trip_id` | `UUID` | `NOT NULL REFERENCES trip_states(trip_id) ON DELETE CASCADE` | Chuyến đi gắn liền với giao dịch đặt chỗ giả lập. |
| `destination_id` | `VARCHAR(64)` | `NOT NULL` | Điểm đến của dịch vụ đặt chỗ (bắt buộc khớp `trip_states.destination_id`). |
| `action` | `VARCHAR(32)` | `NOT NULL` | Hành động được phê duyệt: `'confirm'` hoặc `'cancel'`. |
| `hold_id` | `VARCHAR(128)` | `NULL` | Mã giữ chỗ (`hold:<option_id>`) từ dịch vụ mock booking (bắt buộc khi `action = 'confirm'`). |
| `booking_id` | `VARCHAR(128)` | `NULL` | Mã đặt chỗ đã xác nhận (`booking:<option_id>`) cần hủy (dùng khi `action = 'cancel'`). |
| `displayed_price_vnd` | `BIGINT` | `NOT NULL` | Mức giá VND hiển thị trên UI mà người dùng đã xem và bấm xác nhận (`>= 0`). |
| `idempotency_key` | `VARCHAR(128)` | `NOT NULL` | Khóa chống lặp giao dịch gắn với yêu cầu của người dùng. |
| `status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'pending'` | Trạng thái: `'pending'`, `'consumed'`, `'expired'`, `'revoked'`. |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm phát hành phê duyệt. |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Hạn hiệu lực của phê duyệt (mặc định `NOW() + INTERVAL '10 minutes'`). |
| `used_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm phê duyệt được tiêu thụ thành công để gọi mock `confirm`/`cancel`. |

*Ràng buộc & Chỉ mục:*
```sql
CONSTRAINT fk_approval_trip
    FOREIGN KEY (trip_id) REFERENCES trip_states(trip_id) ON DELETE CASCADE,
CONSTRAINT uq_approval_idempotency
    UNIQUE (user_id, idempotency_key),
CONSTRAINT ck_approval_action
    CHECK (action IN ('confirm', 'cancel')),
CONSTRAINT ck_approval_target
    CHECK (
        (action = 'confirm' AND hold_id IS NOT NULL) OR
        (action = 'cancel' AND (booking_id IS NOT NULL OR hold_id IS NOT NULL))
    ),
CONSTRAINT ck_approval_price_non_negative
    CHECK (displayed_price_vnd >= 0),
CONSTRAINT ck_approval_status
    CHECK (status IN ('pending', 'consumed', 'expired', 'revoked'));

CREATE INDEX idx_approval_records_verify
    ON approval_records (approval_id, user_id, destination_id, status);

CREATE INDEX idx_approval_records_trip
    ON approval_records (trip_id, created_at DESC);

CREATE INDEX idx_approval_records_expiry
    ON approval_records (expires_at, status);
```

---

### 3.4. Bảng `trace_events`
Bảng append-only JSONB tối giản cho MVP, dùng để lưu nhật ký thực thi của agent (lượt gọi model, thực thi tool, gọi skill, kết quả validator, coordination trace của 3 reviewer trong UC-06, checkpoint/compaction trong UC-04). Phục vụ API Trace Viewer trên Mobile và trình chấm tự động (`evals`).

| Tên cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `event_id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Khóa chính của sự kiện trace. |
| `run_id` | `VARCHAR(128)` | `NOT NULL` | Định danh phiên thực thi (execution run ID) để nhóm chuỗi bước trong 1 lượt gọi. |
| `feature` | `VARCHAR(32)` | `NOT NULL DEFAULT 'unknown'` | Feature chính của run, do backend gắn; trace cũ không suy ra được giữ `unknown`. |
| `trip_id` | `UUID` | `NULL` | Định danh chuyến đi liên quan (nếu có). Khi chuyến đi bị xóa, các trace gắn với `trip_id` này cũng được xóa. |
| `user_id` | `VARCHAR(128)` | `NULL` | Chủ sở hữu phiên chạy (lọc quyền xem trace; được băm/ẩn khi xuất file báo cáo chung). |
| `destination_id` | `VARCHAR(64)` | `NULL` | Điểm đến đang xử lý (`da-lat`, `nha-trang`, hoặc `NULL` ở bước `intake` khi chưa xác định được điểm đến). |
| `node` | `VARCHAR(64)` | `NOT NULL` | Bước workflow thực thi: `'intake'`, `'route'`, `'planner'`, `'validator'`, `'local_expert'`, `'budget_checker'`, `'safety_reviewer'`, `'narrate'`, `'incident'`, `'approval'`, `'compaction'`. |
| `event_type` | `VARCHAR(64)` | `NOT NULL` | Phân loại sự kiện: `'workflow_step'`, `'model_call'`, `'tool_call'`, `'skill_call'`, `'validator_run'`, `'review_finding'`, `'approval_decision'`, `'checkpoint'`, `'compaction'`, `'guardrail'`, `'error'`. |
| `payload` | `JSONB` | `NOT NULL DEFAULT '{}'::jsonb` | Nội dung chi tiết sự kiện đã che mờ PII, tọa độ chính xác, dữ liệu sức khỏe, approval token thô và secret (xem schema mục 4.3). |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm ghi nhận sự kiện. |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Hạn lưu trữ vết (mặc định `NOW() + INTERVAL '14 days'` theo D-08). |

*Ràng buộc & Chỉ mục:*
```sql
CONSTRAINT ck_trace_event_type CHECK (
    event_type IN (
        'workflow_step', 'model_call', 'tool_call', 'skill_call',
        'validator_run', 'review_finding', 'approval_decision',
        'checkpoint', 'compaction', 'guardrail', 'error'
    )
);

CREATE INDEX idx_trace_events_run
    ON trace_events (run_id, created_at ASC);

CREATE INDEX idx_trace_events_trip
    ON trace_events (trip_id, created_at ASC)
    WHERE trip_id IS NOT NULL;

CREATE INDEX idx_trace_events_user_dest
    ON trace_events (user_id, destination_id, created_at DESC);

CREATE INDEX idx_trace_events_expiry
    ON trace_events (expires_at);

CREATE INDEX idx_trace_events_owner_feature_created
    ON trace_events (user_id, feature, created_at DESC, event_id DESC);
```

Migration `0014_trace_feature` thêm cột/index; file `apps/backend/scripts/backfill_trace_feature.sql` được chạy thủ công sau migration để phân loại các run cũ theo node. Backfill không gán nhãn cho run thiếu bằng chứng và không sửa payload/retention.

---

### 3.5. Nhóm 14 Bảng Ứng dụng Mở rộng (Migrations `0005`, `0006`, `0007` & `docs/DATABASE.txt`)

Bên cạnh 4 bảng cốt lõi cho workflow tác tử (`trip_states`, `memory_items`, `approval_records`, `trace_events`), hệ thống triển khai đầy đủ 14 bảng ứng dụng (tổng cộng **18 bảng** theo `docs/DATABASE.txt`) phục vụ xác thực tự quản (D-18), hội thoại, cảnh báo/tóm tắt chuyến đi, đánh giá cộng đồng, kiểm duyệt và vận hành/audit (D-19):

| Nhóm | Tên bảng | Khóa chính (PK) | Khóa ngoại (FK) & Ràng buộc chính | Chỉ mục (Indexes) & Mục đích |
| :--- | :--- | :--- | :--- | :--- |
| **1. Xác thực & Hồ sơ** | `users` | `user_id VARCHAR(128)` | `uq_users_email UNIQUE (email)`, `ck_users_email_normalized` (chữ thường, đã trim), `ck_users_password_hash_length` (`>= 32`), `role IN ('user','operator','admin')`, `status IN ('active','disabled','banned')` | `idx_users_email` — Tài khoản người dùng do FastAPI tự quản lý (không dùng Supabase Auth). |
| | `user_sessions` | `session_id UUID` | `user_id -> users(user_id) ON DELETE CASCADE`, `uq_user_sessions_refresh_token_hash`, `ck_user_sessions_refresh_token_hash_length` (`>= 32`), `expires_at > created_at` | `idx_user_sessions_user_expiry`, `idx_user_sessions_expiry` — Quản lý phiên đăng nhập, xoay vòng refresh token và thu hồi phiên; tự động xóa khi `expires_at < NOW()` qua `purge_expired_records()`. |
| | `user_profiles` | `user_id VARCHAR(128)` | `user_id -> users(user_id) ON DELETE CASCADE`, `default_budget_vnd IS NULL OR default_budget_vnd >= 0` | PK index — Hồ sơ hiển thị (`display_name`, `preferences_json`, `default_budget_vnd`, `locale`). |
| **2. Hội thoại & Tệp** | `agent_sessions` | `agent_session_id UUID` | `user_id -> users(user_id) ON DELETE CASCADE`, nullable `trip_id -> trip_states(trip_id)` only when the owner and destination also match, `uq_agent_sessions_id_owner UNIQUE (agent_session_id, user_id)`, `ck_agent_sessions_archived` (`(status = 'archived') = (archived_at IS NOT NULL)`) | `idx_agent_sessions_user_updated`, `idx_agent_sessions_user_destination_updated`, `idx_agent_sessions_user_trip_updated`, `uq_agent_sessions_trip_companion_active UNIQUE (user_id, trip_id) WHERE kind = 'trip_companion' AND status = 'active'` (0010). Cột `kind` mặc định `'place_qa'`, `ck_agent_sessions_kind` chấp nhận `'place_qa'`, `'trip_companion'`, `'assistant_chat'`. `ck_agent_sessions_companion_trip` yêu cầu `trip_id` cho `trip_companion`; `ck_agent_sessions_assistant_no_trip` yêu cầu `trip_id` và `destination_id` rỗng cho `assistant_chat` (0013). Với `trip_companion`, `summary` lưu bản nén JSON `{version, through_message_id, text, created_at}` và không trả ra API. |
| | `messages` | `message_id UUID` | `fk_messages_agent_session_owner (agent_session_id, user_id) -> agent_sessions(agent_session_id, user_id) ON DELETE CASCADE` (0006), `user_id -> users(user_id)`, `role IN ('user','assistant','system','tool')` | `idx_messages_session_order (agent_session_id, created_at, message_id)` — Lưu tin nhắn, trích dẫn (`citations_json`), `metadata_json` và `run_id` theo thứ tự ổn định. |
| | `media_files` | `media_file_id UUID` | `user_id -> users(user_id) ON DELETE CASCADE`, `message_id -> messages(message_id) ON DELETE SET NULL`, `uq_media_files_object_key`, `byte_size >= 0`, `ck_media_files_deleted` | `idx_media_files_user_created` — Lưu metadata tệp đính kèm (`object_key`, `mime_type`, `byte_size`, `purpose`). |
| **3. Mở rộng Chuyến đi** | `trip_alerts` | `trip_alert_id UUID` | `fk_trip_alerts_trip_owner (trip_id, user_id, destination_id) -> trip_states(trip_id, user_id, destination_id) ON DELETE CASCADE` (0007), `severity IN ('info','warning','critical')`, `ck_trip_alerts_resolved` | `idx_trip_alerts_trip_created`, `idx_trip_alerts_owner_status` — Cảnh báo thời tiết/vùng hạn chế/lịch trình gắn chặt cùng chủ sở hữu và điểm đến của chuyến đi. |
| | `trip_summaries` | `trip_id UUID` | `fk_trip_summaries_trip_owner (trip_id, user_id, destination_id) -> trip_states(trip_id, user_id, destination_id) ON DELETE CASCADE` (0007), trigger `trg_trip_summaries_version` kiểm tra `generated_from_version = trip_states.version` | `idx_trip_summaries_owner_created` — Bản chụp tóm tắt chuyến đi dẫn xuất từ `state_json` tại phiên bản xác định. |
| **4. Cộng đồng & Kiểm duyệt** | `place_reviews` | `place_review_id UUID` | `user_id -> users(user_id) ON DELETE CASCADE`, `rating IS NULL OR rating BETWEEN 1 AND 5`, `status IN ('private','pending','public','rejected','hidden')` | `idx_place_reviews_public_lookup (destination_id, poi_id, status, created_at DESC)`, `idx_place_reviews_user_created` — Đánh giá địa điểm của du khách (luôn coi là dữ liệu không đáng tin cậy). |
| | `review_reports` | `review_report_id UUID` | `place_review_id -> place_reviews(place_review_id) ON DELETE CASCADE`, `reporter_user_id -> users(user_id) ON DELETE CASCADE`, `uq_review_reports_review_reporter`, `reason IN ('spam','abuse','irrelevant','false_information','other')` | `idx_review_reports_status_created` — Báo cáo vi phạm trên bài đánh giá địa điểm. |
| | `review_moderation_logs` | `review_moderation_log_id UUID` | `place_review_id -> place_reviews(place_review_id) ON DELETE CASCADE`, `moderator_user_id -> users(user_id)`, `action IN ('approve','reject','hide','restore')` | `idx_review_moderation_logs_review_created`, `idx_review_moderation_logs_moderator_created` — Nhật ký kiểm duyệt đánh giá của `operator`/`admin`. |
| **5. Vận hành & Audit** | `operator_proposals` | `operator_proposal_id UUID` | `submitted_by_user_id -> users(user_id)`, `reviewed_by_user_id -> users(user_id)`, `status IN ('pending','approved','rejected','withdrawn')` | `idx_operator_proposals_status_created`, `idx_operator_proposals_destination_created` — Đề xuất cập nhật dữ liệu vận hành theo `destination_id`. |
| | `audit_access_logs` | `audit_access_log_id UUID` | `outcome IN ('allowed','denied','error')`, lưu `actor_user_id`, `subject_user_id`, `action`, `resource_type`, `resource_id`, `metadata` | `idx_audit_access_logs_actor_created`, `idx_audit_access_logs_subject_created`, `idx_audit_access_logs_resource_created` — Nhật ký kiểm toán truy cập và thao tác nhạy cảm. |
| | `system_configs` | `config_key VARCHAR(128)` | `updated_by_user_id -> users(user_id)` | PK index — Lưu cấu hình hệ thống không nhạy cảm (`value_json`, `description`); cấm lưu secret/token. |

### 3.6. Bảng `poi_images` (Migration `0008_poi_images`)

> Nguồn ảnh POI duy nhất là `images[]` (ảnh `is_primary: true`) trong `data/destinations/<id>/pois.yaml`, có nguồn/giấy phép đối chiếu với `data/sources/inventory.yaml`. `GET /api/destinations/{id}/pois` và cẩm nang không truy vấn bảng này; bảng được giữ nguyên schema cho nhu cầu quản trị ảnh sau này.

Lưu trữ siêu dữ liệu ảnh địa điểm đã xác minh nguồn và giấy phép theo từng `destination_id` và `poi_id`, phục vụ catalog `GET /api/destinations/{destination_id}/pois` và tuân thủ quy tắc trung thực dữ liệu (`AGENTS.md` §5, D-14, D-18).

| Tên cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `poi_image_id` | `UUID` | `PRIMARY KEY DEFAULT gen_random_uuid()` | Khóa chính bản ghi ảnh POI. |
| `destination_id` | `VARCHAR(64)` | `NOT NULL` | Mã điểm đến (ví dụ `da-lat`, `nha-trang`), dùng cô lập truy vấn theo D-14. |
| `poi_id` | `VARCHAR(128)` | `NOT NULL` | Mã POI gắn namespace (`<destination_id>:poi:...`). |
| `image_url` | `TEXT` | `NULL` | URL ảnh công khai đã kiểm tra nguồn (không tự bịa). |
| `object_key` | `VARCHAR(500)` | `NULL` | Khóa đối tượng lưu trữ nội bộ nếu phục vụ từ object storage. |
| `caption_vi` | `TEXT` | `NULL` | Chú thích tiếng Việt. |
| `caption_en` | `TEXT` | `NULL` | Chú thích tiếng Anh. |
| `source_url` | `TEXT` | `NULL` | URL nguồn gốc nơi lấy ảnh. |
| `license` | `VARCHAR(128)` | `NULL` | Giấy phép sử dụng ảnh (ví dụ `CC BY-SA 4.0`). |
| `attribution` | `VARCHAR(255)` | `NULL` | Ghi công tác giả/nguồn theo yêu cầu giấy phép. |
| `image_status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'unverified'`, `ck_poi_images_status` (`verified` \| `unverified` \| `unavailable`) | Trạng thái xác minh ảnh. |
| `verified_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm xác minh nguồn và giấy phép. |
| `is_primary` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Đánh dấu ảnh đại diện chính của POI. |
| `display_order` | `INTEGER` | `NOT NULL DEFAULT 0`, `ck_poi_images_display_order` (`display_order >= 0`) | Thứ tự hiển thị khi có nhiều ảnh. |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo bản ghi. |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm cập nhật bản ghi gần nhất. |

- **Ràng buộc & Chỉ mục:**
  - `ck_poi_images_status`: `image_status IN ('verified', 'unverified', 'unavailable')`.
  - `ck_poi_images_verified_requires_source`: Khi `image_status = 'verified'`, bắt buộc có `(image_url IS NOT NULL OR object_key IS NOT NULL)`, `source_url IS NOT NULL`, `license IS NOT NULL`, và `verified_at IS NOT NULL`.
  - `ck_poi_images_display_order`: `display_order >= 0`.
  - `idx_poi_images_dest_poi`: `(destination_id, poi_id, is_primary DESC, display_order ASC)` phục vụ truy vấn ảnh theo điểm đến và POI.
  - `uq_poi_images_primary_per_poi`: `UNIQUE (destination_id, poi_id) WHERE is_primary = TRUE` bảo đảm mỗi POI chỉ có tối đa một ảnh chính.
  - Quyền Data API (`anon`, `authenticated`, `service_role`) bị thu hồi (`REVOKE ALL PRIVILEGES ON TABLE poi_images`) theo D-18; migration `0008` chỉ tạo schema và không chèn URL ảnh giả lập.

---

## 4. Đặc tả Cấu trúc JSONB (JSONB Payload Contracts)

Nhằm đảm bảo các thành viên phát triển UC-01, UC-02, UC-03, UC-04, UC-06 và UC-07 đọc/ghi thống nhất mà không phát sinh bảng phụ trái với quyết định **D-15**, cấu trúc của các cột `JSONB` được chuẩn hóa như sau:

### 4.1. Cấu trúc `trip_states.state_json`

Cột `state_json` phản ánh đầy đủ đối tượng `TripState` và lịch sử điều phối của chuyến đi:

```json
{
  "schema_version": "1.0",
  "profile": {
    "destination_id": "da-lat",
    "requested_destination": "Đà Lạt",
    "start_date": "2026-11-20",
    "end_date": "2026-11-22",
    "travelers": {
      "adults": 2,
      "children": [6],
      "mobility_notes": "Không leo dốc nhiều"
    },
    "budget_vnd": {
      "total": 8000000,
      "includes": ["stay", "food", "tickets", "transport"]
    },
    "interests": ["food", "nature", "photography"],
    "pace": "relaxed",
    "language": "vi",
    "hard_constraints": ["không đi bộ quá 3 km/ngày"],
    "missing_info": [],
    "route": "plan"
  },
  "clarification_questions": [],
  "itinerary": {
    "trip_id": "550e8400-e29b-41d4-a716-446655440000",
    "destination_id": "da-lat",
    "validation_round": 2,
    "validation_status": "valid",
    "violations": [],
    "days": [
      {
        "day_index": 1,
        "date": "2026-11-20",
        "activity_hours": 4.5,
        "walking_km": 2.1,
        "slots": [
          {
            "slot_id": "day1-slot1",
            "poi_id": "da-lat:poi:001",
            "start": "2026-11-20T08:30:00+07:00",
            "end": "2026-11-20T10:30:00+07:00",
            "travel_minutes_from_prev": 0,
            "cost_vnd": 50000,
            "cost_source": "verified",
            "opening_hours_status": "verified",
            "note": "Phù hợp gia đình có bé 6 tuổi, ít bậc thang"
          }
        ]
      }
    ]
  },
  "review_round": 1,
  "review_reports": [
    {
      "reviewer": "local_expert",
      "verdict": "approve",
      "findings": []
    },
    {
      "reviewer": "budget_checker",
      "verdict": "approve",
      "findings": []
    },
    {
      "reviewer": "safety_reviewer",
      "verdict": "approve",
      "findings": []
    }
  ],
  "completed_slot_ids": ["day1-slot1"],
  "active_slot_id": "day1-slot2",
  "bookings": [
    {
      "hold_id": "hold:da-lat:stay:synthetic-001",
      "booking_id": "booking:da-lat:stay:synthetic-001",
      "option_id": "da-lat:stay:synthetic-001",
      "service_type": "stay",
      "status": "confirmed",
      "price_vnd": 900000,
      "cancellation_policy": "Miễn phí hủy trước 24h",
      "approval_ref": "a1b2c3d4"
    }
  ],
  "actual_spend_vnd": 950000,
  "pending_decision": {
    "decision_id": "dec-20261120-01",
    "incident_type": "heavy_rain",
    "scope": "afternoon",
    "affected_slot_ids": ["day1-slot3"],
    "options": [
      {
        "option_id": "opt-1",
        "summary": "Đổi sang tham quan bảo tàng trong nhà",
        "replacement_slots": [],
        "validation_status": "valid",
        "violations": [],
        "cost_delta_vnd": -20000,
        "requires_booking_change": false
      }
    ],
    "created_at": "2026-11-20T13:00:00+07:00"
  },
  "checkpoint_at": "2026-11-20T13:00:05+07:00",
  "last_checkpoint": {
    "checkpoint_id": "chk-004",
    "node": "incident",
    "state_version": 3,
    "saved_at": "2026-11-20T13:00:05+07:00"
  },
  "compaction_summary": {
    "trip_id": "550e8400-e29b-41d4-a716-446655440000",
    "destination_id": "da-lat",
    "state_version": 3,
    "goal": "Trip to da-lat; 2026-11-20 to 2026-11-22; 2 adults, 1 children",
    "constraints": ["Ngân sách 8.000.000 VND", "Nhịp độ relaxed", "Không đi bộ quá 3 km/ngày"],
    "completed_slots": ["day1-slot1"],
    "current_status": "Đang chờ người dùng chọn phương án thay thế cho buổi chiều ngày 1 do mưa lớn",
    "open_issues_next_steps": ["Chờ xác nhận decision_id dec-20261120-01"],
    "preserved_references": ["da-lat:poi:001", "doc:da-lat:012"]
  }
}
```

Booking mock bổ sung ba trường tùy chọn trong `trip_states.state_json` (mặc định rỗng để đọc state cũ): `booking_holds[]` lưu `hold_id`, `option_id`, giá, hạn và idempotency key; `booking_operations[]` lưu action, key, target và response confirm/cancel để trả lại đúng kết quả sau retry; `booking_approvals` ánh xạ approval ID nội bộ sang tổng chi đã hiển thị. Chỉ đọc/ghi chúng qua trip của đúng owner và destination trong một transaction có khóa hàng. Booking confirm/cancel không sửa `actual_spend_vnd`. Những trường này được xóa cùng trip theo retention D-08; không ghi approval ID hay dữ liệu riêng vào trace.

### 4.2. Cấu trúc `memory_items.value` (UC-07)

Mỗi bản ghi `memory_items` lưu cấu trúc JSONB tương ứng với `kind`, tuyệt đối **không chứa tọa độ `lat`/`lon` chính xác**:

- `kind = 'dietary_allergy'` (`sensitivity = 'sensitive'`):
  ```json
  { "item": "peanuts", "label_vi": "Đậu phộng", "severity": "high", "note": "Không dùng món có dầu phộng" }
  ```
- `kind = 'food_preference'` (`sensitivity = 'normal'`):
  ```json
  { "preference": "like", "cuisine_or_dish": "bánh căn", "note": "Thích ăn sáng món nóng địa phương" }
  ```
- `kind = 'pace'` (`sensitivity = 'normal'`):
  ```json
  { "preferred_pace": "relaxed", "max_walking_km_per_day": 4 }
  ```
- `kind = 'visited_poi'` (`sensitivity = 'normal'`, `scope = 'destination'`):
  ```json
  { "poi_id": "da-lat:poi:001", "visited_date": "2026-11-20", "city_name": "Đà Lạt" }
  ```

### 4.3. Cấu trúc `trace_events.payload` (Observability & Eval)

Để giữ bảng `trace_events` gọn nhẹ cho MVP nhưng vẫn đáp ứng toàn bộ yêu cầu trong `docs/quality/observability.md` và `D-03/D-05`, cột `payload` tuân thủ cấu trúc chuẩn:

```json
{
  "schema_version": "1.0",
  "parent_event_id": null,
  "status": "ok",
  "duration_ms": 420,
  "state_version": 3,
  "checkpoint_ref": "chk-004",
  "tool_name": "get_weather_forecast",
  "arguments_redacted": {
    "destination_id": "da-lat",
    "date": "2026-11-20"
  },
  "result_summary": {
    "source": "open-meteo",
    "data_status": "verified",
    "fallback_used": false,
    "cache_at": null
  },
  "skill_name": "itinerary-planning",
  "skill_version": "1.0.0",
  "usage": {
    "provider": "openrouter",
    "model": "openrouter/free",
    "model_config_version": "v1",
    "operation": "generate",
    "prompt_tokens": 1240,
    "cached_prompt_tokens": 0,
    "output_tokens": 380,
    "token_source": "provider",
    "api_cost_usd": 0.0,
    "billing_tier": "free",
    "price_card_version": "2026-10-15"
  },
  "decision": {
    "route": "plan",
    "verdict": "approve",
    "round": 1,
    "rule": null,
    "violation_refs": []
  },
  "compaction": {
    "tokens_before": null,
    "tokens_after": null,
    "summary_ref": null
  },
  "approval_ref": null,
  "action": null
}
```
> **Quy tắc an toàn bắt buộc cho `trace_events.payload`:** Trước khi ghi vào database, tầng `TraceService` phải lọc bỏ toàn bộ API key/secret, JWT, `approval_id` nguyên bản (chỉ ghi `approval_ref` đã cắt ngắn/băm 8 ký tự), dữ liệu sức khỏe/dị ứng thô và tọa độ vị trí người dùng chính xác (chỉ giữ tên thành phố hoặc `destination_id`).

---

## 5. Quản lý Đồng thời, Kiểm tra Quyền và Chống Lặp (OCC & Atomic Gate)

### 5.1. Cập nhật Trạng thái Chuyến đi với Optimistic Concurrency Control (UC-01, UC-02, UC-04)

Để ngăn chặn hai tiến trình resume hoặc hai request đồng thời ghi đè trạng thái của nhau:

1. **Đọc trạng thái chuyến đi (luôn lọc theo owner và chưa bị xóa):**
   ```sql
   SELECT trip_id, user_id, destination_id, status, version, state_json, updated_at, expires_at
   FROM trip_states
   WHERE trip_id = :trip_id
     AND user_id = :user_id
     AND deleted_at IS NULL;
   ```
2. **Cập nhật nguyên tử theo phiên bản (Atomic Compare-And-Swap):**
   ```sql
   UPDATE trip_states
   SET destination_id = :destination_id,
       status = :status,
       state_json = :new_state_json,
       version = version + 1,
       updated_at = NOW(),
       expires_at = NOW() + INTERVAL '30 days'
   WHERE trip_id = :trip_id
     AND user_id = :user_id
     AND version = :expected_version
     AND deleted_at IS NULL
   RETURNING version, updated_at, expires_at;
   ```
   - Nếu câu lệnh không trả về dòng nào (`ROW_COUNT = 0`), service lập tức rollback và trả mã lỗi HTTP `409 Conflict` (kèm error envelope chuẩn `{path, timestamp, detail}`) để ứng dụng di động tải lại trạng thái mới nhất.

### 5.2. Xóa Chuyến đi (Soft-Delete & Làm sạch Trace Cá nhân)

Khi người dùng yêu cầu xóa dữ liệu chuyến đi trên màn hình **Sở thích và riêng tư**:
```sql
BEGIN;

UPDATE trip_states
SET deleted_at = NOW(),
    updated_at = NOW()
WHERE trip_id = :trip_id
  AND user_id = :user_id
  AND deleted_at IS NULL;

-- Thu hồi mọi approval đang pending của chuyến đi
UPDATE approval_records
SET status = 'revoked'
WHERE trip_id = :trip_id
  AND user_id = :user_id
  AND status = 'pending';

-- Xóa ngay các trace_events của chuyến đi để không còn lưu payload cá nhân
DELETE FROM trace_events
WHERE trip_id = :trip_id
  AND user_id = :user_id;

COMMIT;
```

### 5.3. Tiêu thụ Phê duyệt Đặt chỗ Giả lập (Single-Use Approval Gate)

Khi thực thi `confirm_booking` hoặc `cancel_booking`, server kiểm tra và tiêu thụ `approval_id` trong một câu lệnh `UPDATE ... RETURNING` nguyên tử duy nhất:

```sql
UPDATE approval_records
SET status = 'consumed',
    used_at = NOW()
WHERE approval_id = :approval_id
  AND user_id = :user_id
  AND trip_id = :trip_id
  AND destination_id = :destination_id
  AND action = :expected_action
  AND displayed_price_vnd = :current_price_vnd
  AND (
      (:expected_action = 'confirm' AND hold_id = :hold_id) OR
      (:expected_action = 'cancel' AND (booking_id = :booking_id OR hold_id = :hold_id))
  )
  AND status = 'pending'
  AND expires_at > NOW()
RETURNING approval_id, idempotency_key, used_at;
```
- Nếu giá dịch vụ đã thay đổi so với `displayed_price_vnd`, hoặc token đã dùng/hết hạn/sai chủ sở hữu/sai `destination_id`, câu lệnh trả về 0 dòng và hệ thống từ chối gọi mock booking ngay lập tức.

---

## 6. Kịch bản SQL baseline cho bốn bảng UC

Kịch bản SQL dưới đây mô tả baseline `0001_init` cho bốn bảng UC trên Supabase Postgres; DDL của 14 bảng application còn lại nằm trong `0005_application_schema`, hardening trong `0006`/`0007`. Khi áp dụng, dùng migration versioned trong `apps/backend/migrations/`, không chạy thủ công đoạn minh họa này như toàn bộ schema 18 bảng:

```sql
-- Kích hoạt extension sinh UUID chuẩn trên PostgreSQL 15+
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- 1. BẢNG TRIP_STATES (UC-01, UC-02, UC-04, UC-06)
-- ============================================================================
CREATE TABLE IF NOT EXISTS trip_states (
    trip_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(128) NOT NULL,
    destination_id VARCHAR(64) NULL,
    requested_destination VARCHAR(255) NULL,
    title VARCHAR(255) NULL,
    start_date DATE NULL,
    end_date DATE NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'draft',
    version INTEGER NOT NULL DEFAULT 1,
    state_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ NULL,
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '30 days'),

    CONSTRAINT ck_trip_dates CHECK (
        end_date IS NULL OR start_date IS NULL OR (
            end_date >= start_date AND (end_date - start_date) <= 4
        )
    ),
    CONSTRAINT ck_trip_status CHECK (
        status IN ('draft', 'planned', 'in_progress', 'completed', 'cancelled')
    ),
    CONSTRAINT ck_trip_destination_by_status CHECK (
        (status IN ('draft', 'cancelled')) OR
        (status IN ('planned', 'in_progress', 'completed') AND destination_id IS NOT NULL)
    ),
    CONSTRAINT ck_trip_version_positive CHECK (version >= 1)
);

CREATE INDEX IF NOT EXISTS idx_trip_states_user_active
    ON trip_states (user_id, updated_at DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_trip_states_user_dest
    ON trip_states (user_id, destination_id)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_trip_states_expiry
    ON trip_states (expires_at, deleted_at);

-- ============================================================================
-- 2. BẢNG MEMORY_ITEMS (UC-07)
-- ============================================================================
CREATE TABLE IF NOT EXISTS memory_items (
    memory_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(128) NOT NULL,
    scope VARCHAR(32) NOT NULL,
    destination_id VARCHAR(64) NULL,
    kind VARCHAR(64) NOT NULL,
    sensitivity VARCHAR(32) NOT NULL DEFAULT 'normal',
    value JSONB NOT NULL,
    source TEXT NOT NULL,
    consent_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,

    CONSTRAINT ck_memory_scope CHECK (
        (scope = 'global' AND destination_id IS NULL) OR
        (scope = 'destination' AND destination_id IS NOT NULL)
    ),
    CONSTRAINT ck_memory_sensitivity CHECK (
        (sensitivity = 'normal') OR
        (sensitivity = 'sensitive' AND consent_at IS NOT NULL)
    ),
    CONSTRAINT ck_memory_kind CHECK (
        kind IN ('dietary_allergy', 'food_preference', 'pace', 'mobility', 'visited_poi', 'general_note')
    )
);

CREATE INDEX IF NOT EXISTS idx_memory_items_active_lookup
    ON memory_items (user_id, scope, destination_id, expires_at);

CREATE INDEX IF NOT EXISTS idx_memory_items_user_kind
    ON memory_items (user_id, kind);

CREATE INDEX IF NOT EXISTS idx_memory_items_expiry
    ON memory_items (expires_at);

-- ============================================================================
-- 3. BẢNG APPROVAL_RECORDS (Mock Booking Human Approval Gate)
-- ============================================================================
CREATE TABLE IF NOT EXISTS approval_records (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(128) NOT NULL,
    trip_id UUID NOT NULL,
    destination_id VARCHAR(64) NOT NULL,
    action VARCHAR(32) NOT NULL,
    hold_id VARCHAR(128) NULL,
    booking_id VARCHAR(128) NULL,
    displayed_price_vnd BIGINT NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '10 minutes'),
    used_at TIMESTAMPTZ NULL,

    CONSTRAINT fk_approval_trip
        FOREIGN KEY (trip_id) REFERENCES trip_states(trip_id) ON DELETE CASCADE,
    CONSTRAINT uq_approval_idempotency
        UNIQUE (user_id, idempotency_key),
    CONSTRAINT ck_approval_action
        CHECK (action IN ('confirm', 'cancel')),
    CONSTRAINT ck_approval_target
        CHECK (
            (action = 'confirm' AND hold_id IS NOT NULL) OR
            (action = 'cancel' AND (booking_id IS NOT NULL OR hold_id IS NOT NULL))
        ),
    CONSTRAINT ck_approval_price_non_negative
        CHECK (displayed_price_vnd >= 0),
    CONSTRAINT ck_approval_status
        CHECK (status IN ('pending', 'consumed', 'expired', 'revoked'))
);

CREATE INDEX IF NOT EXISTS idx_approval_records_verify
    ON approval_records (approval_id, user_id, destination_id, status);

CREATE INDEX IF NOT EXISTS idx_approval_records_trip
    ON approval_records (trip_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_approval_records_expiry
    ON approval_records (expires_at, status);

-- ============================================================================
-- 4. BẢNG TRACE_EVENTS (Observability, UC-06 Coordination & Eval Runner)
-- ============================================================================
CREATE TABLE IF NOT EXISTS trace_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id VARCHAR(128) NOT NULL,
    trip_id UUID NULL,
    user_id VARCHAR(128) NULL,
    destination_id VARCHAR(64) NULL,
    node VARCHAR(64) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '14 days'),

    CONSTRAINT ck_trace_event_type CHECK (
        event_type IN (
            'workflow_step', 'model_call', 'tool_call', 'skill_call',
            'validator_run', 'review_finding', 'approval_decision',
            'checkpoint', 'compaction', 'guardrail', 'error'
        )
    )
);

CREATE INDEX IF NOT EXISTS idx_trace_events_run
    ON trace_events (run_id, created_at ASC);

CREATE INDEX IF NOT EXISTS idx_trace_events_trip
    ON trace_events (trip_id, created_at ASC)
    WHERE trip_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_trace_events_user_dest
    ON trace_events (user_id, destination_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_trace_events_expiry
    ON trace_events (expires_at);
```

---

## 7. Quy trình Dọn dẹp Dữ liệu Tự động (Retention Purge — D-08)

Để thực thi quyết định **D-08** và đảm bảo không còn trace cá nhân của các chuyến đi đã bị xóa, cơ sở dữ liệu định nghĩa hàm `purge_expired_records(p_now TIMESTAMPTZ DEFAULT NOW())`. Tham số `p_now` mặc định là `NOW()` khi gọi từ `pg_cron`, đồng thời cho phép truyền thời gian giả lập (fixed clock) khi chạy integration test:

```sql
CREATE OR REPLACE FUNCTION purge_expired_records(p_now TIMESTAMPTZ DEFAULT NOW())
RETURNS TABLE(
    purged_trips INT,
    purged_memories INT,
    purged_approvals INT,
    purged_traces INT,
    purged_sessions INT
) LANGUAGE plpgsql AS $$
DECLARE
    v_trips INT;
    v_memories INT;
    v_approvals INT;
    v_traces INT;
    v_sessions INT;
BEGIN
    -- 1. Xóa các trace_events đã quá hạn 14 ngày HOẶC gắn với chuyến đi đã soft-delete / hết hạn
    DELETE FROM trace_events te
    WHERE te.expires_at < p_now
       OR (
           te.trip_id IS NOT NULL AND EXISTS (
               SELECT 1 FROM trip_states ts
               WHERE ts.trip_id = te.trip_id
                 AND (ts.deleted_at IS NOT NULL OR ts.expires_at < p_now)
           )
       );
    GET DIAGNOSTICS v_traces = ROW_COUNT;

    -- 2. Hard-delete các chuyến đi đã soft-delete trên 1 ngày HOẶC đã hết hạn 30 ngày
    -- Lưu ý: Ràng buộc ON DELETE CASCADE sẽ tự động xóa các approval_records gắn với chuyến đi này
    DELETE FROM trip_states
    WHERE (deleted_at IS NOT NULL AND deleted_at < p_now - INTERVAL '1 day')
       OR expires_at < p_now;
    GET DIAGNOSTICS v_trips = ROW_COUNT;

    -- 3. Xóa các mục bộ nhớ sở thích đã hết hạn (90 ngày cho normal, 30 ngày cho sensitive)
    DELETE FROM memory_items
    WHERE expires_at < p_now;
    GET DIAGNOSTICS v_memories = ROW_COUNT;

    -- 4. Xóa các bản ghi phê duyệt: hết hạn (pending/expired) HOẶC đã dùng/thu hồi quá 30 ngày
    DELETE FROM approval_records
    WHERE (expires_at < p_now AND status IN ('pending', 'expired'))
       OR (status IN ('consumed', 'revoked') AND created_at < p_now - INTERVAL '30 days');
    GET DIAGNOSTICS v_approvals = ROW_COUNT;

    -- 5. Xóa phiên đăng nhập đã hết hạn (kể cả đã revoke); không đặt TTL mới
    DELETE FROM user_sessions
    WHERE expires_at < p_now;
    GET DIAGNOSTICS v_sessions = ROW_COUNT;

    RETURN QUERY SELECT v_trips, v_memories, v_approvals, v_traces, v_sessions;
END;
$$;
```

Phiên bản trên do migration `0006_auth_conversation_hardening` tạo (bản `0001_init` chỉ có bốn cột kết quả). Hàm chỉ được thực thi bởi role sở hữu của FastAPI; quyền `EXECUTE` đã bị thu hồi khỏi `PUBLIC`, `anon`, `authenticated` và `service_role`.

*Cấu hình `pg_cron` trên Supabase (chạy vào 03:00 UTC mỗi ngày):*
```sql
SELECT cron.schedule(
    'purge-expired-records-daily',
    '0 3 * * *',
    $$SELECT purge_expired_records();$$
);
```

---

## 8. Quyền truy cập Database (D-18 — không dùng Supabase Auth/RLS `auth.uid()`)

Theo **D-18**, Supabase chỉ là PostgreSQL managed; FastAPI tự quản lý tài khoản, refresh token và JWT, nên không có danh tính Supabase nào để policy `auth.uid()` so khớp. Vì vậy:

1. **Không dùng `auth.uid()` hoặc policy Supabase Auth.** Bốn policy `*_owner_isolation` của migration `0002_supabase_rls_cron` đã bị xóa bởi `0005_application_schema`, và RLS trên `trip_states`, `memory_items`, `approval_records`, `trace_events` đã được tắt. Không thêm lại các policy này.
2. **Thu hồi Data API / public role.** `0005` thu hồi quyền trên 18 bảng khỏi `anon`, `authenticated`; `0006_auth_conversation_hardening` thu hồi thêm khỏi `service_role`, trên bảng `schema_migrations`, quyền `EXECUTE` của `purge_expired_records()` (kể cả từ `PUBLIC`) và `ALTER DEFAULT PRIVILEGES` cho bảng/sequence/function tạo sau trong cùng schema. Supabase PostgREST/Data API vì thế không đọc/ghi được bảng nào của ứng dụng.
3. **Chỉ role database của FastAPI truy cập.** FastAPI kết nối bằng `DATABASE_URL` với role sở hữu bảng. Owner isolation được thực thi trong service code: mọi `SELECT`/`UPDATE`/`DELETE` gắn `user_id` lấy từ JWT `sub` (và `destination_id` khi có), không lấy từ body/query.
4. **Ràng buộc toàn vẹn thay cho policy.** Foreign key owner (`user_id → users.user_id`) trên mọi bảng người dùng, FK ghép `messages(agent_session_id, user_id) → agent_sessions(agent_session_id, user_id)` để message không thể thuộc session của user khác, và check constraint cho email chuẩn hóa, độ dài hash, thời hạn session.
5. **Kiểm thử.** Integration test chạy trên schema `integration_test` với role `app_test_role` (migration `0003`), không có quyền ghi vào `public`.

> D-04 yêu cầu bật RLS cho mọi database API có thể bị gọi trực tiếp. Sau `0005`/`0006` không còn role Data API nào có quyền trên bảng, nên không có đường gọi trực tiếp; nếu sau này cấp lại quyền cho bất kỳ role ngoài FastAPI, phải bật RLS (không dùng `auth.uid()`) và ghi quyết định mới trước.

---

## 9. Ánh xạ SQLAlchemy Async Models (`apps/backend/src/models/`)

Theo quyết định **D-15**, **D-18/D-19** và **D-28**, backend ánh xạ toàn bộ **20 bảng** (`18` bảng application từ `0001`/`0005`, `poi_images` từ `0008` và `password_reset_challenges` từ `0011`) trong `docs/DATABASE.txt` sang 20 Declarative Models trong `apps/backend/src/models/`. [Kiểm chỉ đọc ngày 01/12/2026](../reports/PS3.2.3-shared-0011-2026-12-01.json) xác nhận shared đã có ledger 0011, bảng reset và cột `users.password_reset_at`; RLS bật, không có quyền bảng cho các Data API role. Đây là quan sát trạng thái, không phải thao tác triển khai hoặc thay thế yêu cầu review D-28.

| SQLAlchemy Model | Tệp mã nguồn | Tên bảng | Trách nhiệm chính |
| :--- | :--- | :--- | :--- |
| `TripStateModel` | `src/models/trip_states.py` | `trip_states` | Lưu hồ sơ, lịch trình, review, tiến độ, booking, checkpoint và compaction trong `state_json`; kiểm soát phiên bản qua `version`. |
| `MemoryItemModel` | `src/models/memory_items.py` | `memory_items` | Lưu từng mục sở thích của người dùng theo `scope`, `destination_id`, `kind`, `sensitivity`, `consent_at` và `expires_at`. |
| `ApprovalRecordModel` | `src/models/approval_records.py` | `approval_records` | Lưu token phê duyệt một lần gắn chặt với `(trip_id, user_id, destination_id)`, `action`, `hold_id`/`booking_id`, `displayed_price_vnd` và `used_at`. |
| `TraceEventModel` | `src/models/trace_events.py` | `trace_events` | Lưu sự kiện trace append-only theo `run_id`, `trip_id`, `user_id`, `destination_id`, `node`, `event_type` và `payload`. |
| `UserModel` | `src/models/users.py` | `users` | Quản lý tài khoản (`user_id`, `email` chuẩn hóa, `password_hash`, `role`, `status`). |
| `PasswordResetChallengeModel` | `src/models/password_reset_challenges.py` | `password_reset_challenges` | Lưu HMAC, hạn sử dụng, số lần yêu cầu và xác thực OTP/token đặt lại mật khẩu (D-28). |
| `UserSessionModel` | `src/models/user_sessions.py` | `user_sessions` | Lưu phiên đăng nhập, `refresh_token_hash`, `expires_at` và `revoked_at`. |
| `UserProfileModel` | `src/models/user_profiles.py` | `user_profiles` | Lưu thông tin hiển thị và tùy chọn mặc định của người dùng. |
| `AgentSessionModel` | `src/models/agent_sessions.py` | `agent_sessions` | Quản lý phiên hội thoại theo `user_id`, `destination_id` và `kind` (`place_qa`/`trip_companion`/`assistant_chat`). |
| `MessageModel` | `src/models/messages.py` | `messages` | Lưu tin nhắn trong phiên hội thoại kèm `citations_json`, `metadata_json`, `run_id`. |
| `MediaFileModel` | `src/models/media_files.py` | `media_files` | Lưu metadata tệp đính kèm của người dùng (`object_key`, `mime_type`, `byte_size`). |
| `TripAlertModel` | `src/models/trip_alerts.py` | `trip_alerts` | Lưu cảnh báo chuyến đi (`info`, `warning`, `critical`) và trạng thái xử lý (`open`, `resolved`, `dismissed`). |
| `TripSummaryModel` | `src/models/trip_summaries.py` | `trip_summaries` | Lưu bản tóm tắt chuyến đi gắn với `generated_from_version`. |
| `PlaceReviewModel` | `src/models/place_reviews.py` | `place_reviews` | Lưu đánh giá cộng đồng theo `destination_id` và `poi_id`. |
| `ReviewReportModel` | `src/models/review_reports.py` | `review_reports` | Lưu báo cáo vi phạm đối với bài đánh giá địa điểm. |
| `ReviewModerationLogModel` | `src/models/review_moderation_logs.py` | `review_moderation_logs` | Lưu lịch sử kiểm duyệt (`approve`, `reject`, `hide`, `restore`) của điều hành viên. |
| `OperatorProposalModel` | `src/models/operator_proposals.py` | `operator_proposals` | Lưu đề xuất cập nhật dữ liệu vận hành theo điểm đến. |
| `AuditAccessLogModel` | `src/models/audit_access_logs.py` | `audit_access_logs` | Lưu nhật ký kiểm toán truy cập và thao tác quản trị (`allowed`, `denied`, `error`). |
| `SystemConfigModel` | `src/models/system_configs.py` | `system_configs` | Lưu cấu hình hệ thống không nhạy cảm theo `config_key`. |
| `PoiImageModel` | `src/models/poi_images.py` | `poi_images` | Lưu siêu dữ liệu ảnh POI đã xác minh nguồn/giấy phép theo `destination_id` và `poi_id` (`0008_poi_images`). |

- **Quy tắc bất biến:**
  - Endpoint FastAPI **không bao giờ** trả trực tiếp `TripStateModel`, `MemoryItemModel`, `ApprovalRecordModel` hay `TraceEventModel` ra HTTP response, mà luôn chuyển đổi sang các Pydantic Response DTO tương ứng tại `apps/backend/src/api/dtos/` (không chứa trường `user_id`).
  - Mọi bài kiểm thử tích hợp database (`tests/`) phải override `get_db()` bằng session cô lập trên schema test và kiểm tra trực tiếp:
    1. Chặn đọc/ghi chéo giữa `user_a` và `user_b` (0 cross-user leak).
    2. Chặn trộn dữ liệu giữa `da-lat` và `nha-trang` (0 cross-destination leak).
    3. Bắn `409 Conflict` khi cập nhật `trip_states` với `version` cũ (OCC stale version).
    4. Từ chối `confirm_booking` / `cancel_booking` khi thiếu `approval_id`, sai giá, hết hạn hoặc dùng lại lần 2.
    5. Gọi `SELECT * FROM purge_expired_records(:fixed_future_time)` để xác minh xóa đúng các bản ghi hết hạn.
    6. Schema `integration_test` được `scripts/setup_test_db.py` dựng từ chuỗi migration hiện có `0001`–`0011`; test tạo dòng `users` trước khi ghi bảng có owner (FK `0006`) và kiểm constraint auth/hội thoại trong `tests/integration/test_auth_conversation_schema.py`.

---

## 10. Ma trận Độ phủ Yêu cầu MVP (UC / US / UT Traceability Matrix)

| Use Case | User Stories liên quan | Bảng & Cột đáp ứng | Kịch bản Unit / Integration Test bắt buộc (UT/IT) |
| :--- | :--- | :--- | :--- |
| **UC-01** (Hồ sơ chuyến đi) | US01, US03, US04, US07, US08 | `trip_states` (`destination_id NULL` khi `draft`, `requested_destination`, `state_json.profile`, `state_json.clarification_questions`), `trace_events` | - Lưu draft khi `route='ask_user'` (`destination_id` có thể `NULL`).<br>- Lưu trace/draft khi `route='unsupported'` (`destination_id=NULL`, `requested_destination='Bangkok'`).<br>- Chặn chuyển sang `planned` nếu `destination_id IS NULL`. |
| **UC-02** (Lịch trình & Validator) | US09, US12–14, US16–17, US20–22, US32, US66 | `trip_states` (`destination_id`, `start_date`, `end_date`, `state_json.itinerary`, `state_json.bookings`), `approval_records`, `trace_events` | - Kiểm tra `ck_trip_dates` (1–5 ngày, `end_date >= start_date`).<br>- Lưu lịch trình qua tối đa 4 vòng validator và lưu vi phạm còn lại trong `state_json.itinerary.violations`.<br>- Ghi trace từng vòng: tool → itinerary → violation → sửa. |
| **UC-03** (Thuyết minh song ngữ) | US05, US35–41 | `trace_events` (`destination_id`, `node='narrate'`, `payload.usage`, `payload.result_summary`), Qdrant Cloud | - Ghi trace truy xuất RAG kèm `destination_id` và citation.<br>- Đảm bảo không ghi tọa độ vị trí chính xác của du khách vào `trace_events.payload`. |
| **UC-04** (Sự cố, Resume & Compaction) | US24–28, US42–45, US67 | `trip_states` (`version`, `state_json.pending_decision`, `state_json.completed_slot_ids`, `state_json.last_checkpoint`, `state_json.compaction_summary`), `approval_records` | - Ngắt phiên khi đang có `pending_decision`, mở lại đọc đúng điểm dừng.<br>- Hai request chọn phương án cùng lúc: 1 thành công (`version + 1`), 1 nhận `409 Conflict`.<br>- Tool lỗi khi replan: rollback giữ nguyên `state_json` cũ.<br>- Kiểm tra `compaction_summary` đủ 5 mục và khớp `state_version`. |
| **UC-06** (Hội đồng 4 Agent Review) | US65, US68, US70 | `trip_states` (`state_json.review_reports`, `state_json.review_round`), `trace_events` (`node IN ('local_expert', 'budget_checker', 'safety_reviewer')`) | - Reviewer chỉ có quyền đọc, không thể ghi `trip_states`, `memory_items` hoặc `approval_records`.<br>- Lưu kết quả verdict & findings theo `slot_ref` của từng reviewer.<br>- Truy vấn coordination trace theo `run_id` và `trip_id`. |
| **UC-07** (Ghi nhớ Sở thích) | US02, US62, US64 | `memory_items` (`user_id`, `scope`, `destination_id`, `kind`, `sensitivity`, `value`, `source`, `consent_at`, `expires_at`) | - Lưu nhiều mục cùng `kind` và xem/sửa/xóa từng mục theo `memory_id`.<br>- Từ chối INSERT `sensitivity='sensitive'` nếu `consent_at IS NULL`.<br>- Không áp dụng memory `scope='destination'` của Đà Lạt cho chuyến Nha Trang.<br>- Chặn hoàn toàn User A đọc/sửa/xóa memory của User B.<br>- Kiểm thử `purge_expired_records()` xóa đúng hạn 90 ngày / 30 ngày. |
