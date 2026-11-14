# Data, RAG, Trip Lifecycle, and UC-04 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Đưa dữ liệu POI/corpus mới vào sản phẩm, bổ sung hỏi lại hồ sơ có cấu trúc, hoàn thiện vòng đời lưu/chỉnh lịch trình và toàn bộ UC-04 về sự cố–điều chỉnh lịch trình, không triển khai booking.

**Architecture:** Triển khai bốn feature dọc theo thứ tự phụ thuộc: Data/RAG v2 → hồ sơ và xác nhận lịch → chỉnh lịch → UC-04. Trong từng feature, backend contract được chốt trước, ngay sau đó generated client và UI hiện có được cập nhật; feature chỉ hoàn thành khi cả hai phía cùng qua test. Tái dùng JSONB/OCC, validator, planner/reviewer, checkpoint, compaction và design system hiện tại; không tạo schema database hoặc ứng dụng mới.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy async, LangGraph/LangChain, Qdrant Cloud, Gemini Embedding 2 (768 chiều), Expo/React Native/TypeScript, Bun 1.3.14, Jest.

**Spec:** `docs/superpowers/specs/2026-11-14-data-rag-trip-uc04-design.md`

## Global Constraints

- Thực hiện từng feature theo thứ tự trong plan; không chuyển feature khi backend, generated client, mobile UI và test của feature hiện tại chưa cùng đạt.
- Giữ thay đổi nhỏ nhất: không thêm dependency, service, repository/domain layer, bảng hoặc migration mới; nếu JSONB/OCC hiện tại không đủ thì dừng và cập nhật design/decision trước.
- Booking, hold, approval, confirm/cancel booking và màn hình booking hoàn toàn ngoài phạm vi; state cũ có booking xác nhận vẫn là bất biến.
- Chỉ hỗ trợ `da-lat` và `nha-trang` qua `DestinationRegistry`; không hard-code nhánh thành phố trong service/workflow/UI.
- `user_id` chỉ lấy từ JWT `sub`; mọi read/write bắt buộc lọc owner và `destination_id`; request edit/incident không nhận owner hoặc destination.
- Không bịa giá, giờ mở cửa, route, warning hoặc nguồn. Thiếu dữ kiện trả `null` với `unverified`/`unavailable`; ảnh có license `null` không được trả URL như ảnh đã xác minh.
- Chốt `data_version: "2026.11.14"`; manifest không có `generated_at`; hai travel matrix dùng cùng một UTC `generated_at` mới nhưng không sửa `calculated_at` của từng route.
- Qdrant mới là `narration_uc03_v2`, `collection_version="v2"`, cosine 768 chiều; giữ nguyên v1 để rollback và chỉ chuyển runtime sau smoke pass.
- Planner lưu draft; chỉ endpoint confirm có OCC mới chuyển trip sang `planned`.
- Câu hỏi làm rõ tối đa ba câu/lượt; `child_heights_cm` nhận 30–250 cm hoặc `null`, không mặc định 0; chỉ hỏi chiều cao khi POI được chọn có rule giá đã duyệt cần dữ kiện này.
- Mobile chỉ dùng generated OpenAPI client, Bun 1.3.14 và component/theme hiện có (`tokens`, `AppScreen`, `AppButton`, `AsyncState`, `FormControls`, `BottomNavigator`); không tạo palette hoặc navigation shell mới.
- Mọi API error giữ envelope `{path, timestamp, detail}`. Mọi write state dùng `expected_version`; `409` yêu cầu reload, không tự replay.
- Unit test không gọi cloud. Live Qdrant/Gemini chỉ chạy ở bước rollout có `.env`; không in URL, key, vector hoặc dữ liệu riêng tư.

## Review Focus

- State cũ không có `child_heights_cm` vẫn phải đọc được và không tự phát sinh chiều cao; Task 3 có regression test.
- Câu trả lời dùng `question_id` từ version cũ hoặc của trip khác phải bị từ chối, giữ nguyên profile; Task 3 có stale/cross-trip test.
- Source hoặc ảnh có `license: null` không được biến thành ảnh verified/public URL; Task 1 có API regression test.
- Upload Qdrant dở dang hoặc sai count không được làm runtime tự chuyển sang v2; Task 2 có fake-client test và rollout gate.
- Hai request accept cùng `expected_version` chỉ một request đổi itinerary; model/tool lỗi giữ nguyên itinerary đã xác nhận; Task 9 có concurrency và rollback test.

---

## File Map

### Feature 1 — Data + RAG v2

- Modify `data/destinations/{da-lat,nha-trang}/pois.yaml`: thêm rule giá máy đọc được chỉ nơi nguồn đã ghi rõ ngưỡng; giữ nguyên dữ kiện người dùng vừa cập nhật.
- Modify `data/destinations/{da-lat,nha-trang}/manifest.yaml` và `travel_matrix.json`: đồng bộ version/timestamp.
- Modify `apps/backend/src/api/dtos/destination.py`, `src/services/destination_registry.py`, `src/api/routes/destinations.py`: schema POI mới và output đã kiểm license.
- Modify `apps/backend/src/agentic/tools/shared/poi_catalog.py`, `search_poi/*`, `planning/nodes/enrich_slots.py`: tiêu thụ catalog mới mà không ép một bảng giá nhiều mức thành giá đơn.
- Create `apps/backend/src/services/poi_pricing.py`: quote giá xác định từ traveler/rule đã duyệt.
- Modify `apps/backend/src/core/setting.py`, `.env.example`, `src/modules/narration/narration_dependency.py`, `src/agentic/tools/retrieve_knowledge/tool.py`: collection có cấu hình.
- Create `apps/backend/scripts/upload_corpus_qdrant.py`: validate/create/index/upsert/count collection v2.
- Modify `apps/mobile/src/components/trip/TripSuggestionCard.tsx` và itinerary POI rendering: hiển thị giá/ảnh đúng trạng thái.

