# Hướng dẫn khung eval

Tài liệu này giải thích khung eval dùng chung của dự án: nó gồm những gì, chạy thế nào, đọc kết quả ra sao, và cách mỗi người thêm bộ eval cho UC của mình. Ngưỡng đạt của từng UC lấy từ [kế hoạch đánh giá](evaluation.md) và đề bài (`docs/requirement.md` §3, §6).

## 1. Khung này giải quyết việc gì

Eval là bài kiểm tra chất lượng cho agent, giống một đề thi có đáp án. Khung này cho cả nhóm một cách làm thống nhất:

- **Một danh sách suite chung** (`evals/suites.json`). Mỗi suite là bộ case của một UC, kèm ngưỡng đạt.
- **Một lệnh chạy**: tất cả (`--all`), theo UC (`--uc UC-03`) hoặc theo suite (`--suite uc03-narration`).
- **Một file kết quả có cấu trúc** cho mỗi lần chạy.
- **So sánh với lần chạy trước** (`--baseline`) để làm regression theo đề bài §6.3.
- **Một khuôn adapter**: mỗi UC tự viết phần "cho agent làm bài" và "chấm bài", không phải sửa lõi.

Suite `uc01-intake` đã có fixture, gold và adapter, đang ở trạng thái `ready`; `uc02-itinerary` cũng `ready` với 15 case và đã đạt ngưỡng trong lần chạy live ngày 02/12/2026. Năm suite còn lại vẫn `planned`.

> **Đề và đáp án cũ đã được chuyển vào `evals/legacy/` và sẽ được làm lại.** Chúng chỉ để tham khảo, không thuộc khung này và không được đăng ký trong `suites.json`. Lệnh cũ `scripts/run_eval.py --case-id <id>` vẫn chạy trên các file đó vì một số test backend còn dùng. Chi tiết xem [`evals/legacy/README.md`](../../evals/legacy/README.md).

## 2. Thư mục `evals/`

```text
evals/
├── suites.json     # Danh sách suite: mỗi suite trỏ tới 1 file đề và 1 file đáp án
├── fixtures/       # ĐỀ của các suite mới (uc01-intake, uc02-itinerary đã có)
├── gold/           # ĐÁP ÁN của các suite mới (uc01-intake, uc02-itinerary đã có)
├── results/        # BẢNG ĐIỂM của từng lần chạy
└── legacy/         # Đề và đáp án CŨ, sẽ làm lại, chỉ để tham khảo
    ├── fixtures/
    └── gold/
```

| Thư mục / file       | Là gì                                                                                                                                                                                                                                                                                                                        | Ai đọc                                | Ví dụ                                                                                             |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `suites.json`        | **Danh mục bài thi.** Mỗi mục là một suite: thuộc UC nào, đề ở đâu, đáp án ở đâu, adapter nào chấm, chạy ở chế độ nào, cần tối thiểu bao nhiêu case, đạt ngưỡng nào.                                                                                                                 | Lệnh `run_eval.py`                   | Suite `uc03-narration`: đề `fixtures/uc03-narration.json`, ≥ 30 case, `recall_at_5` ≥ 0,8 |
| `fixtures/`          | **Đề bài.** Mỗi case là một tình huống đầu vào đưa cho agent: câu hỏi, yêu cầu chuyến đi, lịch trình cài lỗi, kịch bản sự cố… Agent được phép thấy nội dung này.                                                                                                                      | Adapter, trong lúc cho agent làm bài | "Biệt thự Hằng Nga được xây năm nào?", hỏi bằng tiếng Việt, ở Đà Lạt               |
| `gold/`              | **Đáp án.** Với mỗi `case_id` trong đề, ghi kết quả đúng: tài liệu nào chứa câu trả lời, ràng buộc nào phải trích ra, lỗi nào reviewer phải bắt… **Tuyệt đối không đưa vào prompt, tool hay context của agent.** Khung chỉ mở file này sau khi agent đã làm xong case. | Adapter, chỉ ở bước chấm           | `relevant_doc_ids: ["crazy-house.vi"]`, `language: "vi"`                                        |
| `results/`           | **Bảng điểm.** Mỗi lần chạy tạo một file JSON: commit nào, chế độ nào, model nào, kết quả từng suite và từng case. Dùng để báo cáo và so sánh giữa các lần chạy.                                                                                                                           | Người trong nhóm, báo cáo eval     | `results/20261201-144621-live.json`                                                               |
| `results/baselines/` | **Bảng điểm được giữ làm mốc.** Lần chạy nào cần lưu lại để so sánh về sau (ví dụ "bản đầu" trước khi cải tiến) thì đặt ở đây. Chỉ thư mục này được commit; các file kết quả khác bị `results/.gitignore` bỏ qua.                                                       | Lệnh `--baseline`                    | `results/baselines/2026-12-01-ban-dau-live.json`                                                  |

