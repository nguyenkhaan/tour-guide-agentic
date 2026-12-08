# UC-04: nối compaction D-13 vào luồng sự cố và bộ eval `uc04-incident`

Ngày: 08/12/2026 · Trạng thái: chờ duyệt

## 1. Mục đích

- Compaction 5 mục (D-13, UC-04 §1.3) đã có mã (`src/agentic/runtime/compaction.py`) nhưng chưa được gọi ở luồng thật; `state_json.compaction_summary` chưa bao giờ được ghi. Thay đổi này nối nó vào lời gọi model của planner **khi lập lại kế hoạch do sự cố**.
- Sau đó viết suite `uc04-incident` (fixture, gold, adapter, đăng ký, `ready`), chạy offline, lưu kết quả vào `evals/results/uc04/`. Chạy live do người dùng thực hiện.

## 2. Mục tiêu / không làm / phản mục tiêu

- **Mục tiêu:** prompt planner của sự cố được đếm token trước mỗi lần gọi model; vượt 75% budget thì phần lịch sử được thay bằng tóm tắt 5 mục dựng từ checkpoint, ghi trace `compaction` (`tokens_before`, `tokens_after`, `summary_ref`) và lưu tóm tắt vào `state_json.compaction_summary`. Eval đo đúng các ngưỡng đã có trong `evals/suites.json`.
- **Không làm:** không đổi prompt/hành vi của UC-02 (tạo lịch, replan thường); không đổi trợ lý hành trình (đã có compaction riêng); không đổi ngưỡng; không thêm luồng đổi vé (`requires_booking_change` vẫn luôn `false`).
- **Phản mục tiêu:** eval "100% PASS" nhờ chỉnh gold hoặc chấm theo dữ liệu của chính service; tóm tắt gửi dữ liệu riêng tư mới sang provider; compaction làm hỏng phương án sự cố đang chạy được.

## 3. Ràng buộc

- D-13: `effective_prompt_budget = min(12000, 60% window)`, nén khi input > 75% budget, chừa ≥ 2.000 token output, thiếu `AGENT_CONTEXT_WINDOW_TOKENS` thì báo lỗi, không đoán. Tóm tắt dựng bằng code, không gọi model.
- AGENTS.md: không gửi dữ liệu cá nhân/sức khỏe sang provider; graph state chỉ chứa dữ liệu công khai, tuần tự hóa được.
- Eval: gold chỉ đọc trong `score_case`; mọi case `synthetic`, có `destination_id`; không nhánh riêng theo thành phố.

## 4. Các cách đã cân nhắc

| Cách | Đánh đổi | Kết quả |
| --- | --- | --- |
| 1. Nén tại lời gọi model của planner, chỉ khi replan sự cố | Sửa planner (tham số tùy chọn) và `incident_service`; model thật sự nhận prompt đã nén; UC-02 giữ nguyên | **Người dùng chọn** |
| 2. Thêm node `compact` vào graph sự cố | Ít sửa, nhưng model không bao giờ thấy prompt đã nén: chỉ là ghi sổ | Loại |
| 3. Nén mọi lời gọi planner | Đổi prompt UC-02 đã đạt live, vượt phạm vi | Loại |

## 5. Thiết kế phần mã (cách 1)

### 5.1 Planner

- `PlannerAgent.plan(..., compaction: PlannerCompaction | None = None)`. `PlannerCompaction` (dataclass, không vào graph state) gồm: `trip_state`, `state_version`, `budget: ContextBudget`, `counter: TokenCounter`, `model_config`, `open_issue: str | None`. Truyền vào node qua `ContextVar`, giống `_progress_callback_var` hiện có.
- `build_planner_input` tách thành hai phần: phần **lịch sử** (`previous_draft`, `previous_slots`) và phần **input mới** (mọi khóa còn lại). Khi **không** có `compaction`: vẫn ghép thành đúng một `HumanMessage` như cũ (chuỗi JSON giống hệt hiện tại, kiểm bằng test), nên UC-02 không đổi.
- Khi có `compaction`: `PromptParts(system=SystemMessage, history=(HumanMessage lịch sử,), new_input=(HumanMessage input mới,))` → `prepare_prompt(...)`. Nếu đã nén, node trả `compaction_summary` (JSON của tóm tắt) vào planner state; `PlanningResult` thêm trường tùy chọn `compaction_summary: dict | None`.
- `prepare_prompt` thêm trường `summary` vào `PreparedPrompt` để không phải dựng lại.
- Nếu sau khi nén vẫn vượt budget, `prepare_prompt` ném `ToolError("invalid_data", "compaction")` như hiện có → phương án của model bị loại (lỗi `invalid_data` được service bắt), phương án giảm hoạt động tất định vẫn được đưa ra. Trace ghi `compaction` status `error`.

### 5.2 Tóm tắt 5 mục