### Feature 2 — Hồ sơ → draft → xác nhận/lưu → mở lại

- Modify `apps/backend/src/api/dtos/trip_profile.py`, `trip_profile_request.py`, `trip_profile_response.py`, `trip_state.py`: traveler height, selected POIs, structured question/answer.
- Modify `apps/backend/src/agentic/workflows/intake/contract.py`, `nodes/validate_profile.py`, `src/modules/trip_profile/*`: phát hành, lưu và áp câu trả lời có cấu trúc.
- Modify `apps/backend/src/modules/trip/trip_dto.py`, `trip_service.py`, `trip_planning_service.py`, `trip_router.py`: draft/confirm/reopen.
- Modify `apps/mobile/src/features/trip/TripDraftContext.tsx`, `TripSuggestionsScreen.tsx`, `TripProfileSummaryScreen.tsx`, `ItineraryResultScreen.tsx`, `PlansListScreen.tsx`: UI hỏi lại và xác nhận lịch.

### Feature 3 — Chỉnh lịch và tối ưu lại

- Modify `apps/backend/src/modules/trip/trip_dto.py`, `trip_service.py`, `trip_planning_service.py`, `trip_router.py`: note/replace/reschedule/replan.
- Create `apps/mobile/src/features/trip/ItineraryEditScreen.tsx` và `.styles.ts`; modify navigation/result screen/client.

### Feature 4 — UC-04

- Replace placeholder `apps/backend/src/agentic/state/incident.py`; create `apps/backend/src/agentic/workflows/incident/{contract.py,graph.py}` và focused nodes.
- Modify trip graph/state/DTO/service/router cho completed slots, incident, pending decision, resume, status, alerts và summary.
- Create `apps/mobile/src/features/trip/IncidentReportScreen.tsx`, `IncidentDecisionScreen.tsx` và styles; modify result/navigation/client.
- Add `evals/fixtures/uc04-*.json`, update redacted trace/docs/checklist only from passing evidence.

---

## Feature 1 — Data and RAG v2

### Task 1: Validate and expose the new POI contract end to end

**Files:**

- Modify: `data/destinations/da-lat/pois.yaml`
- Modify: `data/destinations/nha-trang/pois.yaml`
- Modify: `data/destinations/da-lat/manifest.yaml`
- Modify: `data/destinations/nha-trang/manifest.yaml`
- Modify: `data/destinations/da-lat/travel_matrix.json`
- Modify: `data/destinations/nha-trang/travel_matrix.json`
- Modify: `apps/backend/src/api/dtos/destination.py`
- Modify: `apps/backend/src/services/destination_registry.py`
- Modify: `apps/backend/src/api/routes/destinations.py`
- Modify: `apps/backend/src/agentic/tools/shared/poi_catalog.py`
- Modify: `apps/backend/src/agentic/tools/search_poi/contract.py`
- Modify: `apps/backend/src/agentic/tools/search_poi/tool.py`
- Modify: `apps/backend/src/agentic/workflows/planning/nodes/enrich_slots.py`
- Create: `apps/backend/src/services/poi_pricing.py`
- Modify: `apps/mobile/src/components/trip/TripSuggestionCard.tsx`
- Test: `apps/backend/tests/test_destination_pois_api.py`
- Test: `apps/backend/tests/test_rag_preparation.py`
- Create: `apps/backend/tests/test_poi_pricing.py`
- Modify: `apps/backend/tests/test_agentic_harness_graph.py`
- Test: `apps/mobile/tests/TripSuggestions.test.tsx`

**Interfaces:**

- Consumes: new YAML keys `source_urls[]`, `ticket_prices[]`, `images[]`, `price_range_vnd?`, `visit_duration_range_minutes?`.
- Produces: `DestinationPoiSource`, `DestinationTicketPriceRule`, `DestinationPoiImage`, expanded `DestinationPoiSummary`; `quote_ticket_price(poi: DestinationPoiSummary, travelers: Travelers) -> PoiPriceQuote` where quote is `verified | unverified | needs_clarification` and never substitutes zero for missing data.

**Acceptance Criteria:**

- Both destination registries load all POIs; every `source_id` referenced by prices/images exists and belongs to the same destination.
- Explicit height labels are encoded as `min_height_cm`/`max_height_cm_exclusive`; ambiguous labels remain unstructured and cannot produce a verified quote.
- An image whose source has `license: null` is returned as unavailable/unverified with `image_url=null`; verified licensed primary images remain usable.
- Backend and mobile show multiple/ranged prices without collapsing them into a fabricated single price.
- Both manifests and matrices use `2026.11.14`; both matrices share one new UTC `generated_at`; route-level `calculated_at` is unchanged.

- [ ] **Step 1: Write failing POI, license, pricing and mobile rendering tests**

  Add tests named `test_registry_accepts_new_poi_shape`, `test_null_license_image_url_is_not_exposed`, `test_height_tier_quote_requests_missing_child_height`, `test_height_tier_quote_uses_matching_rule`, and `renders_unverified_price_without_zero`.
- [ ] **Step 2: Run the focused tests and verify the current schema fails**

  Run: `cd apps/backend && uv run --locked python -m unittest tests.test_destination_pois_api tests.test_poi_pricing tests.test_rag_preparation -v`

  Run: `cd apps/mobile && bun run test -- TripSuggestions.test.tsx`

  Expected: FAIL because the old DTO requires `source_url/license/ticket_price_vnd` and no pricing service exists.
