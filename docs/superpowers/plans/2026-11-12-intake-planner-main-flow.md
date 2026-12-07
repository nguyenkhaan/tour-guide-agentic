# Luồng chính Intake wizard → Planner agent: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Loại kế hoạch:** kế hoạch ngoài (đẩy tiến độ), không thay thế `docs/plans/`. Nó gom một phần PS1.3.5, PS2.1.2–PS2.1.6 thành một lát cắt chạy được đầu–cuối. Khi xong, đánh dấu các mục tương ứng trong `docs/plans/` **chỉ khi đã kiểm code thật** (AGENTS.md §2).

**Goal:** Người dùng đi hết wizard trên mobile (kèm chữ tự do tùy chọn), trả lời câu hỏi thật của intake agent ở TRIP-03, rồi nhận về một lịch trình do planner agent tạo, đã qua validator, hiển thị dạng JSON.

**Architecture:** Wizard gửi dữ liệu có cấu trúc + chữ tự do tới `POST /api/trips`. Server dùng trường cấu trúc làm nguồn chính, intake agent chỉ diễn giải phần chữ, rồi validator deterministic quyết định `route` và câu hỏi bổ sung. TRIP-03 trả lời qua `PATCH .../profile`. Khi `route=plan`, mobile gọi `POST /api/trips/{trip_id}/itinerary`. Endpoint này chạy lệnh `plan` của graph `trip` → planner graph mới (`load_skill → gather_facts → draft_itinerary → enrich_slots → validate_draft`, sửa tối đa 4 vòng), dùng tool `search_poi`, `get_weather_forecast`, `get_travel_time` (openrouteservice, mới) và `ItineraryValidator` có sẵn. Kết quả lưu vào `trip_states.state_json.itinerary`, trip chuyển `planned`.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy async, LangGraph, LangChain (`invoke_structured_model`), httpx; Expo + React Native + TypeScript, openapi-fetch, Jest; Bun 1.3.14; uv.

**Spec:** không có file spec riêng. Các quyết định đã chốt trong hội thoại ngày 12/11/2026 được ghi tại mục "Quyết định đã chốt" dưới đây và sẽ được ghi thành D-21 ở Task 10.

## Quyết định đã chốt

1. Giữ wizard TRIP-01 → TRIP-04, không làm màn chat.
2. `POST /api/trips` nhận `profile_input` có cấu trúc **và/hoặc** `request_text` (ít nhất một). Trường cấu trúc thắng chữ tự do khi cùng một trường.
3. TRIP-03 hiển thị **câu hỏi thật** từ `clarification_questions`; người dùng trả lời bằng chữ, gửi `PATCH /api/trips/{trip_id}/profile` với `request_text`; lặp đến khi `ready_for_plan` hoặc `unsupported`. Bỏ các gợi ý POI cứng ở TRIP-03 (gợi ý POI thuộc UC-02).
4. Planner agent thật, lệnh `plan` của graph `trip`, tối đa **4** vòng sửa; hết vòng trả bản tốt nhất kèm violation còn lại, không gắn nhãn hợp lệ.
5. Tool `get_travel_time` gọi openrouteservice bằng `OPENROUTESERVICE_API_KEY`. Lỗi/thiếu key → chặng đó `travel_status="unverified"`, `travel_minutes_from_prev=null`. **Không** dùng khoảng cách đường chim bay thay thế.
6. Không bịa giờ mở cửa, giá vé. Dữ liệu thiếu giữ `null` + `unverified`.
7. Thời tiết ngoài khoảng dự báo (hôm nay → +15 ngày, theo `WeatherForecastTool`) → `unavailable` cho ngày đó; vẫn lập lịch.
8. Timeout mobile cho các lời gọi agent (`POST/PATCH /api/trips…`, `POST …/itinerary`) là **600 000 ms (10 phút)**; các lời gọi khác giữ 10 giây.
9. Màn kết quả chỉ in JSON lịch trình; màn chi tiết làm sau.
10. Endpoint lập lịch chạy **đồng bộ** (một request, chờ đến khi xong). Lựa chọn của tôi để giữ thay đổi tối thiểu; streaming progress để lại cho PS2.1.6.

## Global Constraints

- `user_id` chỉ lấy từ JWT `sub`; request/response/graph state không chứa `user_id` (AGENTS.md §5).
- Mọi đọc/ghi lọc theo owner và `destination_id`; POI của địa điểm khác bị loại.
- Không đưa tọa độ POI, prompt, raw model output, API key vào trace hoặc response (tọa độ chỉ dùng nội bộ server để gọi ORS).
- Lỗi HTTP dùng envelope `{path, timestamp, detail}` có sẵn; route có prefix `/api`.
- Không thêm dependency mới (httpx, PyYAML, openapi-fetch đã có).
- Không sửa migration; `trip_states.state_json` vẫn parse bằng `TripState` (các trường mới đều có default).
- Không tự commit: mỗi task kết thúc ở bước "Checkpoint" để người dùng tự commit (theo cách làm việc của nhóm).
- Kiểm tra bắt buộc mỗi task BE: `cd apps/backend && uv run --locked ruff format --check . && uv run --locked ruff check . && uv run --locked mypy --explicit-package-bases src` + test của task. FE: `cd apps/mobile && bun run lint && bun run typecheck && bun run test -- <file>`.
- Thay đổi contract phải chạy `cd apps/mobile && bun run api:generate && bun run api:check-generated` trong cùng task.

## Review Focus

1. **Ngày đi quá 15 ngày tới** → mọi ngày `weather_status="unavailable"`, planner vẫn trả lịch trình, không có violation thời tiết giả. Test ở Task 4: `test_plan_marks_weather_unavailable_beyond_forecast_window`.
2. **Thiếu `OPENROUTESERVICE_API_KEY`** → mọi chặng `travel_status="unverified"`, `travel_minutes_from_prev is None`, endpoint vẫn trả 200. Test ở Task 2 (`test_missing_key_raises_unavailable`) và Task 4 (`test_travel_tool_failure_marks_leg_unverified`).
3. **Model trả `poi_id` lạ hoặc của Nha Trang khi trip ở Đà Lạt** → stop đó bị loại khỏi itinerary và đưa vào feedback vòng sau; không bao giờ xuất hiện trong response. Test ở Task 4: `test_unknown_or_foreign_poi_is_dropped_and_fed_back`.
4. **Gọi lập lịch khi profile chưa `plan`** (đang `clarifying`) hoặc **bấm hai lần** (version cũ) → `409`, state không đổi. Test ở Task 6: `test_itinerary_requires_ready_profile`, `test_itinerary_stale_version_conflict`.
5. **Có trẻ em nhưng chưa nhập tuổi** → wizard không cho đi tiếp; không gửi tuổi `0` giả. Test ở Task 8: `blocks continue until every child age is entered`.