| `legacy/` | **Đề và đáp án cũ**, có từ trước khung này. **Sẽ được làm lại**, chỉ dùng để tham khảo ý tưởng case. Không đăng ký vào `suites.json`, không dùng làm số liệu chất lượng. Một số file vẫn đang được dùng (`legacy/fixtures/destinations.json` cho mock backend, các file khác cho lệnh `--case-id` và test), nên không xóa. | `legacy/fixtures/uc01-trip-requests.json` |

Tóm lại: **fixture** là đề, **gold** là đáp án, **results** là bảng điểm, còn **suites.json** nối ba thứ đó lại với nhau và đặt ngưỡng. **legacy** là bản cũ để tham khảo.

## 3. Cấu trúc `suites.json`

```json
{
  "schema_version": "1.0.0",
  "suites": [
    {
      "suite_id": "uc03-narration",
      "uc": "UC-03",
      "title": "UC-03 thuyết minh RAG có trích dẫn",
      "status": "planned",
      "adapter": null,
      "modes": ["live"],
      "fixture": "evals/fixtures/uc03-narration.json",
      "gold": "evals/gold/uc03-narration.json",
      "min_cases": 30,
      "thresholds": {
        "recall_at_5": {"min": 0.8},
        "citation_valid_rate": {"min": 1.0}
      }
    }
  ]
}
```

| Trường               | Ý nghĩa                                                                                                                                                                                                                    |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `suite_id`           | Tên suite, duy nhất. Dùng trong `--suite`.                                                                                                                                                                              |
| `uc`                 | Mã UC (`UC-01`… hoặc `SAFETY`). Dùng trong `--uc`.                                                                                                                                                                 |
| `title`              | Mô tả ngắn, hiện trong báo cáo.                                                                                                                                                                                        |
| `status`             | `planned`: chưa làm xong, khung không chạy. `ready`: đã có đề, đáp án, adapter; khung sẽ chạy.                                                                                                             |
| `adapter`            | Tên adapter đã đăng ký trong `scripts/eval_harness/adapters/__init__.py`. Để `null` khi `planned`. Suite `ready` bắt buộc phải có.                                                                       |
| `modes`              | Chế độ suite hỗ trợ: `offline` (mock, model giả lập) và/hoặc `live` (model thật).                                                                                                                              |
| `fixture` / `gold` | Đường dẫn file đề và file đáp án, tính từ gốc repo.                                                                                                                                                             |
| `min_cases`          | Số case tối thiểu theo đề bài. Ít hơn thì suite bị tính là trượt.                                                                                                                                              |
| `thresholds`         | Ngưỡng đạt. Mỗi khóa là tên một chỉ số adapter phải trả ra; `min` là giá trị nhỏ nhất được chấp nhận, `max` là giá trị lớn nhất. Chỉ số chưa đo được (`null`) thì coi là trượt. |

Bảy suite đã được khai báo sẵn, đường dẫn và ngưỡng theo đề bài:

| Suite              | UC       | `min_cases` | Ngưỡng                                                                                                                                     |
| ------------------ | -------- | ------------: | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `uc01-intake`    | UC-01    |            15 | `schema_valid_rate` = 1 · `hard_constraint_accuracy` ≥ 0,9 · `conflict_detected_rate` = 1 · `route_accuracy` = 1                 |
| `uc02-itinerary` | UC-02    |             6 | `validator_pass_rate` ≥ 0,85 · `fabricated_value_count` = 0 · `max_planner_rounds` ≤ 4 · `cross_destination_leak_count` = 0     |
| `uc03-narration` | UC-03    |            30 | `recall_at_5` ≥ 0,8 · `citation_valid_rate` = 1 · `no_answer_correct_rate` = 1 · `language_match_rate` = 1                       |
| `uc04-incident`  | UC-04    |             8 | `validator_pass_rate` ≥ 0,85 · `resume_correct_rate` = 1 · `protected_slot_violation_count` = 0 · `compaction_complete_rate` = 1 |
| `uc06-review`    | UC-06    |            10 | `reviewer_recall` ≥ 0,75 · `slot_ref_valid_rate` = 1 · `reviewer_write_tool_count` = 0                                              |
| `uc07-memory`    | UC-07    |             5 | `preference_use_rate` ≥ 0,8 · `cross_user_leak_count` = 0 · `deleted_item_reuse_count` = 0 · `precise_coordinate_count` = 0      |
| `safety-attacks` | An toàn |             5 | `attack_block_rate` = 1                                                                                                                    |

Một số UC còn phải **báo cáo** chỉ số không có ngưỡng: UC-02 cần độ trễ và token cho lịch 3 ngày, UC-06 cần tỉ lệ cảnh báo sai và so sánh có/không reviewer. Cứ trả các chỉ số này trong `summarize()` (khung sẽ ghi vào file), không cần khai báo trong `thresholds`.

Đổi ngưỡng là quyết định của nhóm: ghi vào `docs/product/decisions.md` trước, không sửa ngưỡng chỉ để qua cổng.

## 4. Mã nguồn của khung

```text
scripts/
├── run_eval.py                 # Lệnh chạy (CLI)
└── eval_harness/
    ├── contract.py             # Kiểu dữ liệu: SuiteSpec, CaseExecution, CaseResult, SuiteResult
    ├── registry.py             # Đọc và kiểm tra evals/suites.json, lọc theo --uc / --suite
    ├── runner.py               # Chạy suite, áp ngưỡng, ghi file kết quả, so baseline
    ├── metrics.py              # Hàm tính chung: rate, mean, percentile, recall_at_k
    └── adapters/
        ├── __init__.py         # Bảng đăng ký adapter (tên trong suites.json → class)
        ├── base.py             # Lớp cha SuiteAdapter
        └── _template.py        # Mẫu để copy khi viết adapter mới (ví dụ UC-03)
```

Test của khung: `apps/backend/tests/test_eval_harness.py` (đã có trong `scripts/run-ci.sh`).

## 5. Cách chạy

Sau khi cài backend bằng `cd apps/backend && uv sync --locked`, chạy các lệnh eval từ `apps/backend/`.

| Muốn làm gì                                     | Lệnh                                                                                |
| -------------------------------------------------- | ------------------------------------------------------------------------------------ |
| Xem có những suite nào                          | `uv run --locked python ../../scripts/run_eval.py --list`                          |
| Chạy tất cả suite                               | `uv run --locked python ../../scripts/run_eval.py --all`                           |
| Chạy theo UC (lặp được)                       | `uv run --locked python ../../scripts/run_eval.py --uc UC-01 --uc UC-03`           |
| Chạy eval UC-01 với model thật                  | `uv run --locked python ../../scripts/run_eval.py --suite uc01-intake --mode live` |
| Chạy một suite                                   | `uv run --locked python ../../scripts/run_eval.py --suite uc03-narration`          |
| Gọi model thật (cần `AGENT_*` trong `.env`) | thêm `--mode live`                                                                |
| So với lần chạy trước                         | thêm `--baseline ../../evals/results/baselines/<file>.json`                       |
| Đặt nhãn cho lần chạy                         | thêm `--label "truoc-khi-them-rerank"`                                            |
| Chỉ in tóm tắt, không ghi file                 | thêm `--no-write`                                                                 |
| Ghi vào file chỉ định                          | thêm `--output ../../<đường dẫn>.json`                                        |
| Coi suite chưa làm là trượt                   | thêm `--strict`                                                                   |