- [ ] **Step 3: Add typed POI source/price/image DTOs and strict registry cross-reference validation**

  Keep the public catalog backward-safe only where the value is truthful; do not synthesize a flat price from a multi-tier table. Add structured height fields only to rules whose current label/source states the threshold explicitly.
- [ ] **Step 4: Implement `quote_ticket_price` and adapt POI tools/planner enrichment**

  The service must sum only rules it can select deterministically. Return `needs_clarification` with traveler indexes for missing child heights; return `unverified` when a rule is not `verified` with an approved source (D-23) or cannot be selected unambiguously.
- [ ] **Step 5: Update source-safe catalog/mobile rendering and regenerate API types**

  Run: `cd apps/mobile && bun run api:generate && bun run api:check-generated`
- [ ] **Step 6: Set data versions and one matrix generation timestamp, then run all data and harness gates**

  Run: `uv run --locked --directory apps/backend python -B -m scripts.prepare_corpus`

  Run: `apps/backend/.venv/bin/python scripts/validate_sources.py`

  Run: `cd apps/backend && uv run --locked python -m unittest tests.test_agentic_harness_graph -v && uv run python scripts/smoke_harness.py --destination da-lat && uv run python scripts/smoke_harness.py --destination nha-trang`

  Run the focused tests from Step 2. Expected: source validator prints `VALID`, corpus reports 705 chunks, all tests PASS.
- [ ] **Step 7: Commit the complete data/API/mobile slice**

  ```bash
  git add data apps/backend/src/api/dtos/destination.py apps/backend/src/services/destination_registry.py apps/backend/src/services/poi_pricing.py apps/backend/src/api/routes/destinations.py apps/backend/src/agentic/tools apps/backend/src/agentic/workflows/planning/nodes/enrich_slots.py apps/backend/tests/test_destination_pois_api.py apps/backend/tests/test_poi_pricing.py apps/backend/tests/test_rag_preparation.py apps/mobile/openapi.json apps/mobile/src/api/generated/schema.ts apps/mobile/src/components/trip/TripSuggestionCard.tsx apps/mobile/tests/TripSuggestions.test.tsx
  git commit -m "feat: support versioned destination POI data"
  ```

### Task 2: Build, upload and switch to Qdrant collection v2 safely

**Files:**

- Modify: `apps/backend/src/core/setting.py`
- Modify: `apps/backend/.env.example`
- Modify: `apps/backend/src/modules/narration/narration_dependency.py`
- Modify: `apps/backend/src/agentic/tools/retrieve_knowledge/tool.py`
- Modify: `apps/backend/scripts/prepare_corpus.py`
- Create: `apps/backend/scripts/upload_corpus_qdrant.py`
- Modify: `apps/backend/scripts/retrieve_knowledge.py`
- Create: `apps/backend/tests/test_qdrant_upload.py`
- Test: `apps/backend/tests/test_agentic_tools.py`
- Test: `apps/backend/tests/test_rag_preparation.py`

**Interfaces:**

- Consumes: complete JSONL records from `prepare_corpus.py --embed --output <path>`.
- Produces: settings `qdrant_collection_name: str` and `qdrant_collection_version: str`; `load_embedding_records(path: Path) -> list[EmbeddingRecord]`; `upload_collection(client, records, name, version) -> UploadReport`.

**Acceptance Criteria:**

- The uploader validates every point/vector/payload before the first remote write, creates cosine/768 collection and indexes `destination_id`, `poi_id`, `lang`, `doc_id`.
- Upsert IDs are deterministic; re-running is idempotent; reported point count and per-destination distribution must equal input before success.
- Runtime reads collection name/version from settings. A failed/partial upload does not change runtime configuration and v1 is never deleted.

- [ ] **Step 1: Write fake-Qdrant tests for validation, indexes, idempotency, count mismatch and runtime injection**
- [ ] **Step 2: Run focused tests; verify failures for missing CLI/settings**

  Run: `cd apps/backend && uv run --locked python -m unittest tests.test_qdrant_upload tests.test_agentic_tools tests.test_rag_preparation -v`
- [ ] **Step 3: Implement settings and uploader with no secret/output leakage**

  Add names only to `.env.example`: `QDRANT_COLLECTION_NAME=` and `QDRANT_COLLECTION_VERSION=`. Defaults remain v1 until live validation explicitly passes.
- [ ] **Step 4: Make prepare/retrieve/runtime carry and validate `collection_version`**
- [ ] **Step 5: Run offline tests, format, lint and types**

  Run: `cd apps/backend && uv run --locked ruff format --check . && uv run --locked ruff check . && uv run --locked mypy --explicit-package-bases src`

  Expected: all commands exit 0.
- [ ] **Step 6: Execute the live rollout gate using configured `.env`**

  Run: `cd apps/backend && uv run --locked python scripts/prepare_corpus.py --embed --output /tmp/tour-guide-rag-v2.jsonl`

  Run: `cd apps/backend && uv run --locked python scripts/upload_corpus_qdrant.py --input /tmp/tour-guide-rag-v2.jsonl --collection narration_uc03_v2 --version v2`

  Run smoke retrieval for one Vietnamese and one English query in each destination. Expected: correct destination filter, source/license/span present, collection version v2, no cross-destination hit. Only then set local runtime variables to v2 and rerun narration smoke; do not commit `.env`.