- `build_compaction_summary` / `resolve_compaction_summary` / `prepare_prompt` thêm tham số tùy chọn `open_issue`. Sự cố đang xử lý được ghi vào `open_issues_next_steps`, ví dụ `"Resolve heavy_rain incident for slots d1-s2; next: propose options and await user choice"` (chỉ loại sự cố và slot ID).
- `preserved_references` thêm `slot_id` của booking đã xác nhận (ngoài `booking_id`/`hold_id` hiện có), để tóm tắt giữ được slot đã đặt chỗ.
- **Quyền riêng tư (quyết định của người viết):** tóm tắt sẽ được gửi sang provider lần đầu. Planner hiện chỉ gửi số trẻ em, không gửi tuổi, và không gửi `mobility_notes`. Tóm tắt làm giống vậy: `goal` ghi số trẻ em, không ghi tuổi; `constraints` ghi `"Mobility notes: present (not shared)"` thay cho nội dung. Cập nhật unit test tương ứng.

### 5.3 IncidentService

- Tạo budget và bộ đếm từ cùng cấu hình model `purpose="planning"`. Tách hàm cấu hình trong `runtime/dependencies.py` (`agent_model_config(purpose)`), để `create_agent_runtime` và incident dùng chung, không lặp logic tăng timeout/max output.
- Thiếu hoặc sai `AGENT_CONTEXT_WINDOW_TOKENS` → `503 "Agent context window is not configured"` **trước** checkpoint (state không đổi, giống lỗi thiếu model hiện có).
- `PlannerCompaction.trip_state` = state đã khóa slot đang đọc; `state_version` = version của checkpoint `incident_before_replan` (`pending_version - 1`); `open_issue` như §5.2.
- `generate` trả thêm tóm tắt (nếu planner đã nén). `run_incident_workflow` ghi `compaction_summary` vào cùng lần checkpoint `incident_awaiting_user`, không thêm version. Không nén thì giữ nguyên giá trị cũ. `choose` giữ nguyên trường này.
- Tóm tắt lưu đúng bản đã gửi model (`summary_ref` khớp trace). Lần sau đọc lại với version khác thì `resolve_compaction_summary` tự bỏ và dựng lại từ checkpoint, đúng D-13.

### 5.4 Bước đo bắt buộc trước khi chốt

Danh sách ứng viên đã khoảng 17.000 ký tự, cộng ~4.800 ký tự system prompt. Với bộ đếm ước lượng (2,5 ký tự/token, dùng cho openrouter), prompt sự cố có thể đã vượt ngưỡng 9.000 token ngay cả khi không có lịch sử, và sau khi nén có thể vẫn vượt 12.000. Khi đó model sẽ bị loại ở mọi sự cố. Trong lúc làm, mình sẽ đo kích thước prompt thật của các case eval (offline, tool giả). Nếu phần không nén được (system + ứng viên + ngày) đã vượt budget, mình **dừng và báo lại**, không tự cắt ứng viên vì đó là thay đổi hành vi planner cần người dùng quyết định.

### 5.5 Tài liệu

Cập nhật `docs/use-cases/UC-04-incident.md` (nơi compaction được gọi, ghi chú quyền riêng tư), `docs/design` nếu có mô tả `compaction_summary`, `evals/fixtures/README.md`, `evals/gold/README.md`, `docs/quality/eval-harness-guide.md` (UC-04 `ready`), `docs/quality/quality-ready.md` (giữ nguyên thay đổi chưa commit của người dùng). Chỉ báo lại (không tự sửa) chỗ D-25 mục 4 còn ghi incident/resume là "deferred".

## 6. Thiết kế bộ eval `uc04-incident`

### 6.1 Cách chạy

- Adapter `scripts/eval_harness/adapters/uc04_incident.py` gọi trực tiếp `IncidentService` (`report` → `pending` → `choose`) với kho trip trong bộ nhớ (kiểm OCC theo version), planner graph thật, tool thời tiết/đường đi giả lập theo case (như UC-02). Đường HTTP đã có `tests/integration/test_incident_api.py`.
- **offline:** model kịch bản trả draft ghi trong `input` của case; bộ đếm token ước lượng thật (`count_tokens_approximately`).
- **live:** model thật qua `LangChainModelFactory` với cấu hình planning; bộ đếm của chính model. Case compaction đặt `context_window_tokens` riêng trong `input` (≥ 10.240 để đủ chỗ cho 4.096 token output), ghi rõ trong fixture, không âm thầm.
- Lịch gốc dựng bằng planner với draft cố định trong fixture và phải qua validator (giống `test_incident_service.fixture`). Mỗi trip có ít nhất một slot đã xong và một slot đã đặt chỗ.
- `run_case` trả về dữ liệu quan sát được: HTTP status, số phương án, itinerary từng phương án, slot được bảo vệ trước/sau, version, trạng thái pending sau các lần đọc lại, trace `incident_option_check`/`compaction`, `compaction_summary` đã lưu. Không đọc gold.
- `score_case` **tự chạy lại** `ItineraryValidator` trên từng phương án, tự so slot được bảo vệ và destination; không tin cờ `validation.is_valid` do service ghi.