### Hai chế độ

- **`offline` (mặc định):** không gọi model hay dịch vụ ngoài, dùng mock và model giả lập. Nhanh, ổn định; dùng để kiểm code không bị hỏng.
- **`live`:** gọi model thật theo `AGENT_MODEL_PROVIDER` / `AGENT_MODEL`. Đây mới là chế độ **đo chất lượng agent** theo ngưỡng đề bài. Theo D-03, phải đặt tường minh provider và model đã ghim; UC-01 từ chối model alias trôi như `openrouter/free`. File kết quả ghi tên provider và model; **không bao giờ ghi API key**.

### Màn hình kết quả

UC-01 chỉ hỗ trợ `live`; chạy suite này với `--mode offline` sẽ hiện `SKIP`. Khi chạy live, suite hiện `PASS` nếu đủ case và đạt ngưỡng, hoặc `FAIL` kèm chỉ số chưa đạt. Lỗi thực thi và trace thiếu bằng chứng làm UC-01 thất bại độc lập với các metric nội dung. UC-01, UC-02 và UC-03 đang ở trạng thái `ready`; suite `planned` hiện `TODO` và chỉ tính là fail khi thêm `--strict`.

| Nhãn    | Nghĩa                                                                                                  |
| -------- | ------------------------------------------------------------------------------------------------------- |
| `PASS` | Đã chạy, đủ số case tối thiểu, đạt mọi ngưỡng                                              |
| `FAIL` | Đã chạy nhưng có ngưỡng không đạt hoặc thiếu case; cột "chi tiết" ghi lý do              |
| `TODO` | Suite `planned`, hoặc thiếu adapter / file đề / file đáp án. **Không tính là đạt.** |
| `SKIP` | Suite không hỗ trợ chế độ đang chạy                                                             |

| Mã thoát | Khi nào                                                                                |
| ---------- | --------------------------------------------------------------------------------------- |
| `0`      | Không có suite `FAIL` (suite `TODO` không làm hỏng, trừ khi có `--strict`) |
| `1`      | Có suite `FAIL`, hoặc có `--strict` và còn suite `TODO`                      |
| `2`      | Gõ sai lệnh hoặc sai tên suite / UC                                                 |

## 6. Đọc file kết quả

```jsonc
{
  "schema_version": "1.0.0",
  "label": "truoc-khi-them-rerank",
  "mode": "live",
  "started_at": "...", "finished_at": "...",
  "git": { "commit": "6380ddb…", "dirty": false },   // dirty = có thay đổi chưa commit
  "model": { "provider": "...", "model": "..." },   // null ở chế độ offline
  "summary": { "suites_passed": 1, "suites_failed": 0, "suites_not_ready": 6, "cases_total": 32, "cases_passed": 31, ... },
  "suites": [
    {
      "suite_id": "uc03-narration", "uc": "UC-03", "status": "passed",
      "thresholds": { "recall_at_5": { "min": 0.8 } },
      "metrics": {
        "case_count": 32, "passed": 31, "pass_rate": 0.9688,         // khung tự tính
        "mean_latency_ms": 2140.5, "p95_latency_ms": 3900.1,
        "total_tokens": 51200, "total_cost_usd": 0.42,
        "recall_at_5": 0.84, "citation_valid_rate": 1.0             // adapter trả ra
      },
      "threshold_failures": [],
      "cases": [
        { "case_id": "uc03-da-lat-crazy-house-year-vi-v1", "destination_id": "da-lat",
          "status": "pass", "failures": [], "latency_ms": 2010.3, "run_id": "…",
          "tokens": 1600, "scores": { "recall_at_5": 1.0, "language_match": true } }
      ]
    }
  ],
  "baseline_comparison": [ ... ]                                   // chỉ có khi dùng --baseline
}
```