- [ ] **Step 7: Commit the RAG v2 capability**

  ```bash
  git add apps/backend/.env.example apps/backend/src/core/setting.py apps/backend/src/modules/narration/narration_dependency.py apps/backend/src/agentic/tools/retrieve_knowledge apps/backend/scripts/prepare_corpus.py apps/backend/scripts/upload_corpus_qdrant.py apps/backend/scripts/retrieve_knowledge.py apps/backend/tests/test_qdrant_upload.py apps/backend/tests/test_agentic_tools.py apps/backend/tests/test_rag_preparation.py
  git commit -m "feat: deploy versioned Qdrant corpus"
  ```

**Feature 1 gate:** Re-run Task 1–2 focused tests plus `bun run lint`, `bun run typecheck`, `bun run api:check-generated`; record live collection counts without credentials. Do not start Feature 2 if registry, upload, retrieval or mobile catalog rendering is red.

---

## Feature 2 — Structured clarification, draft planning, confirmation and reopen

### Task 3: Add structured clarification and deterministic traveler pricing to the profile API

**Files:**

- Modify: `apps/backend/src/api/dtos/trip_profile.py`
- Modify: `apps/backend/src/api/dtos/trip_profile_request.py`
- Modify: `apps/backend/src/api/dtos/trip_profile_response.py`
- Modify: `apps/backend/src/api/dtos/trip_state.py`
- Modify: `apps/backend/src/agentic/workflows/intake/contract.py`
- Modify: `apps/backend/src/agentic/workflows/intake/nodes/validate_profile.py`
- Modify: `apps/backend/src/modules/trip_profile/trip_profile_service.py`
- Modify: `apps/backend/src/modules/trip_profile/trip_suggestions_service.py`
- Test: `apps/backend/tests/test_trip_profile_dtos.py`
- Test: `apps/backend/tests/test_trip_profile_workflow.py`
- Test: `apps/backend/tests/test_trip_profile_api_contract.py`
- Test: `apps/backend/tests/test_trip_profile_structured_input.py`
- Test: `apps/backend/tests/test_trip_suggestions_api.py`
- Test: `apps/backend/tests/test_trip_state_dto.py`

**Interfaces:**

- Produces `ClarificationQuestion {question_id, field, prompt, answer_type, required, traveler_index?, min_value?, max_value?}` and `ClarificationAnswer {question_id, value}`.
- Extends `Travelers.child_heights_cm: list[int | None] = []`, `TripProfile.preferred_poi_ids: list[str] = []`, and `UpdateTripProfileRequest.clarification_answers/selected_poi_ids`.
- Produces `apply_clarification_answers(profile, issued_questions, answers) -> TripProfile` and `build_clarification_questions(profile, registry) -> tuple[ClarificationQuestion, ...]`.

**Acceptance Criteria:**

- Existing required-field clarifications remain capped at three. Selected POI IDs are validated against the trip destination.
- Selecting a POI with a verified height rule creates one numeric question per missing child height (up to the cap), bound by `traveler_index`, 30 and 250.
- An issued answer updates only its allowlisted field. Unknown, duplicate, stale or cross-trip question IDs fail without changing state.
- Old JSON lacking `child_heights_cm`, `preferred_poi_ids` or structured questions parses with empty defaults and does not invent data.

- [ ] **Step 1: Write DTO/policy/API regression tests, including all Review Focus cases owned by this task**

  Pin these assertions: legacy state parses; height is asked only after selecting a height-priced POI; answers map to the correct child; `expected_version` and issued question ID are both required; destination mismatch and unknown POI fail.
- [ ] **Step 2: Run tests and verify failures against string-only questions**

  Run: `cd apps/backend && uv run --locked python -m unittest tests.test_trip_profile_dtos tests.test_trip_profile_workflow tests.test_trip_profile_api_contract tests.test_trip_profile_structured_input tests.test_trip_suggestions_api tests.test_trip_state_dto -v`
- [ ] **Step 3: Implement backward-compatible traveler/profile fields and structured question DTOs**
- [ ] **Step 4: Implement deterministic question policy and allowlisted answer merge**

  Keep the existing intake model for free-text destination/date/traveler/budget answers. Apply numeric child height directly by `question_id`; never ask the model to choose a state path.
- [ ] **Step 5: Persist questions and selected POIs atomically with existing OCC**
- [ ] **Step 6: Run focused tests, format/lint/type checks**
- [ ] **Step 7: Commit backend clarification contract**

  ```bash
  git add apps/backend/src/api/dtos/trip_profile.py apps/backend/src/api/dtos/trip_profile_request.py apps/backend/src/api/dtos/trip_profile_response.py apps/backend/src/api/dtos/trip_state.py apps/backend/src/agentic/workflows/intake apps/backend/src/modules/trip_profile apps/backend/tests/test_trip_profile_dtos.py apps/backend/tests/test_trip_profile_workflow.py apps/backend/tests/test_trip_profile_api_contract.py apps/backend/tests/test_trip_profile_structured_input.py apps/backend/tests/test_trip_suggestions_api.py apps/backend/tests/test_trip_state_dto.py
  git commit -m "feat: ask structured trip profile questions"
  ```

### Task 4: Render one themed input per AI clarification on mobile

**Files:**

- Modify: `apps/mobile/openapi.json`
- Modify: `apps/mobile/src/api/generated/schema.ts`
- Modify: `apps/mobile/src/api/client/tourGuideApi.ts`
- Modify: `apps/mobile/src/features/trip/TripDraftContext.tsx`
- Modify: `apps/mobile/src/features/trip/TripSuggestionsScreen.tsx`
- Modify: `apps/mobile/src/features/trip/TripSuggestionsScreen.styles.ts`
- Modify: `apps/mobile/src/features/trip/TripProfileSummaryScreen.tsx`
- Test: `apps/mobile/tests/TripSuggestions.test.tsx`
- Test: `apps/mobile/tests/TripWizardFlow.test.tsx`
- Test: `apps/mobile/tests/TripIntake.test.tsx`
- Test: `apps/mobile/tests/tourGuideApi.test.ts`

