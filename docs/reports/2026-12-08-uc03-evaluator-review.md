# UC03 — Tiếp thu review evaluator và GPU loader, 08/12/2026

## Phạm vi

Thay đổi trên nhánh `feat/ps2.2.7-uc03-hybrid-search-reranking`, xuất phát từ `0a5be37`. Chưa commit/push. Không đổi corpus, loader, chunking, embedding, các bước retrieval/ranking, generation, checker production, fixture/gold hoặc ngưỡng. Hoãn tối ưu tokenize và cải thiện độ đầy đủ của generation.

## Thay đổi

- Scorer/rubric `uc03-2.4.0`: bỏ hướng dẫn facts mâu thuẫn trong grounding; làm rõ diễn đạt tương đương, attribution/contrast trong completeness. Không có ngoại lệ dành riêng cho một case.
- Kết quả fact hợp lệ không được chấm lại để sửa định dạng. Lượt sửa excerpt dùng schema chỉ có `answer_spans`, không boolean, không gold; chỉ thay excerpt lỗi. False hợp lệ không được retry để tìm True. Excerpt vẫn sai sau một lượt sửa là assessment_error.
- `judge_error_details` ghi stage/code/attempts/invalid indices và mã model an toàn; không lưu message gốc hoặc provider payload. `judge_error` được giữ để tương thích; error mới có loại `AssessmentError`. Không thay cách tổng hợp metric: lỗi chấm vẫn làm benchmark chưa hoàn tất.
- Thêm public `CudaCrossEncoder.ensure_loaded()` đóng gói lock/load; CLI chuẩn bị model không truy cập private member nữa. Không đổi CUDA, revision, batch size, tokenizer hoặc scoring reranker.
- Bổ sung biến `RAG_RETRIEVAL_MODE` và ba giá trị vào backend AGENTS; đổi link artifact local không commit thành đường dẫn dạng chữ; đồng bộ decisions/spec/guide về protocol mới và trạng thái thử nghiệm.

## Kiểm thử

- 128 test liên quan UC03/eval/hybrid/reranker: đạt. Bao gồm kiểm tra sửa excerpt không thay boolean, không retry False, giới hạn sửa, chẩn đoán theo stage, không lộ exception message và public loader dùng lock/chuyển tiếp lỗi.
- Backend Ruff format/lint: đạt; mypy: đạt trên 274 file nguồn. Lint hai module eval thay đổi: đạt.
- Public CLI chuẩn bị model nạp cache thành công trên RTX 3050 6GB, CUDA/FP16.
- Script quét secret và Git whitespace check: đạt.
- Có cảnh báo AsyncMock chưa await từ test narration đã có; test vẫn đạt, không sửa logic planning trong đợt này.
- Không chạy toàn bộ CI/mobile/database integration hoặc benchmark live 36 câu sau thay đổi scorer.

## Kiểm tra trên output đã lưu

Artifact local, không commit: `evals/results/UC03-config123-frozen-judge-2.4.0-2026-12-08-221954.json`.

Chấm cùng các câu 07, 10, 12 của ba cấu hình, một lần mỗi output bằng cùng scorer 2.4.0. Cấu hình 1/2 dùng report lúc 03:21/03:27; cấu hình 3 dùng report lúc 21:51 ngày 08/12. Artifact lưu source path/hash, run_id và hash input cố định. Các report nguồn được xác minh không thay đổi. Không gọi retrieval, embedding hoặc generation; chỉ gọi model chấm.

| Output cố định | Cấu hình 1 | Cấu hình 2 | Cấu hình 3 |
| --- | --- | --- | --- |
| 07 — Người thiết kế Crazy House | Fact đạt | Fact đạt | Lỗi excerpt sau một lượt sửa |
| 10 — Con gà trên Nhà thờ Đà Lạt | Fact đạt | Fact đạt | Fact đạt |
| 12 — Kiến trúc Ga và Dinh III | Hai fact đạt | Hai fact đạt | Fact Dinh III chưa đủ: thiếu hai tầng |

8/9 output chấm được; grounding/citation/language của tám output này được judge công nhận. Case 07 cấu hình 3 có stage `excerpts`, code `invalid_answer_excerpt`, attempts=2, invalid_indices=[0]. Answer vẫn ghi đúng Đặng Việt Nga; lỗi là excerpt chứng minh do judge trả về, không tự kết luận answer sai. Không đủ dữ liệu cũ để xác nhận lần ValueError 2.3.1 có cùng nguyên nhân, nhưng lần này đã chẩn đoán được bước lỗi.

Kiểm tra tập con không phải kết quả benchmark 36/36. Không thay nhãn các report cũ hoặc ghép các case khác scorer để tuyên bố suite PASS. Cấu hình 3 vẫn thử nghiệm; release gate chưa được chứng minh và team quyết định merge.