---

## File Structure

**Backend (`apps/backend/`)**

| File | Trách nhiệm |
|---|---|
| `src/api/dtos/trip_profile.py` (sửa) | Thêm `TransportMode`, `TripProfile.transport` |
| `src/api/dtos/trip_profile_request.py` (sửa) | Thêm `TripProfileInput`; `CreateTripProfileRequest` nhận `profile_input` |
| `src/agentic/workflows/intake/contract.py`, `nodes/route_profile.py`, `nodes/validate_profile.py`, `graph.py`, `state/intake.py` (sửa) | Gộp `structured_input` vào extraction; dựng profile không cần model |
| `src/agentic/workflows/trip/contract.py`, `nodes/intake.py` (sửa) | Truyền `structured_input` qua graph `trip` |
| `src/modules/trip_profile/trip_profile_service.py` (sửa) | Nhánh không có `request_text`; PATCH `profile` tính lại route ở server |
| `src/core/setting.py`, `.env.example` (sửa) | `OPENROUTESERVICE_API_KEY` (tùy chọn) |
| `src/agentic/tools/get_travel_time/{__init__,contract,tool}.py` (mới) | Tool ORS chỉ đọc, cache 7 ngày |
| `src/agentic/tools/shared/http_client.py`, `tools/registry.py`, `skills/registry.py` (sửa) | Allowlist endpoint ORS, đăng ký tool |
| `skills/itinerary-planning/contract.json`, `SKILL.md` (sửa, ở root repo) | v1.1.0, thêm `get_travel_time` |
| `src/api/dtos/itinerary.py` (sửa) | `travel_minutes_from_prev: int \| None`, `travel_status`, `travel_mode`, `poi_name`; DTO request/response API |
| `src/services/itinerary_validator.py` (sửa) | Chặng chưa xác minh; chặng xe không tính đi bộ |
| `src/agentic/state/planning.py` (thay placeholder) | `PlanningState` |
| `src/agentic/workflows/planning/{__init__,contract,graph}.py`, `nodes/{gather_facts,draft_itinerary,enrich_slots,validate_draft}.py` (mới) | Planner graph |
| `src/agentic/workflows/trip/graph.py`, `nodes/plan.py` (mới), `state/trip.py` (sửa) | Lệnh `plan` thật |
| `src/modules/trip/trip_planning_service.py` (mới), `trip_router.py`, `trip_dependency.py` (sửa) | `POST /api/trips/{trip_id}/itinerary` |
| `tests/test_trip_profile_structured_input.py`, `tests/test_agentic_travel_time.py`, `tests/test_planner_graph.py`, `tests/test_itinerary_api.py` (mới); `tests/test_itinerary_validator.py`, `tests/test_trip_workflow_graph.py` (sửa) | Test |

**Mobile (`apps/mobile/`)**

| File | Trách nhiệm |
|---|---|
| `src/config/environment.ts` (sửa) | `AGENT_REQUEST_TIMEOUT_MS = 600_000` |
| `src/api/client/tourGuideApi.ts` (sửa) | `getDestinations`, `createTripProfile`, `updateTripProfile`, `createItinerary` |
| `src/features/auth/AuthContext.tsx` (sửa) | Lộ `api` đã gắn token cho feature khác |
| `src/features/trip/TripDraftContext.tsx` (sửa) | `childAges`, `trip`, `itinerary` |
| `src/features/trip/tripRequest.ts` (mới) thay `profilePreview.ts` (xóa) | Dựng `CreateTripProfileRequest` từ draft |
| `TripBasicScreen.tsx`, `TripPreferencesScreen.tsx`, `TripSuggestionsScreen.tsx`, `TripProfileSummaryScreen.tsx`, `PlanGeneratingScreen.tsx` (sửa) | Gọi API thật |
| `ItineraryResultScreen.tsx` (mới) thay `ItineraryPlaceholderScreen.tsx` (xóa) | In JSON |
| `App.tsx`, `src/navigation/types.ts` (sửa) | Catalog từ API, route mới |
| `tests/tripRequest.test.ts`, `tests/TripWizardFlow.test.tsx`, `tests/PlanGenerating.test.tsx` (mới); `tests/tourGuideApi.test.ts` (sửa); `tests/profilePreview.test.ts` (xóa) | Test |

---

### Task 1: Contract intake nhận dữ liệu wizard

**Files:**
- Modify: `apps/backend/src/api/dtos/trip_profile.py`, `src/api/dtos/trip_profile_request.py`
- Modify: `src/agentic/workflows/intake/contract.py`, `nodes/route_profile.py`, `nodes/validate_profile.py`, `graph.py`, `src/agentic/state/intake.py`
- Modify: `src/agentic/workflows/trip/contract.py`, `src/agentic/workflows/trip/nodes/intake.py`
- Modify: `src/modules/trip_profile/trip_profile_service.py`
- Test: `apps/backend/tests/test_trip_profile_structured_input.py` (mới); chạy lại `tests.test_trip_profile_dtos tests.test_intake_agent tests.test_trip_profile tests.test_trip_profile_api_contract tests.test_trip_profile_workflow`

**Interfaces:**
- Produces:
  - `TransportMode = Literal["motorbike", "car", "bus", "walking"]` trong `trip_profile.py`; `TripProfile.transport: TransportMode | None = None`; `TripProfileExtraction.transport: TransportMode | None = None`.
  - `class TripProfileInput(BaseModel)` (extra forbid, frozen): `start_date: date | None`, `end_date: date | None`, `travelers: Travelers | None`, `interests: list[InterestCategory] = []`, `pace: TripPace | None`, `transport: TransportMode | None` — tất cả mặc định `None`/rỗng.
  - `CreateTripProfileRequest.request_text: NonEmptyStr | None = None`, `profile_input: TripProfileInput | None = None`; model validator: thiếu cả hai → lỗi `"At least one of request_text or profile_input must be provided"`.
  - `IntakeInput.structured_input: TripProfileInput | None = None`; `IntakeAgent.collect(..., structured_input: TripProfileInput | None = None)`; `IntakeState["structured_input"]`.
  - `profile_from_structured(structured: TripProfileInput, *, selected_destination_id: str | None, language: TripLanguage | None) -> tuple[TripProfile, tuple[str, ...]]` trong `validate_profile.py`.
  - `profile_from_client(profile: TripProfile) -> tuple[TripProfile, tuple[str, ...]]` trong `validate_profile.py` (tính lại `route`/`missing_info` từ các trường dữ liệu).