**Interfaces:**

- Consumes Task 3 generated `ClarificationQuestion[]` and `clarification_answers` request.
- Produces `clarificationAnswers: Record<string, string>` in `TripDraft`; client wrapper sends current trip version and question IDs.

**Acceptance Criteria:**

- Each question appears beside its own input; height uses numeric keyboard and inline 30–250 validation.
- Submit is disabled until all required visible questions are valid. Network/503 keeps inputs; success clears only accepted IDs; 409 reloads trip/questions and does not replay.
- Existing optional POI selection sends `selected_poi_ids`, not a concatenated list of POI names.
- Screen uses existing tokens/components and preserves the current step/navigation shell.

- [ ] **Step 1: Regenerate OpenAPI and write failing component/client tests**

  Run: `cd apps/mobile && bun run api:generate`
- [ ] **Step 2: Run focused tests and verify the single-textarea UI fails them**

  Run: `cd apps/mobile && bun run test -- TripSuggestions.test.tsx TripWizardFlow.test.tsx TripIntake.test.tsx tourGuideApi.test.ts`
- [ ] **Step 3: Replace the shared clarification textarea with mapped themed inputs**

  Retain a separate optional free-text field only when `profile.route="plan"`; it is not a substitute for required structured answers.
- [ ] **Step 4: Update draft lifecycle, error handling and selected POI submission**
- [ ] **Step 5: Run focused tests, lint, types and contract drift check**

  Run: `cd apps/mobile && bun run test -- TripSuggestions.test.tsx TripWizardFlow.test.tsx TripIntake.test.tsx tourGuideApi.test.ts && bun run lint && bun run typecheck && bun run api:check-generated`
- [ ] **Step 6: Commit the clarification UI slice**

  ```bash
  git add apps/mobile/openapi.json apps/mobile/src/api apps/mobile/src/features/trip/TripDraftContext.tsx apps/mobile/src/features/trip/TripSuggestionsScreen.tsx apps/mobile/src/features/trip/TripSuggestionsScreen.styles.ts apps/mobile/src/features/trip/TripProfileSummaryScreen.tsx apps/mobile/tests
  git commit -m "feat: collect structured trip clarifications"
  ```

### Task 5: Persist planner drafts, confirm/save explicitly and reopen from backend

**Files:**

- Modify: `apps/backend/src/modules/trip/trip_dto.py`
- Modify: `apps/backend/src/modules/trip/trip_service.py`
- Modify: `apps/backend/src/modules/trip/trip_planning_service.py`
- Modify: `apps/backend/src/modules/trip/trip_router.py`
- Modify: `apps/mobile/src/api/client/tourGuideApi.ts`
- Modify: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx`
- Modify: `apps/mobile/src/features/trip/PlansListScreen.tsx`
- Modify: `apps/mobile/src/features/trip/TripDraftContext.tsx`
- Test: `apps/backend/tests/test_itinerary_api.py`
- Test: `apps/backend/tests/integration/test_itinerary_api.py`
- Test: `apps/mobile/tests/ItineraryResultScreen.test.tsx`
- Test: `apps/mobile/tests/PlansListScreen.test.tsx`

**Interfaces:**

- Produces `ConfirmItineraryRequest(expected_version: int)` and `TripResponse.itinerary_confirmation: "draft" | "confirmed" | null`.
- Produces `TripService.confirm_itinerary(trip_id, subject, expected_version) -> TripResponse` and `POST /api/trips/{trip_id}/itinerary/confirm`.

**Acceptance Criteria:**

- A valid planner run stores itinerary as draft and does not mark the trip `planned`.
- Confirm requires an existing non-invalid itinerary and current version, then atomically sets confirmed/planned and increments version.
- Cross-user/destination, stale and invalid requests do not mutate state.
- Mobile save action, list and reopen all hydrate the confirmed itinerary from backend after app state is cleared.

- [ ] **Step 1: Add failing backend and mobile tests for draft, confirm, stale, unauthorized and reopen**
- [ ] **Step 2: Run focused suites and verify planner currently auto-plans**
- [ ] **Step 3: Implement backend draft/confirm contract with existing `update_trip_state` CAS**
- [ ] **Step 4: Regenerate client and implement themed save/reopen UI**
- [ ] **Step 5: Run backend/mobile focused tests and integration test**

  Run: `cd apps/backend && uv run --locked python -m unittest tests.test_itinerary_api -v`

  Run: `cd apps/mobile && bun run api:generate && bun run test -- ItineraryResultScreen.test.tsx PlansListScreen.test.tsx && bun run test:integration`
- [ ] **Step 6: Commit the complete lifecycle slice**

  ```bash
  git add apps/backend/src/modules/trip apps/backend/tests/test_itinerary_api.py apps/backend/tests/integration/test_itinerary_api.py apps/mobile/openapi.json apps/mobile/src/api apps/mobile/src/features/trip apps/mobile/tests/ItineraryResultScreen.test.tsx apps/mobile/tests/PlansListScreen.test.tsx
  git commit -m "feat: confirm and reopen saved itineraries"
  ```

**Feature 2 gate:** Demonstrate profile → selected height-priced POI → one input per child → draft itinerary → confirm → clear mobile context → reopen. Run API generation/drift and focused backend/mobile suites before Feature 3.

---

## Feature 3 — Edit, validate/replan and view the current itinerary

### Task 6: Add OCC-safe itinerary edits and explicit replan APIs

**Files:**

- Modify: `apps/backend/src/modules/trip/trip_dto.py`
- Modify: `apps/backend/src/modules/trip/trip_service.py`
- Modify: `apps/backend/src/modules/trip/trip_planning_service.py`
- Modify: `apps/backend/src/modules/trip/trip_router.py`
- Create: `apps/backend/tests/test_itinerary_edit_api.py`
- Test: `apps/backend/tests/test_itinerary_validator.py`
- Test: `apps/backend/tests/integration/test_itinerary_api.py`

**Interfaces:**

- Produces discriminated `PatchItineraryRequest` variants `note`, `replace_poi`, `reschedule`; `PatchItineraryResponse {candidate, validation, applied, version}`.
- Produces `ReplanItineraryRequest {expected_version, instruction}` and `POST /api/trips/{trip_id}/itinerary/replan` returning a new draft.

**Acceptance Criteria:**

- Note edit performs no planner/reviewer call. POI/time edit runs deterministic validator before CAS apply.
- Invalid candidate is returned with findings but confirmed itinerary/version remain unchanged.
- Replan alone invokes planner/reviewers and returns to draft requiring confirmation.
- Completed slots, cross-destination POIs and stale versions are rejected; tool failure preserves current itinerary.

- [ ] **Step 1: Write failing service/API tests with spies for validator, planner and reviewer calls**
- [ ] **Step 2: Run `tests.test_itinerary_edit_api` and verify endpoints are absent**
- [ ] **Step 3: Add DTO union and deterministic patch service**
- [ ] **Step 4: Add explicit replan service/route using the existing bounded planning workflow**
- [ ] **Step 5: Run focused unit/integration tests, format/lint/types**
- [ ] **Step 6: Commit backend edit behavior**

  ```bash
  git add apps/backend/src/modules/trip apps/backend/tests/test_itinerary_edit_api.py apps/backend/tests/test_itinerary_validator.py apps/backend/tests/integration/test_itinerary_api.py
  git commit -m "feat: edit and replan saved itineraries"
  ```

### Task 7: Add a themed itinerary edit flow on mobile

**Files:**

- Create: `apps/mobile/src/features/trip/ItineraryEditScreen.tsx`
- Create: `apps/mobile/src/features/trip/ItineraryEditScreen.styles.ts`
- Modify: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx`
- Modify: `apps/mobile/src/navigation/types.ts`
- Modify: `apps/mobile/App.tsx`
- Modify: `apps/mobile/src/api/client/tourGuideApi.ts`
- Test: `apps/mobile/tests/ItineraryEditScreen.test.tsx`
- Test: `apps/mobile/tests/ItineraryResultScreen.test.tsx`
- Test: `apps/mobile/tests/tourGuideApi.test.ts`

