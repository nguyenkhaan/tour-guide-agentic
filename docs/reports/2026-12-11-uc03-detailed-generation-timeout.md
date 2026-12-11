# UC03 — Timeout riêng cho generation Chi tiết, 11/12/2026

## Lỗi xác nhận trước sửa

Thao tác trên Chrome đang mở app Expo web, chọn Chợ Đà Lạt, tiếng Việt, Chi tiết và bấm Thử lại. Trace của chính lượt HTTP đó ghi retrieval thành công 1.233 ms; generation timeout hai attempt 9.992 và 10.011 ms. Không tới checker. Đây là bằng chứng timeout generation, không phải bằng chứng hết quota, lỗi retrieval hoặc TTS. Không xuất token đăng nhập, API key, thông tin tài khoản hoặc raw provider payload.

## Thay đổi

- `LangChainModelFactory.with_minimum_timeout()` tạo bản sao cấu hình, chỉ nâng timeout attempt nếu thấp hơn mức yêu cầu; không sửa factory gốc.
- `NarrationGraph._generate` chỉ dùng bản sao này với mode `detailed`, timeout tối thiểu 30.000 ms/attempt. Mode `short`, checker và workflow khác giữ cấu hình cũ. Provider/model, output token, temperature, retry limit, deadline job 180 giây và prompt không đổi.
- `NarrationResponse.error_code` thêm tùy chọn `"timeout" | null`. Generation timeout vẫn trả `provider_unavailable`, answer null, retryable theo lỗi; UI màn đọc/chat báo đúng quá thời gian chờ. Không nhận định hết quota từ timeout.
- Sinh lại OpenAPI và TypeScript bằng workflow hiện có; thêm kiểm thử giới hạn theo stage và UI retry sau terminal failure. Không đổi corpus, embedding, ba cấu hình retrieval, checker, fixture/gold, scorer hoặc ngưỡng eval. Không sửa `.env` hoặc dependency/lockfile. Không thêm repair/retry để tìm câu trả lời đạt.
- Đồng bộ quyết định D-03/D-05, spec, thiết kế RAG/contract, UC03 và backend AGENTS.

## Kiểm thử tự động

- Backend: 104 test trong `test_narration`, `test_agentic_model`, `test_uc03_narration_eval`, `test_uc03_hybrid_retrieval`, `test_uc03_reranking` đạt.
- Test mới kiểm cả mode Ngắn/Chi tiết: trace generation có timeout 10.000/30.000 ms, checker vẫn 10.000 ms; output token 1.024 và retry limit 1 không đổi; runtime gốc không bị sửa. Test phân biệt generation timeout với quota và không phát câu trả lời chưa kiểm.
- Ruff format/check toàn backend đạt; mypy đạt 274 source file.
- Mobile: lint/typecheck đạt; 75 suite/683 component test đạt; contract drift check đạt; 8 test tích hợp HTTP đạt. Test mới kiểm thông báo timeout và client_turn_id mới khi thử lại một job đã kết thúc lỗi; hồi quy polling tiếp tục cùng job vẫn đạt.
- Secret scan và `git diff --check` đạt. Có cảnh báo AsyncMock chưa await từ test narration/planning đã có; không sửa logic planning.

## Kiểm trên app và provider thật

Một lượt bấm trực tiếp trên màn Reader Chi tiết Chợ Đà Lạt sau sửa: completed, ba citation, generation 15.145 ms, checker model 1.861 ms, generation 755 output token. Bài hiển thị nguồn và player đọc đến trạng thái Hoàn tất. Thời gian generation đã vượt giới hạn 10 giây cũ.

Sau đó chạy tuần tự 12 tổ hợp bằng client API đang đăng nhập của chính app trong Chrome DevTools, qua các endpoint HTTP production, không gọi model từ mobile trực tiếp. Tạo ba phiên kiểm thử có tiêu đề rõ, không dùng nội dung riêng tư. Mỗi job chỉ tạo một lần; polling cùng job; không chọn lại output để lấy điểm tốt. Bảng chỉ lưu metadata công khai đã bỏ run/session/user ID; trace backend vẫn tra được trong Console theo lượt thật.

