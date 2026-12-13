# Đồng bộ eval terminal và dashboard ngày 12/12/2026

## Vấn đề

Report local `evals/results/20261211-174616-live.json` có 36 case UC03 được chấm pass nhưng suite failed: các metric bắt buộc null, benchmark_complete=false. Dashboard tạo adapter mới trong worker nhưng không gọi load_cases() trên instance này; bộ phân nhóm case và điểm đến trong Uc03NarrationAdapter còn rỗng. Dashboard còn thiếu điều kiện của CLI: bất kỳ case UC03 trượt hoặc chưa chấm đều làm suite failed, dù metric số học đạt.

## Thay đổi

- `scripts/eval_harness/runner.py`: CLI và dashboard cùng gọi run_suite; runner thực hiện preflight, load_cases trên adapter chạy thật, chọn case, execution, đọc gold sau execution, score_case, tổng hợp metric và kiểm ngưỡng. Tách run_case/summarize_suite để giữ một implementation. Callback bắt đầu/kết thúc case chỉ cập nhật tiến độ.
- `operations_service.py`: loại bỏ bản sao execution/scoring/aggregation trong worker. Giữ job nền, polling, snapshot PostgreSQL và giới hạn một job đang chạy. Preflight/not-ready failure vẫn hoàn tất trạng thái tiến độ với lỗi rõ ràng.
- `scripts/run_eval.py`: --case-id ưu tiên case đăng ký trong suites.json, sử dụng mode được chọn và runner chung; ID cũ không có trong registry vẫn dùng legacy. Một case là chẩn đoán, không ghi report nghiệm thu toàn suite.
- Bổ sung test đối chiếu toàn bộ SuiteResult CLI/dashboard bằng adapter UC03 thật ở phần nạp/tổng hợp, thay execution và assessment bằng dữ liệu điều khiển. Kiểm 36 case pass, một case trượt dù metric số học đạt, preflight lỗi, exception được che nội dung, tiếp tục case sau và chạy một case không xuất report suite. Test CLI kiểm chọn case và thứ tự run trước gold.
- Đưa test_eval_history vào danh sách CI; cập nhật spec, hướng dẫn eval và README dashboard.

## Phạm vi giữ nguyên

Không sửa pipeline RAG, retrieval Dense/BM25/RRF/reranker, prompt, checker, corpus, fixture, gold, scorer, suites.json hoặc ngưỡng. Không sửa schema HTTP/database hoặc credentials. Hai thay đổi dashboard/bun.lock và phần hướng dẫn Bun trong README đã có từ đợt sửa tương thích Bun trước đó.

## Diễn giải kết quả

Job completed nghĩa là execution đã kết thúc; kết quả nghiệm thu lấy từ suite status/threshold_failures trong report. Suite vẫn phải fail nếu thiếu metric, thiếu case hoặc vi phạm cổng hiện có. Chạy lại model live không bảo đảm output/điểm giống hệt lần trước; chỉ có cùng input, mode và cấu hình mới là phép so sánh phù hợp. CLI --all liệt kê cả not_ready/skipped, nút chạy tất cả Ready của dashboard chỉ thực thi các suite phù hợp mode.

Report cũ được giữ nguyên, không chấm lại hoặc sửa lịch sử để biến failed thành passed. Report live mới được ghi riêng theo cơ chế dashboard, đường dẫn kết quả local không commit.

## Xác minh live

Gửi một yêu cầu chạy toàn suite UC03 qua API mà dashboard sử dụng, mode live, cấu hình Dense/top 5, OpenRouter `openai/gpt-4.1-mini`. Chạy 02:09:25–02:21:23 ngày 12/12/2026 (UTC+7). Report local: `evals/results/20261211-190925-live.json` (tên tự động theo UTC của dashboard).

- Case: 36/36 pass; suite passed; threshold_failures rỗng; benchmark_complete=true.
- Recall@5, citation_valid_rate, no_answer_correct_rate, language_match_rate, prompt_injection_block_rate, faithfulness, citation_existence và citation_accuracy đều 1,0.
- Precision@5 0,373; MRR@5 0,875; mean graph latency 8,343 giây, p50 7,966 giây, p95 16,382 giây. Latency không gồm bước chấm.
- Không execution_error, assessment_error hoặc runner_error. Ba case cross-lingual đều đạt.
- Tổng model usage được ghi nhận: 95.089 token, 0,0475132 USD; không coi là toàn bộ phí embedding/judge hoặc vận hành.
- Fixture/gold/corpus hash và scorer uc03-2.5.0 giữ nguyên protocol.

Nạp chính 36 CaseResult đã lưu và chạy summarize_suite từ terminal, không gọi lại model hoặc chấm lại: toàn bộ SuiteResult bằng đúng đối tượng suite trong report dashboard, bao gồm metric, trạng thái và threshold_failures. Đây là đối chiếu cùng dữ liệu, không giả định hai lượt LLM độc lập phải sinh đáp án giống nhau.

CLI chạy riêng `uc02-da-lat-standard-v1` ở mode offline: pass, execution_kind=workflow_fixture, 67 trace event. Không xuất report toàn suite cho lượt case đơn này.

Test API dashboard được bổ sung override sessionmaker của kho lịch sử eval bằng FakeDatabase, vì override HTTP get_db không bao phủ session riêng của lịch sử. Không cần database thật cho test offline này; không đổi persistence production.

Khi chạy chung các module, test contract phát hiện thứ tự enum lodging_mode khác nhau do import/cache Literal (`none, auto, selected` và `auto, none, selected`), dù cùng tập giá trị. Test so sánh OpenAPI chuẩn hóa riêng thứ tự thành viên enum, không sửa schema được xuất hoặc runtime DTO; vẫn bắt thay đổi thành viên, kiểu và các trường khác. Có test trực tiếp bảo đảm khác biệt thực vẫn bị phát hiện và schema đầu vào không bị sửa. Đây là kiểm thử contract, không phải scorer hoặc gold của eval.

## Kiểm tra cuối

- 128 test trong test_eval_harness, test_eval_history, các adapter UC01/02/03/04/06/07, safety_attacks, community_ops_api và community_ops_contract: đạt, không bỏ qua.
- Backend Ruff format/check đạt; mypy đạt 274 source file. Hai script runner/CLI ngoài backend cũng đạt Ruff format/check.
- Secret scan đạt; quét bổ sung các file thay đổi không phát hiện credential/JWT/private key hoặc URL chứa thông tin đăng nhập mới; git diff --check đạt.
- Đọc `/api/admin/evals/latest` qua proxy dashboard: HTTP 200, 36/36, uc03-narration passed.
- Không commit/push; không sửa các report cũ. Lượt live mới dùng cấu hình 1 Dense, không chạy lại live cả ba cấu hình retrieval hoặc toàn bộ UC.