**Interfaces:**

- Consumes Task 6 patch/replan contracts.
- Produces route `ItineraryEdit {tripId, slotId}`; no parallel local itinerary shape.

**Acceptance Criteria:**

- User can edit note, choose a same-destination replacement POI, reschedule, or explicitly request optimize.
- Findings are shown before applying; invalid candidate does not replace current view; 409 offers reload only.
- Completed slot controls are disabled and explained. Current itinerary reloads from backend after successful write.
- Layout/colors/components follow `ItineraryResultScreen` and current tokens.

- [ ] **Step 1: Regenerate contract and write failing navigation/screen/client tests**
- [ ] **Step 2: Implement screen and add minimal entry action to existing slot cards**
- [ ] **Step 3: Implement loading/empty/validation/unauthorized/conflict/unavailable states**
- [ ] **Step 4: Run focused tests, lint, typecheck, generated drift and integration test**
- [ ] **Step 5: Commit mobile edit slice**

  ```bash
  git add apps/mobile/App.tsx apps/mobile/openapi.json apps/mobile/src/api apps/mobile/src/navigation/types.ts apps/mobile/src/features/trip/ItineraryEditScreen.tsx apps/mobile/src/features/trip/ItineraryEditScreen.styles.ts apps/mobile/src/features/trip/ItineraryResultScreen.tsx apps/mobile/tests
  git commit -m "feat: add itinerary editing flow"
  ```

**Feature 3 gate:** Verify note edit does not invoke planner, POI/time edit invokes validator, optimize invokes planner/reviewers, completed slot cannot be edited, and confirmed itinerary survives every rejected/stale/tool-error path.

---

## Feature 4 — UC-04 incident, adjustment, resume, alerts and summary

### Task 8: Define typed incident state and bounded replanning workflow

**Files:**

- Replace: `apps/backend/src/agentic/state/incident.py`
- Create: `apps/backend/src/agentic/workflows/incident/contract.py`
- Create: `apps/backend/src/agentic/workflows/incident/graph.py`
- Create: `apps/backend/src/agentic/workflows/incident/nodes/generate_options.py`
- Create: `apps/backend/src/agentic/workflows/incident/nodes/validate_options.py`
- Modify: `apps/backend/src/api/dtos/trip_state.py`
- Modify: `apps/backend/src/agentic/state/trip.py`
- Modify: `apps/backend/src/agentic/workflows/trip/contract.py`
- Modify: `apps/backend/src/agentic/workflows/trip/graph.py`
- Create: `apps/backend/tests/test_incident_workflow.py`
- Test: `apps/backend/tests/test_trip_state_dto.py`

**Interfaces:**