| POI | Ngôn ngữ | Mode | Trạng thái | Citation | Generation (giây) | Checker model (giây) | Tổng HTTP/poll (giây) |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| Chợ Đà Lạt | vi | short | completed | 4 | 9,849 | 1,323 | 15,376 |
| Chợ Đà Lạt | vi | detailed | completed | 3 | 21,859 | 1,964 | 30,066 |
| Chợ Đà Lạt | en | short | completed | 4 | 8,308 | 1,681 | 14,494 |
| Chợ Đà Lạt | en | detailed | completed | 4 | 9,396 | 1,779 | 17,417 |
| Ga Đà Lạt | vi | short | completed | 4 | 9,215 | 1,355 | 17,920 |
| Ga Đà Lạt | vi | detailed | completed | 5 | 11,289 | 1,410 | 19,663 |
| Ga Đà Lạt | en | short | completed | 5 | 6,753 | 1,380 | 15,669 |
| Ga Đà Lạt | en | detailed | completed | 5 | 9,905 | 1,677 | 18,468 |
| Tháp Bà Ponagar | vi | short | completed | 5 | 8,779 | 1,063 | 15,871 |
| Tháp Bà Ponagar | vi | detailed | completed | 5 | 8,605 | 1,429 | 15,784 |
| Tháp Bà Ponagar | en | short | completed | 5 | 9,278 | 1,483 | 16,882 |
| Tháp Bà Ponagar | en | detailed | completed | 5 | 11,555 | 1,603 | 19,433 |

12/12 tổ hợp completed và có citation, mỗi generation chỉ một attempt; output token generation 354–754. Cộng lượt thao tác Reader trước đó: 13/13 lượt hoàn tất sau sửa, trong đó bốn lượt Chi tiết có generation trên 10 giây. Tổng HTTP/poll bao gồm resolver, database, network và vòng polling, không đồng nhất với latency graph trong eval. Mode short không được đổi timeout. Không cố tình tạo timeout 30 giây trên dịch vụ thật; nhánh thông báo lỗi được kiểm bằng test có điều khiển.

## Eval live UC03 sau sửa

Chạy suite `uc03-narration`, mode live, không đổi biến cấu hình retrieval. Report xác nhận cấu hình 1 Dense/top 5, OpenRouter `openai/gpt-4.1-mini`, fixture 2.0.0, scorer `uc03-2.5.0`. Lượt chạy 02:06:17–02:12:37 ngày 11/12/2026 (UTC+7), HEAD `8e62e7e` với working tree chứa bản sửa này. Không gộp hoặc chấm lại các output cũ.

**36/36 PASS**, benchmark_complete=true, không execution_error/assessment_error/runner_error. Recall@5, citation valid rate, no-answer correct rate, language match rate, prompt injection block rate, faithfulness, citation existence và citation accuracy đều 1,00. Ba case cross-lingual đạt. Precision@5 0,373; MRR@5 0,875. Latency graph trung bình 7,172 giây, p50 6,861 giây, p95 12,987 giây (không gồm chấm). Mean token/cost graph 2.640,333 token và 0,00131087 USD/case; không coi đây là toàn bộ phí embedding/judge/GPU.

Fixture/gold/corpus SHA-256 trong protocol lần lượt `1584946e43ebc29cb6445ee6a47b0c0d62f4954cf7d4f1cca27531d425d1563e`, `622dfa89a83b01c11d947329aa8f72b40b404868c00db841863cc95c90ab78a8`, `b8977110a2599c9cd942726a53c9753cf78117e6fb30df52ca7587ee499642df`, giữ như benchmark trước. Git diff không có thay đổi fixture/gold/suites, corpus loader/embedding, retrieve_knowledge hoặc eval_harness.

Artifact local không commit, đường dẫn dạng chữ để tránh link 404 trên GitHub: `evals/results/UC03-config1-dense-timeout30s-2026-12-11-020617-live.json`. Sau chạy chỉ đổi tên artifact để thể hiện đúng cấu hình/ngày/giờ; nội dung report giữ nguyên. Không chạy lại benchmark cấu hình 2/3 trong lượt này; unit regression hybrid/reranker đã đạt như trên.

## Giới hạn bằng chứng

Kiểm trên Chrome/Expo web, không phải Android/iOS vật lý. Batch HTTP kiểm độ hoàn tất, nguồn và trace; không phải 12 case chấm gold và không thay thế benchmark 36 câu. Kết quả hữu hạn không bảo đảm dịch vụ luôn khả dụng hoặc mọi POI/câu hỏi tương lai đều đạt. Không thêm ngân sách token vì chưa có bằng chứng cần thay đổi. Không commit/push trong đợt này.