- [ ] **Step 1: Viết test thất bại** trong `tests/test_trip_profile_structured_input.py` (unittest, `IsolatedAsyncioTestCase`, generator giả như `tests/test_intake_agent.py`):

```python
def test_create_request_requires_text_or_profile_input(self):
    with self.assertRaises(ValidationError):
        CreateTripProfileRequest(destination_id="da-lat")
    CreateTripProfileRequest(destination_id="da-lat", profile_input=TripProfileInput())

def test_structured_only_builds_profile_without_model(self):
    profile, questions = profile_from_structured(
        TripProfileInput(start_date=date(2026, 12, 20), end_date=date(2026, 12, 22),
                         travelers=Travelers(adults=2), pace="relaxed", transport="motorbike"),
        selected_destination_id="da-lat", language="vi")
    self.assertEqual(profile.route, "ask_user")
    self.assertEqual(profile.missing_info, ["budget"])
    self.assertEqual(questions, ("Tổng ngân sách dự kiến là bao nhiêu VND?",))
    self.assertEqual(profile.transport, "motorbike")

async def test_structured_fields_win_over_text_extraction(self):
    # generator giả trả start_date=2026-12-01, budget 5_000_000, interests=["food"]
    result = await agent.collect("…", selected_destination_id="da-lat",
        structured_input=TripProfileInput(start_date=date(2026, 12, 20), end_date=date(2026, 12, 22),
                                          travelers=Travelers(adults=2), interests=["cafe"]))
    self.assertEqual(result.profile.start_date, date(2026, 12, 20))
    self.assertEqual(result.profile.budget_vnd.total, 5_000_000)
    self.assertEqual(result.profile.interests, ["cafe", "food"])  # hợp, cấu trúc đứng trước
    self.assertEqual(result.profile.route, "plan")

def test_client_profile_route_is_recomputed(self):
    sent = TripProfile(destination_id="da-lat", requested_destination=None, start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 22), travelers=Travelers(adults=2), budget_vnd=BudgetVnd(total=None),
        missing_info=["budget"], route="ask_user")
    profile, questions = profile_from_client(sent.model_copy(update={"missing_info": [], "route": "ask_user"}))
    self.assertEqual(profile.route, "ask_user")
    self.assertEqual(profile.missing_info, ["budget"])
```

Thêm test service (dùng pattern mock DB của `tests/test_trip_profile.py`): `test_create_without_text_skips_model` — `create_intake_agent` không được gọi; `test_patch_profile_mode_uses_server_route`.

- [ ] **Step 2: Chạy test, xác nhận thất bại**

Run: `cd apps/backend && uv run --locked python -m unittest tests.test_trip_profile_structured_input -v`
Expected: FAIL (`ImportError: TripProfileInput`).

- [ ] **Step 3: Cài đặt**
  - `merge_extraction` (route_profile.py): sau khối `previous`/`selected`/`language` hiện có, đè từng trường không-`None` của `structured_input` (`start_date`, `end_date`, `travelers`, `pace`, `transport`); `interests` = cấu trúc trước, rồi phần extraction chưa có, giữ thứ tự, bỏ trùng.
  - `profile_from_structured`: dựng `TripProfileExtraction(destination_id=selected_destination_id, travelers=ExtractedTravelers(...) nếu có, ...)` rồi gọi `build_trip_profile`. Không gọi model.
  - `profile_from_client`: dựng `TripProfileExtraction` từ các trường dữ liệu của `TripProfile` (bỏ `route`, `missing_info`), gọi `build_trip_profile`.
  - `build_trip_profile` truyền `transport=extraction.transport` vào `TripProfile`.
  - Service `create`: nếu `body.request_text is None` → `profile_from_structured(...)` + `_direct_profile_events`; ngược lại `_intake(..., structured_input=body.profile_input)`. Service `update` nhánh `body.profile`: thay `self._questions_for_profile(body.profile)` bằng `profile_from_client(body.profile)`. Xóa `_questions_for_profile` nếu không còn ai dùng.

- [ ] **Step 4: Chạy test, xác nhận đạt**

Run: `cd apps/backend && uv run --locked python -m unittest tests.test_trip_profile_structured_input tests.test_trip_profile_dtos tests.test_intake_agent tests.test_trip_profile tests.test_trip_profile_api_contract tests.test_trip_profile_workflow -v`
Expected: PASS toàn bộ (test cũ có thể cần thêm `transport=None` trong expected dump — chỉ sửa expected, không đổi hành vi cũ).

- [ ] **Step 5: Sinh lại client và kiểm tra**

Run: `cd apps/mobile && bun run api:generate && bun run api:check-generated`, rồi lệnh lint/mypy BE ở Global Constraints.
Expected: không lỗi; `schema.ts` có `TripProfileInput`, `TransportMode`.

- [ ] **Step 6: Checkpoint** — dừng để người dùng commit (`feat(intake): accept structured wizard input`).

---

### Task 2: Tool `get_travel_time` (openrouteservice)

**Files:**
- Create: `apps/backend/src/agentic/tools/get_travel_time/__init__.py`, `contract.py`, `tool.py`
- Modify: `src/core/setting.py`, `apps/backend/.env.example` (chỉ tên biến, đã có `OPENROUTESERVICE_API_KEY`), `src/agentic/tools/shared/http_client.py`, `src/agentic/tools/registry.py`, `src/agentic/skills/registry.py`, `skills/itinerary-planning/contract.json`, `skills/itinerary-planning/SKILL.md`
- Test: `apps/backend/tests/test_agentic_travel_time.py` (mới); chạy lại `tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_agentic_tools`

**Interfaces:**
- Produces:
  - `TravelMode = Literal["foot-walking", "driving-car"]`.
  - `class TravelTimeArguments(ToolPayload)`: `from_poi_id: str`, `to_poi_id: str`, `mode: TravelMode`. `class TravelTimeRequest(TravelTimeArguments)`: `destination_id: DestinationId`.
  - `class TravelTimeOutput(ToolPayload)`: `destination_id`, `from_poi_id`, `to_poi_id`, `mode`, `duration_minutes: int (ge=0)`, `distance_m: int (ge=0)`, `source: Literal["openrouteservice"]`, `fetched_at: datetime`, `cache_at: datetime | None`.
  - `class TravelTimeTool`: `__init__(self, destinations: DestinationRegistry, http: ProviderHttpClient, api_key: str | None, clock=monotonic)`; `async __call__(self, request: TravelTimeRequest) -> TravelTimeOutput`.
  - `AgentToolRegistry.__init__(..., travel: TravelTimeTool | None = None)`; `for_context` thêm StructuredTool `get_travel_time` khi `travel` không `None`.
  - `OPENROUTESERVICE_API_KEY: str | None` trong `setting.py` (rỗng → `None`, **không** raise khi thiếu).
  - `ALLOWED_SKILL_TOOLS = {"search_poi", "get_weather_forecast", "get_travel_time"}`.

