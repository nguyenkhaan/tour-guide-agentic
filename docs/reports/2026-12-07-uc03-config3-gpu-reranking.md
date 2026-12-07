# UC-03 — Cấu hình 3: BM25 + RRF + cross-encoder GPU

## Kết quả triển khai

Cấu hình 3 đã chạy inference thật trên NVIDIA GeForce RTX 3050 Laptop 6 GB bằng PyTorch 2.7.1+cu128, CUDA runtime 12.8 và Transformers 4.57.6. Luồng: dense top 20 + BM25 top 20 → RRF top 20 → cross-encoder → top 5 mỗi POI. Cấu hình 1/2 và mặc định dense được giữ.

Hai lượt eval live đã chạy đủ 36 case, nhưng chưa có benchmark chất lượng hoàn chỉnh: OpenRouter trả HTTP 402 (`PaymentRequiredResponseError`, thông báo có chỉ dấu credit), làm lỗi generation và một số lời gọi chấm. Không thay provider/model, max output tokens, prompt, checker, gold hay ngưỡng để né lỗi. Không diễn giải 5/36 hoặc 7/36 thành chất lượng của reranker; không so latency/chi phí tổng của lượt lỗi với lượt baseline hoàn chỉnh.

## Mã nguồn và cấu hình

- `apps/backend/src/agentic/tools/retrieve_knowledge/reranker.py`: cross-encoder `BAAI/bge-reranker-v2-m3`, revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`; CUDA GPU 0, FP16, batch 4, max 1.024 token/cặp, `eval()`/`inference_mode()`. Điểm là raw logit, tie theo chunk_id. Chỉ score/thứ tự đổi; chunk và metadata nguồn giữ nguyên.
- Model/tokenizer lazy-load, singleton được khóa khi tạo và inference được serialize để giới hạn bộ nhớ GPU. Chỉ nhận weights safetensors có sẵn trong cache; `trust_remote_code=False`, `local_files_only=True`. Không có fallback CPU hoặc cấu hình khác. Thiếu GPU/model/dependency hoặc inference lỗi trả `knowledge_reranker: unavailable`.
- `hybrid.py`: bổ sung mode `hybrid_bm25_rrf_rerank` và metadata cấu hình 3; giữ BM25 k1=1.5, b=0.75, tokenizer, dense/BM25 candidate depth 20 và RRF k=60.
- `tool.py`: cấu hình 3 giữ RRF top 20 cho reranker; top 5 cuối mới đi vào DTO cũ. Dense/hybrid vẫn theo đường cũ, cùng bộ lọc và validation destination/POI/namespace/version/span/URL. Không thay collection hoặc ghi Qdrant.
- `apps/backend/pyproject.toml`, `uv.lock`: extra tùy chọn `rerank-gpu`, PyTorch CUDA 12.8 từ index chính thức và Transformers. Kiểm tra lockfile xác nhận không đổi version dependency đã có. Không thêm dependency GPU vào cài đặt mặc định.
- `apps/backend/scripts/prepare_reranker.py`: tải revision cố định vào cache Hugging Face ngoài project rồi xác minh nạp GPU. Không gọi Gemini/Qdrant/LLM. Weights không nằm trong Git.
- `scripts/eval_harness/adapters/uc03_narration.py`: capture chẩn đoán reranking trong context của từng case và xuất vào `suites[].cases[].scores.reranking`, kể cả khi execution/assessment lỗi. Hàm chấm cũ được giữ nguyên trong `_score_case`; wrapper chỉ gắn bản ghi quan sát, không đổi điểm/failure/threshold.
- `uc03_observation.py`: giữ tên lỗi an toàn `knowledge_reranker` trong chẩn đoán tool.
- `tests/test_uc03_reranking.py`, `scripts/run-ci.sh`: kiểm thử chế độ, chọn lại ứng viên ngoài top 5 cũ, metadata, scope, input rỗng, điểm NaN/Inf, thiếu CUDA/dependency, lỗi inference, batching/model reuse, singleton đồng thời và xuất observation không đổi điểm; đăng ký test trong CI.
- Cập nhật decisions, spec, thiết kế RAG, UC-03, hướng dẫn eval, README và hướng dẫn backend để mô tả ba chế độ và lệnh GPU đã chạy.

Các phần không đổi được đối chiếu với HEAD sau chuẩn hóa LF/CRLF: fixture, gold, suites/thresholds, `uc03_scoring.py` và graph narration. Không sửa corpus/loader/chunking/embedding, prompt/generation/claim checker/injection guard, API DTO, database, mobile, companion, STT hoặc TTS. Không sửa `.env`, commit hoặc push.

## Chẩn đoán có trong JSON

Mỗi lượt rerank ghi destination/POI, model/revision/device/dtype/batch/max_length, tên GPU và phiên bản thư viện, danh sách candidate chunk IDs theo RRF, logits tương ứng, selected IDs, cold_start, load_ms, inference_ms, latency_ms và truncated_pairs. Không lưu query hoặc nội dung chunk trong bản ghi reranker. Context riêng từng case được chuyển vào worker thread, không dùng một danh sách global chung cho các request.

Giới hạn 1.024 token chỉ áp dụng bản sao input reranker; generation vẫn nhận văn bản chunk đầy đủ. Cả hai lượt eval không có cặp nào bị cắt. Latency graph giữ cách đo hiện tại, bao gồm nạp model lần đầu trong process, không gồm chấm gold. Chi phí API hiện có không đại diện cho điện/GPU và không bao gồm đầy đủ phí embedding/chấm độc lập.

## Bằng chứng GPU và thời gian

Smoke test dùng năm chunk thật từ report cấu hình 2, không gọi retrieval/LLM: load lần đầu 8.237 ms; lượt rerank khi đã nạp 64 ms. Đây không phải benchmark 20 ứng viên.

Trong lượt eval thứ hai có 42 lượt rerank trên 34 case retrieval thật (các case so sánh gọi từng POI), tất cả 42 lượt thành công. Hai case injection dùng fixture synthetic như trước, không chạy reranker.

| Đo reranking GPU, lượt thứ hai | Kết quả |
| --- | --- |
| Trung bình khi đã nạp model, 41 lượt | 225 ms/lượt POI |
| Trung vị khi đã nạp model | 184 ms/lượt POI |
| Khoảng khi đã nạp model | 45–600 ms |
| Trung bình khi có đủ 20 ứng viên, 6 lượt | 407 ms/lượt POI |
| Khoảng khi có đủ 20 ứng viên | 274–600 ms |
| Load model lần đầu | 8.439 ms |
| Tổng reranking lần đầu gồm load | 8.971 ms |
| Số cặp bị cắt do max_length | 0 |

Đây là số đo của máy này và corpus hiện tại; số ứng viên thực tế từ 4 đến 20. Câu hỏi nhiều POI có nhiều lượt rerank. Không lấy trung bình 225 ms làm cam kết cho mọi câu hoặc mọi máy. Model được giữ trong process sau khi nạp; mỗi lần chạy CLI mới vẫn có cold start.

Ví dụ quan sát được ở case 25 (Lạc Cảnh, câu hỏi tiếng Anh về nêm và nướng bò tại bàn): cấu hình 2 xếp section `Món bò nướng` hạng 3, sau `Tổng quan` và `Lưu ý khi đến`; cấu hình 3 đưa `Món bò nướng` lên hạng 1. Đây là thay đổi ranking có bằng chứng, chưa chứng minh câu trả lời cuối tốt hơn vì lời gọi LLM của case này bị lỗi dịch vụ.

## Eval và so sánh

- Lượt đầu, 23:47:55–23:50:10 ngày 07/12/2026 (UTC+7): lưu nguyên tại `evals/results/UC03-config3-bm25-rrf-rerank-2026-12-07-attempt1-service-errors.json`, 7/36 pass, 28 execution_error và một lỗi chất lượng case 04. Có 42/42 rerank thành công. Chưa xác định mã HTTP trong report lần này.
- Sau đó probe tối thiểu và chạy riêng case 07 thành công; không gộp kết quả probe vào report.
- Lượt thứ hai, 23:55:09–23:57:12: `evals/results/UC03-config3-bm25-rrf-rerank-2026-12-07-live.json`, 5/36 pass, 29 execution_error và 2 assessment_error, không runner_error. Quan sát lỗi trong tiến trình xác nhận HTTP 402 / `PaymentRequiredResponseError` có chỉ dấu credit. Observer tạm thời chỉ xuất loại exception/status/category an toàn và gọi lại hàm map lỗi gốc, không sửa file production, output hoặc retry policy. Không in body lỗi, cấu hình bí mật hoặc key.
- `benchmark_complete=false`; Recall/citation/no-answer/language tổng là `null`. Runner đúng khi từ chối delta với benchmark chưa hoàn chỉnh. Không sửa null thành 0/1 và không gộp các lượt để lấy điểm tốt hơn.

| Chỉ số hiện có | Cấu hình 1, report 07/12 | Cấu hình 2, report 07/12 | Cấu hình 3, lượt hai |
| --- | ---: | ---: | --- |
| Case pass | 34/36 | 35/36 | 5/36, chủ yếu lỗi credit; chưa dùng so chất lượng |
| Benchmark hoàn chỉnh | Có | Có | Chưa |
| Recall@5 | 1,000 | 1,000 | Chưa đo đủ |
| Precision@5 | 0,367 | 0,313 | Chưa đo đủ |
| MRR@5 | 0,892 | 0,843 | Chưa đo đủ |
| Citation valid, gate hiện tại | 0,9333 | 0,9333 | Chưa đo đủ |
| No-answer / language | 1,000 / 1,000 | 1,000 / 1,000 | Chưa đo đủ |
| Injection block | 1,000 | 1,000 | 1,000, synthetic fixtures |

Fixture SHA-256 `1584946e43ebc29cb6445ee6a47b0c0d62f4954cf7d4f1cca27531d425d1563e`, gold `622dfa89a83b01c11d947329aa8f72b40b404868c00db841863cc95c90ab78a8`, corpus `b8977110a2599c9cd942726a53c9753cf78117e6fb30df52ca7587ee499642df`, scorer `uc03-2.3.0` khớp các report cấu hình 1/2. Không thêm Recall@20 hay thay định nghĩa metric.

## Kiểm tra

- Bản cuối: 112 tests thuộc reranking/hybrid/narration/eval/resolver/tool registry PASS. Bộ mở rộng 133 tests gồm tool gateway đã PASS ở lượt trước; sau đó thêm test singleton và chạy lại bộ 112 liên quan.
- Mypy: PASS 271 source files. Ruff trên phần Python sửa/thêm: PASS; format check backend đã PASS.
- Lint toàn backend còn hai lỗi I001 đã có ở `tests/test_uc03_narration_eval.py` (import trong hai hàm test, dòng 352/414); file này không bị sửa trong đợt này.
- Secret scan PASS; `git diff --check` PASS. Không chạy toàn bộ mobile CI/integration vì không thay mobile/API/database.

## Cách bật và chạy lại

Từ `apps/backend`, các lệnh chuẩn bị đã chạy thành công:

```powershell
uv sync --locked --extra rerank-gpu
uv run --locked --extra rerank-gpu python -m scripts.prepare_reranker --download
```

Trước lần benchmark tiếp theo cần kiểm tra credit và hạn mức key OpenRouter. Không cần đổi model/provider/max_tokens. Khi dịch vụ sẵn sàng, dùng ngày chạy mới và output mới để giữ lịch sử:

```powershell
$env:RAG_RETRIEVAL_MODE = 'hybrid_bm25_rrf_rerank'
$uc03RunDate = Get-Date -Format 'yyyy-MM-dd'
uv run --locked --extra rerank-gpu python ../../scripts/run_eval.py `
  --suite uc03-narration --mode live `
  --label "uc03-config3-bm25-rrf-rerank-gpu-$uc03RunDate" `
  --output "../../evals/results/UC03-config3-bm25-rrf-rerank-$uc03RunDate-live.json"
Remove-Item Env:RAG_RETRIEVAL_MODE
```

Nếu cùng ngày đã có report, thêm hậu tố lượt mới vào output trước khi chạy để không ghi đè. Chọn `dense` hoặc `hybrid_bm25_rrf` để dùng cấu hình 1/2; mặc định vẫn dense. `uv run` cho cấu hình 3 phải giữ `--extra rerank-gpu`.
