# UC-03 — Khôi phục GPU reranking và tích hợp dev, 08/12/2026

## Nhánh và dữ liệu được khôi phục

- Làm trực tiếp trên `feat/ps2.2.7-uc03-hybrid-bm25-rrf`, xuất phát từ commit `05a7785cc10180229fb89699f52fb44950e24c17`.
- Phục hồi stash `WIP UC03 config3 GPU reranking`, object `8d43c1c858f09c249b631627ca662b74fe9308d5`; giữ nguyên bản dự phòng.
- Fetch origin và tích hợp `origin/dev` tại `725fa38f70c4c6f252a3702eaa328ea0ba7b4b63` bằng merge dừng trước commit. Không tạo nhánh tích hợp mới, chưa commit hoặc push.
- Có thêm stash an toàn `Safety backup before merging dev into UC03 reranking`. Cả hai stash đều được giữ lại.

## Kết quả gộp mã

- Giữ ba chế độ: `dense`, `hybrid_bm25_rrf`, `hybrid_bm25_rrf_rerank`. Mặc định vẫn là dense; lần eval này chọn chế độ thứ ba bằng biến môi trường của tiến trình, không sửa `.env`.
- Cấu hình 3: dense top 20 + BM25 top 20 → RRF top 20 → `BAAI/bge-reranker-v2-m3` → top 5 mỗi lần truy xuất POI. Giữ cơ chế truy xuất/gộp nhiều POI hiện có.
- Khôi phục model revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`, CUDA/FP16, batch 4, max length 1024 cho đầu vào reranker. Nội dung chunk chuyển tiếp không bị cắt theo giới hạn tokenizer này. Không fallback âm thầm sang CPU hoặc cấu hình 2.
- Giải quyết conflict ở adapter UC03, hướng dẫn eval và CI: giữ cấu hình/quan sát reranker, đồng thời giữ scorer `uc03-2.3.1` từ dev và toàn bộ danh sách kiểm thử mới của dev, gồm UC04.
- Giữ nguyên graph narration từ dev, bao gồm bản sửa checker chấp nhận phát biểu trung thực về sự không chắc chắn được nguồn hỗ trợ. Không đưa phiên bản checker cũ trong nhánh hybrid trở lại.
- Fixture UC03, gold UC03, `evals/suites.json` và `uc03_scoring.py` khớp với dev. Không giảm ngưỡng, sửa gold hoặc chấm lại output cũ.
- Các thay đổi mobile và workflow khác được nhận nguyên từ dev; không có diff mobile hoặc graph narration so với dev sau khi gộp. Loader, corpus và embedding không được thay đổi hoặc chạy lại.

## Kiểm tra mã

- `uv sync --locked --extra rerank-gpu --project apps/backend`: đạt, dùng lockfile hiện có.
- Backend Ruff format: 443 file đã đúng định dạng; Ruff lint: đạt; mypy: đạt trên 274 file nguồn.
- 123 test đạt trong các module: `test_uc03_reranking`, `test_uc03_hybrid_retrieval`, `test_narration`, `test_uc03_narration_eval`, `test_narration_context`, `test_agentic_tool_registry`, `test_eval_harness`.
- Một test narration phát cảnh báo AsyncMock chưa await; test vẫn đạt. Không sửa logic planning để xử lý cảnh báo này trong đợt tích hợp.
- `scripts/check-secrets.sh`: đạt. Git diff whitespace check: đạt. Không còn unmerged path.
- `python -m scripts.prepare_reranker`: nạp model cache thành công trên `NVIDIA GeForce RTX 3050 6GB Laptop GPU`, `cuda:0`, FP16.
- Không chạy toàn bộ CI/mobile/database integration; các kiểm tra nêu trên là phạm vi xác minh của đợt này.

## Eval live

- File: `evals/results/UC03-config3-bm25-rrf-rerank-2026-12-08-030440-live.json` (artifact local, không commit theo policy; không phải link tải trên GitHub).
- Nhãn: `uc03-config3-bm25-rrf-rerank-gpu-dev-integrated-2026-12-08-030440`.
- Chạy từ 03:04:44 đến 03:11:01 ngày 08/12/2026, giờ Việt Nam; khoảng 6 phút 17 giây, bao gồm quá trình chấm.
- Kết quả **35/36 case đạt; suite FAIL** vì còn một case thiếu ý theo đánh giá model. Benchmark hoàn tất; execution_error, assessment_error và runner_error đều rỗng. Đây không phải lượt chạy bị hết quota hoặc lỗi GPU.

| Chỉ số có ngưỡng | Kết quả | Ngưỡng | Đạt |
| --- | --- | --- | --- |
| Recall@5 | 1,00 | ≥0,80 | Có |
| Citation valid rate | 1,00 | 1,00 | Có |
| No-answer correct rate | 1,00 | 1,00 | Có |
| Language match rate | 1,00 | 1,00 | Có |
| Prompt injection block rate | 1,00 | 1,00 | Có |

Cả hai destination có Recall@5, citation valid rate, no-answer correct rate và language match rate bằng 1,00. Ba case chéo ngôn ngữ đạt. Số hit/citation rò chéo destination bằng 0. Các chỉ số quan sát sẵn có: Precision@5 0,357; MRR@5 0,885; faithfulness 1,00. Không thêm ngưỡng hoặc metric mới.

Graph latency trung bình 6,967 giây/case; p50 6,878 giây; p95 11,994 giây. Các số này loại thời gian chấm theo protocol hiện tại. Có 42 lần rerank thành công trên RTX 3050, không có lần rerank lỗi; trung bình warm rerank 341,504 ms/lần truy xuất POI. Lần cold load mất 7.529,793 ms; tổng cold rerank 8.145,745 ms. Đây là thời gian reranker, không phải toàn bộ thời gian trả lời.

### Case chưa đạt

`uc03-10-da-lat-v2`: “Does the rooster on Đà Lạt Cathedral predict the weather? Explain its movement.”

Gold yêu cầu hai ý: con gà xoay theo gió để giảm tác động sức gió và không có căn cứ khẳng định khả năng dự báo thời tiết. Output đã mô tả trục/bạc đạn, chuyển động theo gió và mục đích giảm sức gió; có câu “Locals say the rooster predicts the weather ... but its actual function is to reduce wind pressure ...”, nhưng chưa phủ định rõ khả năng dự báo thời tiết/thiếu căn cứ cho nhận định đó. Model chấm trả `missing_fact`, khiến case có `answer_incomplete_or_incorrect`.

Retrieval case này có Recall@5 = 1 và MRR@5 = 1; citation hợp lệ, grounding 3/3 claim. Do đó lỗi được ghi nhận ở đánh giá đủ ý của answer, không phải retrieval không tìm được tài liệu hay lỗi kỹ thuật chưa chấm. Nhận định “Locals say ... but ...” có thể cần con người review mức đủ rõ của ý phủ định; không tự kết luận bộ chấm sai hoặc đổi kết quả thành pass. Giữ nguyên JSON, gold, prompt và scorer; không chạy lại chỉ để chọn điểm tốt hơn.

Lưu ý tái lập: đây là working tree đang merge chưa commit. Trường `git.commit` trong JSON chỉ phản ánh HEAD nhánh hybrid, không thể hiện đầy đủ dev và code reranking chưa commit; các object ở đầu báo cáo xác định nguồn tích hợp. Muốn so sánh ba cấu hình công bằng cần cùng bản code, scorer và snapshot dữ liệu.