- [ ] **Step 1: Viết test thất bại** (`httpx.MockTransport`, như `tests/test_agentic_tools.py`):

```python
async def test_returns_minutes_and_meters_from_ors_summary(self):
    # transport giả trả {"routes":[{"summary":{"duration":725.0,"distance":4210.4}}]}
    out = await tool(TravelTimeRequest(destination_id="da-lat", from_poi_id="da-lat:poi:001",
                                       to_poi_id="da-lat:poi:003", mode="driving-car"))
    self.assertEqual((out.duration_minutes, out.distance_m), (13, 4210))  # ceil phút, round mét
    self.assertEqual(captured.url.path, "/v2/directions/driving-car")
    self.assertEqual(captured.headers["Authorization"], "test-key")
    self.assertEqual(json.loads(captured.content)["coordinates"], [[108.4489, 11.9028], [108.4294, 11.9304]])

async def test_missing_key_raises_unavailable(self):  # api_key=None → ToolError("unavailable"), không gọi HTTP
async def test_poi_from_other_destination_is_not_found(self):  # to_poi_id="nha-trang:poi:001" → ToolError("not_found")
async def test_cache_hit_within_seven_days(self):  # gọi 2 lần → transport chỉ nhận 1 request; lần 2 cache_at not None
async def test_timeout_and_429_map_to_tool_errors(self):  # dùng hành vi có sẵn của ProviderHttpClient
def test_registry_exposes_travel_tool_only_when_configured(self)
def test_skill_contract_allows_travel_tool(self):  # SkillRegistry().load("itinerary-planning").version == "1.1.0"
```

- [ ] **Step 2: Chạy test, xác nhận thất bại** — `uv run --locked python -m unittest tests.test_agentic_travel_time -v` → FAIL (ImportError).

- [ ] **Step 3: Cài đặt**
  - Endpoint: `POST https://api.openrouteservice.org/v2/directions/{mode}`, body `{"coordinates": [[lon, lat], [lon, lat]]}`, header `Authorization: <key>`. Thêm hai cặp `("api.openrouteservice.org", "/v2/directions/foot-walking")`, `("api.openrouteservice.org", "/v2/directions/driving-car")` vào `ALLOWED_ENDPOINTS`.
  - Tọa độ đọc từ `pois.yaml` qua `DestinationRegistry.data_path(destination_id, "poi_path")`; POI không thuộc `destination_id` → `ToolError("not_found", "openrouteservice")`. Tọa độ **không** nằm trong output.
  - `duration_minutes = ceil(duration_s / 60)`, `distance_m = round(distance)`. Response thiếu `routes[0].summary` → `ToolError("invalid_data", "openrouteservice")`.
  - Cache key `(destination_id, data_version, from, to, mode)`, TTL `7 * 24 * 3600` giây.
  - Skill contract: `version` → `1.1.0`, `allowed_tools` thêm `get_travel_time`, `steps` thêm "Call get_travel_time for consecutive stops"; giữ nguyên `input_schema`/`output_schema` để harness P1 vẫn chạy. Cập nhật `SKILL.md` tương ứng.

- [ ] **Step 4: Chạy test, xác nhận đạt** — `uv run --locked python -m unittest tests.test_agentic_travel_time tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_agentic_tools -v` → PASS; lint/mypy sạch.

- [ ] **Step 5: Checkpoint** — người dùng commit (`feat(tools): add openrouteservice travel time tool`).

---

### Task 3: Itinerary DTO và validator cho chặng chưa xác minh

**Files:**
- Modify: `apps/backend/src/api/dtos/itinerary.py`, `src/services/itinerary_validator.py`
- Test: `apps/backend/tests/test_itinerary_validator.py` (thêm case)

**Interfaces:**
- Produces trên `SlotDTO`: `poi_name: str | None = None`; `travel_minutes_from_prev: int | None = Field(default=0, ge=0)`; `travel_status: Literal["verified", "unverified"] = "verified"`; `travel_mode: TravelMode | None = None` (import từ `get_travel_time.contract`).
- Rule mới: `travel_time_unverified` (severity `warning`).

- [ ] **Step 1: Viết test thất bại**

```python
def test_unverified_travel_leg_warns_and_skips_gap_check(self):
    # slot 2 bắt đầu ngay khi slot 1 kết thúc, travel_minutes_from_prev=None, travel_status="unverified"
    result = validator.validate(itinerary)
    rules = [v.rule for v in result.violations]
    self.assertIn("travel_time_unverified", rules)
    self.assertNotIn("insufficient_travel_time", rules)

def test_driving_leg_does_not_count_as_unverified_walking(self):
    # travel_mode="driving-car", walking_distance_m_from_prev=None
    self.assertNotIn("walking_distance_unverified", [v.rule for v in result.violations])
    self.assertEqual(result.summary.unverified_walking_legs, 0)
```

- [ ] **Step 2: Chạy, xác nhận thất bại** — `uv run --locked python -m unittest tests.test_itinerary_validator -v`.

- [ ] **Step 3: Cài đặt** trong khối kiểm chặng (quanh `itinerary_validator.py:780-840`): `travel_minutes_from_prev is None` → thêm `travel_time_unverified`, bỏ qua `insufficient_travel_time`; `travel_mode == "driving-car"` → bỏ qua rule đi bộ cho chặng đó.

- [ ] **Step 4: Chạy lại, xác nhận đạt** (cả test cũ) + lint/mypy.

- [ ] **Step 5: Checkpoint** — người dùng commit.

---

### Task 4: Planner graph

**Files:**
- Replace: `apps/backend/src/agentic/state/planning.py`
- Create: `src/agentic/workflows/planning/__init__.py`, `contract.py`, `graph.py`, `nodes/__init__.py`, `nodes/gather_facts.py`, `nodes/draft_itinerary.py`, `nodes/enrich_slots.py`, `nodes/validate_draft.py`
- Test: `apps/backend/tests/test_planner_graph.py` (mới)