- Produces `IncidentType`, `IncidentInput`, `IncidentOption`, typed `PendingDecision`, `IncidentReplanner` protocol and `IncidentWorkflow.run(input, trip_state) -> IncidentResult`.
- Extends `TripWorkflowDeps.incident_replanner` and trip command `incident`; resume remains read-only and returns stored decision.

**Acceptance Criteria:**

- Workflow identifies affected future slots deterministically, locks completed/confirmed-booking slots, compacts when threshold requires, generates at most three same-destination candidates and validates each.
- No safe candidate returns `no_safe_option`; invalid/cross-destination/booking-changing options are not applicable.
- Workflow never writes directly to DB; model/retrieval failure returns typed error and unchanged input state.

- [ ] **Step 1: Write failing graph tests for five incident types, compaction, destination isolation and tool failure**
- [ ] **Step 2: Run tests and verify trip graph currently routes incident to unavailable**
- [ ] **Step 3: Implement typed state/contracts and focused incident nodes**
- [ ] **Step 4: Wire incident graph into the existing trip graph and preserve resume semantics**
- [ ] **Step 5: Run focused tests, format/lint/types**
- [ ] **Step 6: Commit incident workflow**

  ```bash
  git add apps/backend/src/agentic/state apps/backend/src/agentic/workflows/incident apps/backend/src/agentic/workflows/trip apps/backend/src/api/dtos/trip_state.py apps/backend/tests/test_incident_workflow.py apps/backend/tests/test_trip_state_dto.py
  git commit -m "feat: generate safe incident alternatives"
  ```

### Task 9: Add atomic UC-04 application APIs and status transitions

**Files:**

- Modify: `apps/backend/src/modules/trip/trip_dto.py`
- Modify: `apps/backend/src/modules/trip/trip_service.py`
- Modify: `apps/backend/src/modules/trip/trip_router.py`
- Modify: `apps/backend/src/agentic/workflows/trip/nodes/checkpoint.py`
- Create: `apps/backend/tests/test_incident_api.py`
- Test: `apps/backend/tests/integration/test_trip_service.py`
- Test: `apps/backend/tests/test_migrations.py`

**Interfaces:**

- Produces endpoints: `POST /completed-slots`, `POST /incidents`, `GET /pending-decision`, `POST /pending-decision/resolve`, `POST /resume`, `POST /status`.
- Produces request DTOs exactly as the design: `MarkSlotCompletedRequest`, `ReportIncidentRequest`, `ResolveIncidentRequest`, `UpdateTripStatusRequest`.

**Acceptance Criteria:**

- Reporting saves a pre-processing checkpoint, releases DB transaction during model/tools, then CAS-saves one pending decision and `awaiting_user` checkpoint.
- Resume returns the identical stored decision without model/tool calls, including two consecutive resumes.
- Accept applies one option atomically and clears pending decision; reject only clears decision. Two simultaneous accepts yield one success and one 409.
- Completed slot is immutable; cross-user/destination is 404/forbidden by existing policy; failure before commit preserves itinerary/version.
- Existing migrations 0001–0008 pass forward/downgrade/re-upgrade; no new migration is created.

- [ ] **Step 1: Write failing API/service tests, including concurrent accept and rollback Review Focus cases**
- [ ] **Step 2: Run unit/integration tests and verify endpoints are absent**
- [ ] **Step 3: Implement DTOs/routes and deterministic completed/status operations**
- [ ] **Step 4: Implement incident checkpoint/CAS orchestration without holding a transaction across model calls**
- [ ] **Step 5: Implement resolve/resume with owner+destination+version filters**
- [ ] **Step 6: Run focused tests and migration verification**

  Run: `cd apps/backend && uv run --locked python -m unittest tests.test_incident_api tests.test_migrations -v`

  Run: `cd apps/backend && uv run --locked python -m unittest tests.integration.test_trip_service -v`
- [ ] **Step 7: Commit UC-04 APIs**

  ```bash
  git add apps/backend/src/modules/trip apps/backend/src/agentic/workflows/trip/nodes/checkpoint.py apps/backend/tests/test_incident_api.py apps/backend/tests/integration/test_trip_service.py apps/backend/tests/test_migrations.py
  git commit -m "feat: persist and resolve trip incidents"
  ```

### Task 10: Implement incident and resume UI with the existing theme

**Files:**