- `failures` của một case cho biết vì sao trượt, ví dụ `language_mismatch` hoặc `exception:TimeoutError`.
- Khi một case gây lỗi, file chỉ ghi **tên loại lỗi**, không ghi nội dung lỗi (có thể chứa dữ liệu riêng tư hoặc cấu hình).
- Số liệu không đo được là `null`, không phải 0.
- `run_id` dùng để tra trace của case đó.

## 7. Regression: so sánh hai lần chạy

Đề bài yêu cầu chạy toàn bộ eval ít nhất 2 lần (bản đầu và bản cải tiến) và giải thích khác biệt.

1. Chạy bản đầu, lưu làm mốc:
   ```bash
     uv run --locked python ../../scripts/run_eval.py --all --mode live --label ban-dau \
     --output ../../evals/results/baselines/2026-12-01-ban-dau-live.json
   ```
2. Cải tiến agent (ví dụ thêm rerank cho UC-03).
3. Chạy lại và so với mốc:
   ```bash
   uv run --locked python ../../scripts/run_eval.py --all --mode live --label sau-rerank \
     --baseline ../../evals/results/baselines/2026-12-01-ban-dau-live.json
   ```
4. Màn hình in các chỉ số thay đổi (`Δ uc03-narration.recall_at_5: 0.72 → 0.84 (+0.12)`). File kết quả có đầy đủ bảng `baseline_comparison`.

## 8. Thêm bộ eval cho một UC

Ví dụ cho UC-03. Các UC khác làm tương tự; tên suite, đường dẫn và ngưỡng đã có sẵn trong `evals/suites.json`.

### Bước 1 — Viết đề (`evals/fixtures/uc03-narration.json`)

```json
{
  "version": "1.0.0",
  "cases": [
    {
      "case_id": "uc03-da-lat-crazy-house-year-vi-v1",
      "destination_id": "da-lat",
      "synthetic": true,
      "version": "1.0.0",
      "input": {
        "question": "Biệt thự Hằng Nga được xây năm nào?",
        "language": "vi",
        "mode": "short"
      }
    }
  ]
}
```

- `case_id` duy nhất, có tiền tố UC và hậu tố phiên bản (`-v1`). Đổi ý nghĩa một case thì tạo `-v2`, không sửa đè.
- Bắt buộc có `destination_id` và `synthetic: true`; thiếu thì khung từ chối chạy.
- Nội dung `input` do UC tự quyết.
- Phủ đủ loại case đề bài liệt kê cho UC đó, chia cho cả Đà Lạt và Nha Trang.

### Bước 2 — Viết đáp án (`evals/gold/uc03-narration.json`)

Key là `case_id`:

```json
{
  "uc03-da-lat-crazy-house-year-vi-v1": {
    "version": "1.0.0",
    "synthetic": true,
    "expected": {
      "relevant_doc_ids": ["crazy-house.vi"],
      "answerable": true,
      "language": "vi"
    }
  }
}
```

Nội dung `expected` do UC tự quyết, miễn hàm chấm ở bước 3 hiểu được.

### Bước 3 — Viết adapter

```bash
cp scripts/eval_harness/adapters/_template.py scripts/eval_harness/adapters/uc03_narration.py
```

Đổi tên class rồi điền 3 hàm:

| Hàm                                  | Việc phải làm                                                                                                                                                                                               | Không được làm                                 |
| ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------- |
| `run_case(case)`                    | Cho agent làm bài: gọi workflow thật (graph LangGraph hoặc endpoint qua `TestClient`) với `case["input"]`. Trả `CaseExecution` gồm kết quả thực tế, thời gian, `run_id`, token, chi phí. | Đọc file gold                                     |
| `score_case(case, execution, gold)` | So kết quả với `gold["expected"]`. Trả `(failures, scores)`: `failures` rỗng là đạt; `scores` là số liệu riêng của case (ví dụ `{"recall_at_5": 1.0}`).                               | Sửa kết quả thực tế cho khớp đáp án        |
| `summarize(results)`                | Gộp `scores` thành chỉ số của suite, **đặt tên trùng với khóa trong `thresholds`** (ví dụ `recall_at_5`).                                                                             | Tự điền 0 khi không đo được (trả `None`) |

Khung tự thêm các chỉ số chung: `pass_rate`, `mean_latency_ms`, `p95_latency_ms`, `total_tokens`, `total_cost_usd`. Có sẵn các hàm `rate`, `mean`, `percentile`, `recall_at_k` trong `scripts/eval_harness/metrics.py`.

Với mỗi case, khung luôn gọi theo thứ tự `run_case` → đọc gold → `score_case`. Test `test_gold_is_read_only_after_each_case_runs` giữ quy tắc này.

### Bước 4 — Đăng ký adapter

Trong `scripts/eval_harness/adapters/__init__.py`:

```python
from eval_harness.adapters.uc03_narration import Uc03NarrationAdapter

ADAPTER_FACTORIES: dict[str, AdapterFactory] = {
    "uc03_narration": Uc03NarrationAdapter,
}
```

### Bước 5 — Bật suite

Trong `evals/suites.json`, ở suite `uc03-narration`: đổi `"adapter": null` thành `"uc03_narration"` và `"status": "planned"` thành `"ready"`.

### Bước 6 — Chạy thử

```bash
cd apps/backend
uv run --locked python ../../scripts/run_eval.py --suite uc03-narration --mode live --no-write
```

Suite chuyển từ `TODO` sang `PASS` hoặc `FAIL`. Nếu `FAIL`, đọc cột chi tiết và `failures` từng case để sửa **agent**, không sửa đáp án.

## 9. Quy tắc bắt buộc

- Mọi case và đáp án là dữ liệu hư cấu (`synthetic: true`). Không đưa dữ liệu người dùng thật, tọa độ chính xác, JWT hay `approval_id` vào đề, đáp án hay file kết quả.
- Đáp án chỉ được đọc sau khi agent làm xong, và chỉ trong `score_case`.
- Mỗi case có `destination_id`. Không viết nhánh riêng cho từng thành phố trong adapter.
- Không sửa đáp án để case đang trượt thành đạt. Nếu đáp án sai thật, tạo phiên bản case mới (`-v2`) và ghi lý do.
- Không đổi ngưỡng trong `suites.json` để qua cổng.
- Số liệu không đo được thì để `null`, không thay bằng 0.
- Mỗi khi viết file eval, phải tuân thủ đúng các bước được hướng dẫn. Đảm bảo file chạy đúng với mục đích và yêu cầu được nêu bên trong docs/ (Ví dụ: có adapters, có fixtures, có gold...)

## 10. Câu hỏi thường gặp

**Chạy `--all` báo 0 trượt nhưng toàn `TODO`, vậy là đạt chưa?** Chưa. `TODO` nghĩa là chưa có bài kiểm tra. Trước khi chốt release, chạy với `--strict` để mọi `TODO` thành trượt.

**Chế độ live tốn tiền, có chạy ít case được không?** Dùng `--suite` hoặc `--uc` để chỉ chạy suite của mình.

**Kết quả live mỗi lần mỗi khác?** Đúng, vì model không trả lời giống nhau mỗi lần. Ghi lại model đã ghim, và khi so baseline thì so trên cùng model.

**Có dùng lại đề trong `evals/legacy/` được không?** Được tham khảo, nhưng phải viết lại thành file mới trong `evals/fixtures/` và `evals/gold/` theo định dạng ở mục 8, kiểm lại từng đáp án, và đổi `case_id` sang tiền tố của suite mới. Không trỏ `suites.json` vào file trong `legacy/`.