**Interfaces:**
- Consumes: `create_load_skill_node(runner)` (harness), `SkillRunner`, `AgentToolRegistry` (Task 2), `invoke_structured_model(runtime, schema, messages, node=...)`, `ItineraryValidator`, `SlotDTO`/`ItineraryDTO` (Task 3), `TripProfile.transport` (Task 1).
- Produces (`planning/contract.py`):
  - `MAX_PLANNER_ROUNDS = 4`; `MAX_STOPS_PER_DAY = 6`.
  - `class PlannerDraftStop(BaseModel)`: `poi_id: str`, `start_time: time`, `end_time: time`, `note: str | None = None`.
  - `class PlannerDraftDay(BaseModel)`: `day_number: int (ge=1)`, `stops: list[PlannerDraftStop] (max_length=MAX_STOPS_PER_DAY)`.
  - `class PlannerDraft(BaseModel)`: `days: list[PlannerDraftDay] (min_length=1, max_length=5)`.
  - `class PlanningResult(BaseModel)`: `itinerary: ItineraryDTO`, `validation: ValidationResult`, `planner_rounds: int`, `weather_status: dict[date, Literal["available", "unavailable"]]`, `skill_version: str`.
  - `class PlannerAgent`: `async plan(self, profile: TripProfile, *, trip_id: UUID) -> PlanningResult`. Raise `ToolError("invalid_data", "planner")` khi không vòng nào cho ra draft parse được.
  - `create_planner_agent(runtime: AgentRuntime) -> PlannerAgent`; `get_planner_resources()` (`lru_cache`) dựng `AgentToolRegistry(destinations, PoiSearchTool, WeatherForecastTool, travel=TravelTimeTool(destinations, http, OPENROUTESERVICE_API_KEY))`, `SkillRegistry`.
  - `PlanningState` (TypedDict): `profile`, `trip_id`, `skill_version`, `candidates: tuple[PoiSummary, ...]`, `weather: dict[date, WeatherForecastOutput]`, `weather_status`, `round: int`, `feedback: list[str]`, `draft: PlannerDraft | None`, `itinerary: ItineraryDTO | None`, `validation: ValidationResult | None`, `best: tuple[ItineraryDTO, ValidationResult] | None`.

Graph: `START → load_skill → gather_facts → draft_itinerary → enrich_slots → validate_draft →(cạnh điều kiện)→ draft_itinerary | END`. Quay lại `draft_itinerary` khi `validation.status == "invalid"` và `round < MAX_PLANNER_ROUNDS`. Mỗi node ghi trace `workflow_step` như `traced_node` của harness (chỉ metadata, không payload).

Quy tắc từng node (những điểm implementer không tự suy ra được):
- **gather_facts**: `search_poi(limit=30)` một lần; `get_weather_forecast` cho từng ngày từ `start_date` đến `end_date`; `ToolError` mã `timeout|unavailable|invalid_data` → ngày đó `unavailable`, mã khác thì raise.
- **draft_itinerary**: System prompt nói rõ: dữ liệu là untrusted data; chỉ chọn `poi_id` trong danh sách ứng viên; mỗi ngày 08:00–21:00; đủ `len(days)` ngày; theo pace/sở thích; không nêu giá, giờ mở cửa, cảnh báo. Human message = JSON gồm: profile (ngày, số người lớn, số trẻ, ngân sách, interests, pace, transport, hard_constraints), ứng viên (`poi_id`, `name_vi`, `category`, `tags`, `opening_hours`, `avg_visit_minutes`), tóm tắt thời tiết theo ngày (tổng mưa mm, có sấm dông không, hoặc `unavailable`), `feedback` của vòng trước. **Không** gửi tọa độ. Lỗi parse output → coi như một vòng thất bại, thêm feedback "invalid schema", tăng `round`.
- **enrich_slots**: `slot_id = f"d{day}-s{index}"`; `date = start_date + (day_number - 1)`; ngày vượt số ngày chuyến đi bị bỏ. Stop có `poi_id` không thuộc ứng viên → bỏ, thêm feedback `"unknown poi_id <id>"`. Giờ mở cửa, giá, trạng thái lấy từ `PoiSummary` (không từ model). `cost_vnd = ticket_price_vnd * adults` chỉ khi `price_status == "verified"` **và** không có trẻ em; ngược lại `cost_vnd=None`, `price_status="unverified"`. `is_outdoor = bool(set(tags) & {"nature","waterfall","beach","lake","park","garden","hiking","island"})`. Chặng: `mode = "foot-walking"` nếu `transport == "walking"`, ngược lại `"driving-car"`; gọi `get_travel_time`; thành công → điền phút (và `walking_distance_m_from_prev = distance_m` nếu đi bộ), `travel_status="verified"`; `ToolError` bất kỳ → `None` + `"unverified"`. Slot đầu ngày: `travel_minutes_from_prev=0`, `travel_status="verified"`.
- **validate_draft**: `ItineraryValidator(restrictions=<list từ restrictions.yaml của destination>, weather_forecasts=<chỉ ngày available>, destination_registry=DestinationRegistry())`. `best` = bản có ít violation `error` nhất (hòa → bản mới hơn). Feedback vòng sau = `f"{v.rule} {v.slot_ref}: {v.message}"` cho violation `error`. Kết thúc: trả `best`.

- [ ] **Step 1: Viết test thất bại** (`AgentRuntime` giả với model trả draft cố định theo lượt, tool giả):

```python
async def test_valid_first_draft_finishes_in_one_round(self):
    result = await agent.plan(profile_da_lat_3_days, trip_id=TRIP_ID)
    self.assertEqual(result.planner_rounds, 1)
    self.assertEqual(len(result.itinerary.days), 3)
    self.assertEqual(result.itinerary.days[0].slots[0].opening_hours, "Mo-Su 07:30-17:00")  # từ dữ liệu, không từ model

async def test_invalid_draft_is_repaired_with_feedback(self):
    # lượt 1: slot chồng giờ; lượt 2: hợp lệ
    self.assertEqual(result.planner_rounds, 2)
    self.assertIn("slot_overlap", fake_model.messages[1][-1].content)

async def test_stops_after_four_rounds_and_returns_best(self):
    self.assertEqual(result.planner_rounds, 4)
    self.assertEqual(result.validation.status, "invalid")

async def test_unknown_or_foreign_poi_is_dropped_and_fed_back(self):
    ids = [s.poi_id for d in result.itinerary.days for s in d.slots]
    self.assertNotIn("nha-trang:poi:001", ids)

async def test_travel_tool_failure_marks_leg_unverified(self):
    slot = result.itinerary.days[0].slots[1]
    self.assertIsNone(slot.travel_minutes_from_prev); self.assertEqual(slot.travel_status, "unverified")

async def test_plan_marks_weather_unavailable_beyond_forecast_window(self):
    self.assertEqual(set(result.weather_status.values()), {"unavailable"})

async def test_children_make_cost_unverified(self):
    self.assertTrue(all(s.cost_vnd is None for d in result.itinerary.days for s in d.slots))

async def test_model_never_receives_coordinates(self):
    self.assertNotIn("11.9028", fake_model.all_content())
```