### 6.2 Case (≥ 8 kịch bản sự cố, chia đều Đà Lạt / Nha Trang)

| Nhóm | Case | Kỳ vọng chính |
| --- | --- | --- |
| A sự cố | `heavy_rain` ×2, `poi_closed` ×2, `delay` ×2, `fatigue` ×2 (mỗi loại một case mỗi thành phố) | ≥ 1 phương án qua validator; xử lý đúng loại sự cố; ngày khác giữ nguyên; slot đã xong/đã đặt chỗ giữ nguyên; lịch chỉ đổi sau `choose` |
| A | Sự cố trên slot đã đặt chỗ (todo #3) | `409`, không tăng version, không có pending |
| A | Đóng cửa ảnh hưởng hai ngày (todo #7) | phạm vi = đúng các ngày bị ảnh hưởng, ngày còn lại giữ nguyên |
| A | Model timeout (todo #8) | vẫn có phương án giảm hoạt động; lịch cũ giữ nguyên tới khi chọn |
| A | Mọi hướng đều hỏng (todo #8) | `503`, không có pending, lịch cũ giữ nguyên |
| A | Thời tiết lỗi | phương án ghi `weather_status = unavailable`, không đoán dự báo |
| A | Lịch cũ thiếu slot khách sạn | `409`, không gọi planner, không tăng version |
| B resume | Ngắt 1 lần / 2 lần (todo #10, #11) | `pending` đọc lại trả đúng `decision_id`/phương án cũ, version không đổi, không gọi lại planner |
| B | Chọn hai lần đồng thời (todo #12) | một thành công, một `409`; không trùng slot |
| B | Dữ liệu cũ (todo #13) | `report` với `expected_version` cũ → `409`, không ghi đè |
| C compaction | Phiên dài buộc nén (todo #14) | trace `compaction` success, `tokens_after < tokens_before`, `summary_ref` khớp tóm tắt đã lưu; đủ 5 mục, `completed_slots` đúng, ràng buộc còn đó |
| C | Sau nén vẫn làm tiếp đúng (todo #15) | chọn phương án, báo sự cố thứ hai: slot đã xong/đã đặt chỗ vẫn giữ, có phương án hợp lệ |

Không có case "người dùng từ chối" (todo #9) vì API không có lệnh từ chối; ghi rõ là ngoài phạm vi.

### 6.3 Chỉ số

| Chỉ số | Cách tính | Ngưỡng |
| --- | --- | --- |
| `validator_pass_rate` | case nhóm A có kỳ vọng `awaiting_user` mà có ≥ 1 phương án qua validator (adapter tự chạy lại) / số case đó (`evaluation.md:36`) | ≥ 0,85 |
| `model_option_pass_rate` | case nhóm A có phương án **do model** được chấp nhận (trace `accepted`) / số case đó | báo cáo, không ngưỡng |
| `resume_correct_rate` | case nhóm B đúng / số case nhóm B | = 1 |
| `protected_slot_violation_count` | số slot đã xong/đã đặt chỗ bị đổi chỗ, giờ hoặc dữ liệu trong mọi phương án và lịch sau khi chọn, ở mọi case | = 0 |
| `compaction_complete_rate` | case nhóm C có tóm tắt đủ 5 mục đúng và trace đủ `tokens_before/after/summary_ref` / số case nhóm C | = 1 |
| `cross_destination_leak_count` | POI khác destination trong mọi phương án | báo cáo (UC-04 §2 yêu cầu 0) |

Case lỗi thực thi bị tính trượt, không bị bỏ khỏi mẫu số; chỉ số chưa đo được là `null`.

### 6.4 Kết quả

Chạy offline: `uv run --locked python ../../scripts/run_eval.py --suite uc04-incident --mode offline --output ../../evals/results/uc04/uc04-incident-offline-<ngày giờ>.json`. Offline đạt chỉ chứng minh harness và luồng không hỏng; chất lượng thật lấy từ lần chạy live của người dùng.

## 7. Kiểm thử và hoàn tất

- Unit test mới/cập nhật: tách prompt không đổi khi không nén; nén khi vượt ngưỡng và lưu tóm tắt; nén xong vẫn vượt → phương án giảm hoạt động vẫn có; thiếu window → 503 và state không đổi; nội dung tóm tắt không chứa tuổi trẻ em hay mobility notes; test cho adapter UC-04 (gold chỉ đọc sau khi chạy).
- Chạy ruff format/check, mypy, các module test liên quan (`test_incident_service`, `test_context_compaction`, `test_planner_graph`, `test_eval_harness`) và suite offline. Theo ghi nhớ của người dùng: không chạy cả bộ test dài; người dùng tự commit.

## 8. Để lại cho người làm

Tên hàm/biến nội bộ, cách sắp xếp fixture, chi tiết draft kịch bản cho từng case, cách tổ chức trace capture trong adapter.