## Tiếp theo — Scorer 2.5.0 chọn đoạn bằng ID

Người dùng duyệt thay model chép excerpt bằng chọn `supporting_segment_ids`. Eval đánh số dòng answer không rỗng và giữ offsets vào nguyên bản, không chuẩn hóa/viết lại text. Judge chọn ID; code tự tạo `fact_answer_spans` từ các lát cắt. ID là số nguyên strict, không âm, nằm trong phạm vi, không trùng; True cần nguồn hỗ trợ, False có list rỗng, citation-only không được dùng làm phát biểu. Một lần sửa ID tối đa, không có boolean hoặc gold trong lượt sửa, giữ các quyết định đã chấm.

Không đổi nội dung rubric 2.4.0, RAG production, generation prompt, gold, fixture hoặc threshold. Bản mới bỏ nguyên nhân lỗi model chép sai ký tự; judge vẫn có thể sai về ngữ nghĩa. Metadata mới gồm `fact_segment_ids`, `answer_segment_offsets`, `segment_id_corrections`.

### Kiểm thử 2.5.0

- 129 test liên quan: đạt, gồm thêm kiểm tra offsets/dấu tiếng Việt, CRLF, ID ngoài phạm vi, boolean/string giả ID, ID trùng, False không rỗng và citation-only.
- Backend Ruff format/lint và mypy (274 file nguồn), lint module scorer/adapter: đạt.
- Quét secret, Git whitespace check: đạt.
- Logic retrieval/ranking/generation/checker, gold/fixture/threshold không có diff. Không chạy toàn bộ CI/mobile/database integration. Chưa commit/push.

### Chấm lại đầy đủ output cố định của ba cấu hình

Chấm đủ 36 case/report bằng cùng scorer 2.5.0. Source được xác định trước lượt chấm: cấu hình 1 report 03:21, cấu hình 2 report 03:27, cấu hình 3 report 03:04 (lượt 35/36 hoàn chỉnh, không lỗi kỹ thuật). Không chọn lại output sau khi thấy điểm; không gọi retrieval/generation, không đổi report nguồn. Tối đa hai judge chạy đồng thời; không dùng thời gian chấm làm latency production.

| Bộ output nguồn | Kết quả chấm lại | Suite | Recall@5 / Citation / No-answer / Language / Injection |
| --- | --- | --- | --- |
| Cấu hình 1 — Dense | 36/36 | PASS | Cả năm = 1,00 |
| Cấu hình 2 — BM25 + RRF | 36/36 | PASS | Cả năm = 1,00 |
| Cấu hình 3 — BM25 + RRF + reranker | 36/36 | PASS | Cả năm = 1,00 |

Cả ba report mới có `benchmark_complete=true`, không lỗi thực thi/chấm/runner. Case 10 cấu hình 3 được judge mới đánh đủ ý trên chính answer cũ. Đây là **frozen regrade**, không phải kết quả một lần sinh mới hoặc bằng chứng mọi lượt chạy tương lai đều đạt.

Artifact local, không commit:

- `evals/results/UC03-config1-dense-2026-12-08-225242-frozen-regrade-2.5.0.json`
- `evals/results/UC03-config2-bm25-rrf-2026-12-08-225242-frozen-regrade-2.5.0.json`
- `evals/results/UC03-config3-bm25-rrf-rerank-2026-12-08-225242-frozen-regrade-2.5.0.json`

Provenance lưu path/hash nguồn, run_id gốc và hash input cố định từng case. Answer, citation, evidence và ranking không đổi; số latency/token/cost production được lấy từ source và ghi rõ, usage judge mới nằm trong `scores.judge`. Tổng hợp dùng registry case hiện hành và cùng hàm summarize/ngưỡng của harness. Bước tổng hợp đầu tiên của script kiểm tra thiếu khởi tạo registry đã được tính lại từ cùng các kết quả judge lưu sẵn, không gọi model hoặc thay quyết định chấm; có ghi `regrade.aggregation.recomputed_without_judge_calls=true`.

### Kiểm tra thêm report cấu hình 3 lúc 21:51

Không bỏ qua report mới hơn: chấm riêng ba output lỗi 07/10/12 bằng cùng scorer 2.5.0. Case 07 và 10 đạt, không còn lỗi excerpt. Case 12 vẫn `facts_correct=[true,false]` do answer không nói Dinh III có hai tầng; không dùng thông tin trong context để tự bổ sung vào answer khi chấm.

Artifact local: `evals/results/UC03-config3-latest-frozen-id-review-2.5.0-2026-12-08-225718.json`. Source và hash input được giữ nguyên. Không ghép ba case này vào report nguồn để đổi nhãn lượt live 33/36. Các kết quả lịch sử vẫn giữ nguyên; chưa có lượt live mới sau sửa scorer.