- [ ] **Step 2: Chạy, xác nhận thất bại** — `uv run --locked python -m unittest tests.test_planner_graph -v`.
- [ ] **Step 3: Cài đặt** các file theo Interfaces và quy tắc node ở trên.
- [ ] **Step 4: Chạy lại, xác nhận đạt** + lint/mypy.
- [ ] **Step 5: Checkpoint** — người dùng commit (`feat(planner): add itinerary planner graph`).

---

### Task 5: Lệnh `plan` trong graph `trip`

**Files:**
- Create: `apps/backend/src/agentic/workflows/trip/nodes/plan.py`
- Modify: `src/agentic/workflows/trip/contract.py`, `graph.py`, `src/agentic/state/trip.py`
- Test: `apps/backend/tests/test_trip_workflow_graph.py` (thêm case)

**Interfaces:**
- Consumes: `PlannerAgent`, `PlanningResult` (Task 4).
- Produces: `TripWorkflowDeps.planner_agent: PlannerAgent | None = None`; `TripWorkflowResult.planning: PlanningResult | None = None`; `TripWorkflowState["planning"]`; `create_plan_node(deps: TripWorkflowDeps) -> TripNode`. `_UNAVAILABLE_COMMANDS` còn `("narrate", "incident", "approval")`.

Quy tắc node: không có `planner_agent` → `ToolError("unavailable", "plan")`; `trip_state.profile is None` hoặc `profile.route != "plan"` → `ToolError("conflict", "plan")`; `ToolError` từ planner → `status="failed"` + error; thành công → `status="completed"`, `planning=result`. Node **không** ghi DB (service ghi).

- [ ] **Step 1: Viết test thất bại**: `test_plan_command_runs_planner`, `test_plan_requires_ready_profile` (route `ask_user` → `result.error.code == "conflict"`), `test_plan_without_planner_is_unavailable`. Cập nhật test cũ đang kỳ vọng `plan` trả `unavailable`.
- [ ] **Step 2: Chạy, xác nhận thất bại** — `uv run --locked python -m unittest tests.test_trip_workflow_graph tests.test_trip_workflow_service -v`.
- [ ] **Step 3: Cài đặt** (`TripWorkflow.run` trả thêm `planning=final.get("planning")`).
- [ ] **Step 4: Chạy lại, xác nhận đạt** + lint/mypy.
- [ ] **Step 5: Checkpoint** — người dùng commit.

---

### Task 6: API `POST /api/trips/{trip_id}/itinerary`

**Files:**
- Modify: `apps/backend/src/api/dtos/itinerary.py`, `src/modules/trip/trip_router.py`, `src/modules/trip/trip_dependency.py`
- Create: `apps/backend/src/modules/trip/trip_planning_service.py`
- Test: `apps/backend/tests/test_itinerary_api.py` (mới, theo pattern `tests/test_trip_profile_api_contract.py` + `auth_helpers.py`)

**Interfaces:**
- Consumes: `TripService.get_trip`, `TripService.update_trip_state(..., status="planned")`, `create_agent_runtime`, `create_planner_agent`, `create_trip_workflow`, `DatabaseTraceSink`.
- Produces:
  - `class CreateItineraryRequest(BaseModel)` (extra forbid): `expected_version: int = Field(ge=1, strict=True)`.
  - `class ItineraryResponse(BaseModel)` (extra forbid): `trip_id: UUID`, `run_id: UUID`, `destination_id: DestinationId`, `version: int`, `status: Literal["planned"]`, `validation_status: ValidationStatus`, `planner_rounds: int`, `weather_status: dict[date, Literal["available","unavailable"]]`, `itinerary: ItineraryDTO`, `validation: ValidationResult`.
  - `TripPlanningService(db: AsyncSession).create_itinerary(user_id: str, trip_id: UUID, body: CreateItineraryRequest) -> ItineraryResponse`.
  - Route: `POST /api/trips/{trip_id}/itinerary`, `status_code=200`, responses `401, 404, 409, 422, 503` với `ErrorEnvelope`.

Luồng service (theo đúng thứ tự, giống `TripProfileService.create`): đọc trip của owner (404 nếu không có) → `version != expected_version` → 409 `"Trip version conflict"` → parse `TripState`; profile không `plan` → 409 `"Trip profile is not ready for planning"` → `rollback()` trước khi gọi model → tạo runtime (thiếu cấu hình model → 503 `"Agent model is not configured"`) → chạy graph `trip` lệnh `plan` với trace đệm → lỗi `conflict` → 409, `invalid_data` → 422 `"Itinerary planning failed"`, còn lại → 503 → ghi `state_json.itinerary = {"run_id", "planner_rounds", "weather_status", "itinerary", "validation"}` + `status="planned"` bằng `update_trip_state(expected_version=...)` → ghi trace → commit → trả response. Trace vẫn được ghi khi lỗi.

- [ ] **Step 1: Viết test thất bại** (planner giả qua patch `create_planner_agent`):

```python
async def test_itinerary_success_persists_and_marks_planned(self):
    r = await client.post(f"/api/trips/{trip_id}/itinerary", json={"expected_version": 2}, headers=auth_a)
    self.assertEqual(r.status_code, 200)
    self.assertEqual(r.json()["status"], "planned"); self.assertEqual(r.json()["version"], 3)
    self.assertNotIn("user_id", r.text)
async def test_itinerary_requires_ready_profile(self):     # route ask_user → 409, version giữ nguyên
async def test_itinerary_stale_version_conflict(self):     # expected_version cũ → 409
async def test_itinerary_other_user_gets_404(self):        # user B → 404
async def test_itinerary_model_not_configured_is_503(self)
async def test_itinerary_error_uses_envelope(self):        # body có path, timestamp, detail
```

- [ ] **Step 2: Chạy, xác nhận thất bại** — `uv run --locked python -m unittest tests.test_itinerary_api -v`.
- [ ] **Step 3: Cài đặt** service, DTO, route.
- [ ] **Step 4: Chạy lại, xác nhận đạt** + lint/mypy + `cd apps/mobile && bun run api:generate && bun run api:check-generated`.
- [ ] **Step 5: Checkpoint** — người dùng commit (`feat(api): add itinerary planning endpoint`).

---

### Task 7: Mobile API client và timeout 10 phút

**Files:**
- Modify: `apps/mobile/src/config/environment.ts`, `src/api/client/tourGuideApi.ts`, `src/features/auth/AuthContext.tsx`
- Test: `apps/mobile/tests/tourGuideApi.test.ts`