- Create: `apps/mobile/src/features/trip/IncidentReportScreen.tsx`
- Create: `apps/mobile/src/features/trip/IncidentReportScreen.styles.ts`
- Create: `apps/mobile/src/features/trip/IncidentDecisionScreen.tsx`
- Create: `apps/mobile/src/features/trip/IncidentDecisionScreen.styles.ts`
- Modify: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx`
- Modify: `apps/mobile/src/navigation/types.ts`
- Modify: `apps/mobile/App.tsx`
- Modify: `apps/mobile/src/api/client/tourGuideApi.ts`
- Test: `apps/mobile/tests/IncidentReportScreen.test.tsx`
- Test: `apps/mobile/tests/IncidentDecisionScreen.test.tsx`
- Test: `apps/mobile/tests/ItineraryResultScreen.test.tsx`

**Interfaces:**

- Consumes Task 9 endpoints and generated types.
- Produces routes `IncidentReport {tripId, activeSlotId?, tripAlertId?}` and `IncidentDecision {tripId}`.

**Acceptance Criteria:**

- Result screen can mark a slot complete and open report form for five incident types.
- Decision screen shows affected slots, 1–3 stored options, new time/POI/travel/cost/status and accept/reject actions.
- Reopening a trip with pending decision navigates to the same stored options without generating again.
- Conflict requests reload; unavailable preserves the visible current itinerary; all required UI states use existing components/theme.

- [ ] **Step 1: Regenerate API and write failing screen/navigation/client tests**
- [ ] **Step 2: Implement report screen and completed-slot action**
- [ ] **Step 3: Implement decision screen and resume-on-open behavior**
- [ ] **Step 4: Run focused tests, lint, typecheck, drift and API integration**
- [ ] **Step 5: Commit UC-04 mobile flow**

  ```bash
  git add apps/mobile/App.tsx apps/mobile/openapi.json apps/mobile/src/api apps/mobile/src/navigation/types.ts apps/mobile/src/features/trip apps/mobile/tests
  git commit -m "feat: report and resolve itinerary incidents"
  ```

### Task 11: Connect alerts and completed-trip summary across backend and mobile

**Files:**

- Modify: `apps/backend/src/modules/trip/trip_service.py`
- Modify: `apps/backend/src/modules/trip/trip_router.py`
- Modify: `apps/mobile/src/api/client/tourGuideApi.ts`
- Modify: `apps/mobile/src/features/trip/ItineraryResultScreen.tsx`
- Create: `apps/backend/tests/test_trip_api.py`
- Test: `apps/mobile/tests/ItineraryResultScreen.test.tsx`

**Interfaces:**

- Consumes existing `GET /alerts`, `POST /alerts/{id}/resolve`, `GET /summary` plus Task 9 status transition.
- Produces summary upsert on `completed` from the exact accepted version; existing `TripSummaryResponse.is_stale` remains authoritative.

**Acceptance Criteria:**

- Open alerts appear in itinerary; resolve updates backend; opening incident from alert pre-fills source/type without trusting alert text as instructions.
- Completing a trip creates/updates summary; later version change renders `is_stale=true`.
- Empty/unavailable alerts or summary do not block viewing the itinerary.

- [ ] **Step 1: Write failing backend/mobile tests for alert→incident and complete→summary→stale**
- [ ] **Step 2: Implement deterministic summary upsert during completed transition**
- [ ] **Step 3: Add alert/summary sections to existing result screen using current cards/status styles**
- [ ] **Step 4: Run focused backend/mobile tests and contract checks**
- [ ] **Step 5: Commit alert and summary integration**

  ```bash
  git add apps/backend/src/modules/trip apps/backend/tests/test_trip_api.py apps/mobile/openapi.json apps/mobile/src/api apps/mobile/src/features/trip/ItineraryResultScreen.tsx apps/mobile/tests/ItineraryResultScreen.test.tsx
  git commit -m "feat: show trip alerts and completion summary"
  ```

### Task 12: Pin UC-04 eval evidence, decisions, checklist and full verification

**Files:**

- Create/Modify: `evals/fixtures/uc04-*.json`
- Modify: `scripts/run_eval.py`
- Modify: `scripts/run-ci.sh`
- Modify: `docs/product/decisions.md`
- Modify: `docs/product/spec.md`
- Modify: `docs/design/data-and-sources.md`
- Modify: `docs/design/rag.md`
- Modify: `docs/design/contracts.md`
- Modify: `docs/design/database.md`
- Modify: `docs/use-cases/UC-04-incident.md`
- Modify: `docs/plans/chuc_nang_con_thieu_14-11-2026.md`
- Modify: `docs/traces/UC-04-incident.jsonl`
- Modify: `README.md`

**Interfaces:**

- Consumes every previous task and their passing evidence.
- Produces D-22, reproducible eval fixtures/results, redacted trace and checked UC-04 rows 5–10/23–25; row 11 is explicitly excluded, not marked implemented.

**Acceptance Criteria:**

- At least eight UC-04 scenarios cover both destinations and all incident/resume/concurrency classes.
- 100% completed slots preserved, 0 cross-destination POIs, 100% resume identity and at least 85% generated candidates pass UC-02 validator.
- Compaction evidence has all five D-13 sections and redacted token/reference trace fields.
- Docs describe implemented behavior only; checklist ticks point to code/test/eval evidence. D-12/README add uploader command only after the live command succeeded.

- [ ] **Step 1: Add fixtures and failing eval assertions for the exact thresholds**
- [ ] **Step 2: Run each UC-04 case and fix implementation defects in the owning task files, adding regression tests there**

  Run: `apps/backend/.venv/bin/python scripts/run_eval.py --case-id <case_id>` for every new case.
- [ ] **Step 3: Record D-22 and synchronize source docs, OpenAPI guidance and checklist evidence**
- [ ] **Step 4: Generate a redacted representative trace and run the secret scan**

  Run: `./scripts/check-secrets.sh`
- [ ] **Step 5: Run backend quality and unit suites**

  Run: `cd apps/backend && uv run --locked ruff format --check . && uv run --locked ruff check . && uv run --locked mypy --explicit-package-bases src && uv run --locked python -m unittest discover -s tests -v`
- [ ] **Step 6: Run mobile quality, generated contract and test suites**

  Run: `cd apps/mobile && bun run lint && bun run typecheck && bun run api:check-generated && bun run test && bun run test:integration`
- [ ] **Step 7: Run root CI and database integration suite**

  Run: `./scripts/run-ci.sh --all`

  Expected: all stages exit 0. If environment variables for integration/live services are missing, report exact variable names and do not claim those gates passed.
- [ ] **Step 8: Commit evidence and documentation**

  ```bash
  git add evals scripts docs README.md
  git commit -m "docs: record UC-04 implementation evidence"
  ```

**Feature 4/final gate:** Manually exercise mark complete → report incident → close/reopen twice → reject, then repeat and accept; confirm old itinerary survives tool failure, stale accept returns 409, alerts open the incident form, completed trip shows summary, and no booking action exists anywhere in the new UI/API.
