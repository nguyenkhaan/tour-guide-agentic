# Replan Preferences and Harness Performance Design

## Intent

The itinerary replan screen should let a traveller express common preferences with form controls instead of typing every request. The free-text note remains available as an optional explanation at the bottom. Replan must remain source-safe, destination-scoped, validator-backed and OCC-safe.

The backend harness should reduce avoidable latency without weakening factual checks. The implementation keeps the planner, deterministic validator and three read-only reviewers; it removes repeated local/provider work, bounds concurrency and avoids extra repair rounds when no actionable finding exists.

## Goals

- Add typed replan preferences for weather, indoor/outdoor setting, pace and travel distance.
- Preserve an optional free-text instruction, sanitized before it crosses the model-provider boundary.
- Keep the existing mobile theme and form conventions.
- Measure planner stages and tool calls sufficiently to identify latency regressions in tests.
- Parallelize independent fact gathering with a bounded concurrency limit and reuse request-scoped facts across planner repair rounds.
- Preserve destination isolation, source truthfulness, deterministic validation, reviewer safety and rollback behavior.

## Non-goals

- No changes to travel-matrix files or route measurements.
- No new model provider, dependency, database table or migration.
- No removal of the deterministic validator or the three reviewer roles.
- No automatic confirmation of a replan draft.

## Chosen approach

Use a typed `preferences` list on `ReplanItineraryRequest`, while retaining `instruction` as optional text. The API accepts only a closed set of preference codes; the server maps those codes to fixed planner intents. The mobile form serializes selected chips and sends no user-owned labels as provider instructions.

The harness will keep the current graph and contracts, but:

1. Run independent provider-backed checks with a bounded semaphore; synchronous local file checks remain snapshot-based rather than pretending to be parallel.
2. Keep process-shared planner resources safe by carrying an explicit request/run fact snapshot; never clear or overwrite shared caches at request boundaries.
3. Carry candidates, opening hours, weather/status and provenance through reviewer repair rounds instead of calling `PlannerAgent.plan()` with a fresh fact-gathering pass.
4. Keep planner/reviewer round limits and run the next round only when the validator/reviewer reports a request with validated actionable findings. An incomplete reviewer result remains visible as attention-required and is never treated as approval.
5. Use the existing `TraceRecorder` `duration_ms` per node/tool and add deterministic call-count/overlap tests rather than wall-clock thresholds.

## Preference contract

`ReplanPreference` is a closed literal union:

- `weather_rain`, `weather_wind`, `weather_sunny`
- `indoor`, `outdoor`
- `relaxed`, `packed`
- `reduce_travel`

The request rejects unknown values, duplicates and contradictory values within one section (for example both `indoor` and `outdoor`). A blank preference list is valid when the user supplies a non-empty note. The note is still passed through the existing allowlist sanitizer; raw names, health details, addresses and unsupported text never reach the provider. Structured chips take precedence over a conflicting note intent in the same section.

Weather chips express a preference for a plan that fits the selected condition; they never override verified forecasts or invent weather data. The UI explains this next to the weather section.

## UI layout

`ItineraryEditScreen` keeps the current header, card, spacing and tokens. In replan mode it renders, in order:

1. Weather chips: `Mưa`, `Gió`, `Nắng` (one choice; preference only, verified forecast remains authoritative).
2. Setting chips: `Ưu tiên ngoài trời`, `Ưu tiên trong nhà`.
3. Pace chips: `Thong thả`, `Nhiều điểm`.
4. Travel chips: `Giảm di chuyển`.
5. Optional multiline note at the bottom.
6. `Tạo bản nháp tối ưu` button.

Each section is single-select except the absence of a selection, which means no constraint. Selecting a chip again clears that section. The request button requires at least one chip or non-empty note.

## Performance safety

Concurrency is bounded so a large POI catalog cannot exhaust provider quotas. A provider failure still produces an unavailable/unverified result; no estimate or fabricated route is substituted. Snapshot keys include destination, profile dates, data version and POI IDs; time-sensitive route TTL and matrix source/version validation remain authoritative. Tests assert that facts are not re-fetched across reviewer repair rounds, that shared caches do not cross destinations, that invalid candidates still stop before reviewer calls, and that incomplete reviewer output remains attention-required.

## Verification

- Mobile tests cover section rendering, single-select/clear behavior, request serialization, blank-submit validation and note ordering.
- Backend tests cover preference validation, provider-safe mapping, bounded fact-gathering calls, cache reuse and unchanged rollback/OCC behavior.
- Run generated-contract drift, mobile lint/typecheck/tests, backend focused tests, Ruff and mypy.