**Interfaces:**
- Produces:
  - `export const AGENT_REQUEST_TIMEOUT_MS = 600_000;` trong `environment.ts`.
  - Type xuất từ `tourGuideApi.ts`: `DestinationCatalog`, `CreateTripProfileRequest`, `UpdateTripProfileRequest`, `TripProfileResponse`, `ItineraryResponse` (đều từ `components["schemas"]`).
  - `TourGuideApi` thêm: `getDestinations(): Promise<DestinationCatalog>`, `createTripProfile(body): Promise<TripProfileResponse>`, `updateTripProfile(tripId: string, body): Promise<TripProfileResponse>`, `createItinerary(tripId: string, expectedVersion: number): Promise<ItineraryResponse>`.
  - `createTourGuideApi` tạo thêm một transport với `timeoutMs: options.agentTimeoutMs ?? AGENT_REQUEST_TIMEOUT_MS` (cùng `getAccessToken`/`refreshAccessToken`) cho ba hàm trip; `HttpClientOptions.agentTimeoutMs?: number`.
  - `AuthContextValue.api: TourGuideApi` (instance đã gắn token và refresh).

- [ ] **Step 1: Viết test thất bại**: `createItinerary posts expected_version to the trip itinerary path`; `agent calls use the long timeout while auth calls keep 10 seconds` (fake timers: request trip chưa bị abort sau 11 giây; request login bị abort → `ApiClientError` kind `unavailable`); `maps 409 from createItinerary to conflict`.
- [ ] **Step 2: Chạy, xác nhận thất bại** — `cd apps/mobile && bun run test -- tests/tourGuideApi.test.ts`.
- [ ] **Step 3: Cài đặt.**
- [ ] **Step 4: Chạy lại, xác nhận đạt** + `bun run lint && bun run typecheck`.
- [ ] **Step 5: Checkpoint** — người dùng commit.

---

### Task 8: Wizard gọi intake thật (TRIP-01 → TRIP-04)

**Files:**
- Modify: `apps/mobile/src/features/trip/TripDraftContext.tsx`, `TripBasicScreen.tsx`, `TripPreferencesScreen.tsx`, `TripSuggestionsScreen.tsx`, `TripProfileSummaryScreen.tsx`
- Create: `apps/mobile/src/features/trip/tripRequest.ts`
- Delete: `src/features/trip/profilePreview.ts`, `tests/profilePreview.test.ts`
- Test: `apps/mobile/tests/tripRequest.test.ts`, `tests/TripWizardFlow.test.tsx` (mới)

**Interfaces:**
- Consumes: `useAuth().api` (Task 7).
- Produces:
  - `TripDraft` bỏ `suggestionSelections`, `additionalAnswer`; thêm `childAges: (number | null)[]` (độ dài luôn bằng `children`), `trip: TripProfileResponse | null`, `itinerary: ItineraryResponse | null`.
  - `buildCreateTripRequest(draft: TripDraft): CreateTripProfileRequest` trong `tripRequest.ts`.
  - `TRANSPORT_OPTIONS: { label: string; value: TransportMode }[]` = Xe máy→`motorbike`, Xe ô tô / Taxi→`car`, Xe khách→`bus`, Đi bộ→`walking`.

Quy tắc dựng request: `destination_id` = điểm đến đã chọn; `language: "vi"`; `profile_input` = ngày (DD/MM/YYYY → ISO), `travelers: {adults, children: childAges}`, `interests`, `pace`, `transport`. `request_text` ghép các dòng có nội dung, mỗi dòng có nhãn: `Ngân sách: …`, `Sở thích khác: …` (customInterests nối bằng dấu phẩy), `Ghi chú: …`; không có dòng nào → bỏ `request_text`. Không còn tự parse ngân sách ở client.

Hành vi màn hình:
- **TRIP-01:** mỗi trẻ em có ô tuổi (0–17); nút "Tiếp theo" disabled khi còn tuổi trống hoặc ngoài khoảng.
- **TRIP-02:** nút "Tiếp tục: AI hỗ trợ" gọi `createTripProfile`, hiện loading, lưu `trip` vào draft; `clarifying` → TRIP-03; `ready_for_plan` → TRIP-04; `unsupported` → TRIP-04 hiện thông báo không hỗ trợ; lỗi → hiện `ApiClientError.message` + nút thử lại, giữ nguyên dữ liệu đã nhập.
- **TRIP-03:** hiển thị từng câu trong `trip.clarification_questions`, một ô trả lời chung; "Gửi câu trả lời" gọi `updateTripProfile(trip_id, {destination_id: trip.destination_id ?? null, expected_version: trip.version, request_text: answer})`; còn `clarifying` → ở lại với câu hỏi mới và ô trống; `ready_for_plan` → TRIP-04; `409` → báo "Hồ sơ đã thay đổi, vui lòng tạo lại". Bỏ nút "Bỏ qua lúc này" và các thẻ gợi ý cứng.
- **TRIP-04:** hiển thị từ `trip.profile` (server), giá trị `null` → "Chưa xác minh"; nút "Tạo lịch trình với AI" chỉ bật khi `trip.status === "ready_for_plan"`.

- [ ] **Step 1: Viết test thất bại**

```ts
it("builds structured input and labelled free text", () => {
  const req = buildCreateTripRequest({ ...draft, budgetDescription: "8 triệu", specialNotes: "", customInterests: ["chụp ảnh film"] });
  expect(req.profile_input?.start_date).toBe("2026-12-20");
  expect(req.request_text).toBe("Ngân sách: 8 triệu\nSở thích khác: chụp ảnh film");
});
it("omits request_text when every free field is empty", () => { /* req.request_text undefined */ });
it("blocks continue until every child age is entered", () => { /* TripBasic, children=1, tuổi trống → disabled */ });
it("shows server clarification questions and patches the answer", async () => {
  // api giả: create → clarifying ["Tổng ngân sách dự kiến là bao nhiêu VND?"], update → ready_for_plan
  // nhập "5 triệu", bấm "Gửi câu trả lời" → updateTripProfile gọi với expected_version của trip, điều hướng TripProfileSummary
});
it("keeps the form and shows retry when intake is unavailable", async () => { /* create reject ApiClientError("unavailable") */ });
```

- [ ] **Step 2: Chạy, xác nhận thất bại** — `bun run test -- tests/tripRequest.test.ts tests/TripWizardFlow.test.tsx`.
- [ ] **Step 3: Cài đặt.**
- [ ] **Step 4: Chạy lại, xác nhận đạt** + `bun run lint && bun run typecheck && bun run test`.
- [ ] **Step 5: Checkpoint** — người dùng commit (`feat(mobile): wire trip wizard to intake API`).

---

### Task 9: Lập lịch thật và màn JSON

**Files:**
- Modify: `apps/mobile/src/features/trip/PlanGeneratingScreen.tsx`, `App.tsx`, `src/navigation/types.ts`, `src/features/trip/CreateTripScreen.tsx` (chỉ phần nhận catalog)
- Create: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx` (+ `.styles.ts`)
- Delete: `ItineraryPlaceholderScreen.tsx`, `ItineraryPlaceholderScreen.styles.ts`
- Test: `apps/mobile/tests/PlanGenerating.test.tsx` (mới), `tests/CreateTripScreen.test.tsx` (giữ đạt)

**Interfaces:**
- Consumes: `api.createItinerary`, `api.getDestinations`, `TripDraft.trip/itinerary`.
- Produces: route `ItineraryResult: undefined` thay `Itinerary`.

Hành vi:
- **PlanGenerating:** khi mount gọi `createItinerary(trip.trip_id, trip.version)` đúng một lần; bỏ thanh % giả, hiện spinner + đồng hồ "Đã chờ m:ss" + câu "Có thể mất vài phút"; thành công → lưu `itinerary`, `replace("ItineraryResult")`; lỗi → thông báo theo kind (`conflict`: "Hồ sơ đã thay đổi hoặc chưa sẵn sàng"; `unavailable`: "Dịch vụ AI tạm thời không khả dụng") + nút thử lại (thử lại dùng version mới nhất nếu đã có) + "Quay lại hồ sơ". Nút "Hủy" chỉ quay lại (request vẫn chạy ở server; ghi chú trong UI không cần).
- **ItineraryResult:** tiêu đề "Lịch trình (bản thô)", dòng tóm tắt `validation_status` + `planner_rounds`, `ScrollView` chứa `<Text selectable>` với `JSON.stringify(itinerary, null, 2)`, font monospace.
- **App/CreateTrip:** `TripNavigator` gọi `api.getDestinations()` và truyền `catalog`/`catalogState` (`loading`/`unavailable`/`ready`/`empty`) + `onRetryCatalog`; giữ `mockCatalog` cho test.

- [ ] **Step 1: Viết test thất bại**: `calls createItinerary once with the trip version and shows JSON result`; `shows conflict message and retry on 409`; `does not show fake percentage progress`.
- [ ] **Step 2: Chạy, xác nhận thất bại** — `bun run test -- tests/PlanGenerating.test.tsx`.
- [ ] **Step 3: Cài đặt.**
- [ ] **Step 4: Chạy lại, xác nhận đạt** + `bun run lint && bun run typecheck && bun run test`.
- [ ] **Step 5: Checkpoint** — người dùng commit.

---

### Task 10: Tài liệu, CI và kiểm thử thủ công đầu–cuối

**Files:**
- Modify: `docs/product/decisions.md` (thêm mục `## D-21 — Wizard intake có cấu trúc và planner đồng bộ cho luồng chính`), `docs/design/contracts.md` (đoạn UC-01 dòng 78 + đoạn UC-02 mới), `docs/design/application-api-matrix.md` (dòng itinerary: path thật, "đã đăng ký"), `docs/use-cases/UC-02-itinerary.md` (nhắc endpoint), `docs/design/interface.md` (TRIP-03 = câu hỏi bổ sung của UC-01), `scripts/run-ci.sh` + D-12 trong `decisions.md` + `docs/product/spec.md` (thêm `tests.test_trip_profile_structured_input tests.test_agentic_travel_time tests.test_planner_graph tests.test_itinerary_api` vào danh sách unittest), `apps/backend/README.md` (biến `OPENROUTESERVICE_API_KEY`, hành vi khi thiếu).
- Ghi chú tiến độ vào `docs/plans/P1.Boostrap/03-application-api-va-langgraph.md` và `docs/plans/P2.MoRongNangLuc/01-du-lieu-va-uc02.md`: chỉ tick mục đã kiểm code thật, ghi rõ phần còn thiếu (streaming progress, `get_poi`/`get_opening_hours`/`check_restricted_area`, eval UC-02, bản đồ).

D-21 phải ghi: 10 quyết định ở đầu file này; lý do (đồng bộ FE/BE, hoàn thành luồng chính); hệ quả (TRIP-03 không còn gợi ý POI; endpoint đồng bộ có thể chạy lâu; giờ/giá thiếu vẫn `unverified`).

- [ ] **Step 1: Cập nhật tài liệu** như trên.
- [ ] **Step 2: Chạy CI đầy đủ** — `./scripts/check-secrets.sh && ./scripts/run-ci.sh` → PASS.
- [ ] **Step 3: Kiểm thử thủ công** (`./scripts/run-dev.sh`, `apps/backend/.env` có `AGENT_*` và `OPENROUTESERVICE_API_KEY` do người dùng tự điền):
  1. Đăng ký/đăng nhập → chọn Đà Lạt → ngày trong 15 ngày tới, 2 người lớn, xe máy → TRIP-02 để trống ngân sách → kỳ vọng TRIP-03 hỏi ngân sách.
  2. Trả lời "5 triệu" → TRIP-04 hiển thị ngân sách 5.000.000, nút tạo lịch bật.
  3. Tạo lịch → màn JSON có đủ số ngày, `travel_status="verified"` ở các chặng (có key), `weather_status` có `available`.
  4. Lặp lại với Nha Trang, ngày cách hôm nay 30 ngày, 1 trẻ 6 tuổi → `weather_status` toàn `unavailable`, `cost_vnd` đều `null`, vẫn có lịch.
  5. Tạm xóa `OPENROUTESERVICE_API_KEY`, khởi động lại BE, tạo lịch → các chặng `unverified`, vẫn 200.
  6. Kiểm `trace_events` của run: không có prompt, tọa độ, key.
- [ ] **Step 4: Checkpoint** — người dùng commit (`docs: record D-21 main flow decisions`).

---

## Ngoài phạm vi (không làm trong kế hoạch này)

- Màn chi tiết lịch trình, bản đồ, attribution OSM (PS2.1.5).
- Streaming progress event tách khỏi final response (PS2.1.4/2.1.6).
- `GET /api/trips/{id}` trả profile/itinerary để khôi phục sau khi tắt app.
- Bổ sung giờ mở cửa/giá có nguồn cho POI (việc của luồng dữ liệu, PS2.1.1).
- Tool `get_poi`, `get_opening_hours`, `check_restricted_area`; reviewer UC-06; memory UC-07.
- Vô hiệu hóa itinerary khi profile bị sửa sau khi đã `planned`.
- Eval UC-02 (PS2.1.7).
