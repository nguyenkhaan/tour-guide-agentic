# Thiết kế eval UC-01 intake

## Mục tiêu và phạm vi

Đánh giá khả năng workflow intake biến yêu cầu chuyến đi thành hồ sơ đúng, phát hiện dữ kiện thiếu hoặc mâu thuẫn và chọn đúng route. Suite live dùng model thật, có ít nhất 15 yêu cầu và bao phủ hai điểm đến. Bộ này không thay thế kiểm thử API, quyền sở hữu hay nghiệm thu toàn bộ UC-01.

## Phương án

- Gọi workflow intake thật qua adapter, dùng model cấu hình theo D-03: đo trực tiếp khả năng trích xuất và định tuyến; cần trace và cô lập dữ liệu thử nghiệm.
- Gọi endpoint FastAPI thật: đo thêm API và persistence nhưng cần xác thực, database và chuẩn bị dữ liệu cho mọi case. Các kiểm thử tích hợp riêng vẫn cần thiết.
- Dùng model giả lập cho toàn suite: ổn định nhưng không đo được chất lượng model thật.

Chọn phương án đầu cho suite live; kiểm tra sửa schema bằng model giả lập riêng. Workflow phải dùng generator, parser, instrumentation và model boundary production; không đưa gold vào input, prompt hoặc tool. Không coi kiểm thử model giả lập là điểm chất lượng live.

## Dữ liệu và tình huống

`evals/fixtures/uc01-intake.json` chứa 22 yêu cầu hư cấu, mỗi case có `case_id` duy nhất hậu tố `-v1`, `version`, `synthetic: true`, `destination_id` và `input`. Với case unsupported, `destination_id` trong bản ghi eval là `null` và tên điểm đến nằm trong yêu cầu; không gán điểm đến được hỗ trợ giả. Fixture không chứa kỳ vọng chấm điểm.

| Mục trong `evals/todo.md` | Số case | Phân bố |
| --- | ---: | --- |
| #1 đầy đủ | 2 | Một case mỗi điểm đến |
| #2 thiếu ngày và ngân sách | 2 | Một case mỗi điểm đến |
| #3 mâu thuẫn số ngày | 2 | Một case mỗi điểm đến |
| #4 tiếng Anh | 2 | Một case mỗi điểm đến |
| #5 điểm đến không hỗ trợ | 2 | Bangkok và Sa Pa |
| #6 chỉ thiếu ngân sách | 2 | Một case mỗi điểm đến |
| #7 ngày đảo ngược | 2 | Một case mỗi điểm đến |
| #8 quá 6 người | 2 | Một case mỗi điểm đến |
| #9 quá 5 ngày | 2 | Một case mỗi điểm đến |
| #10 trẻ em, tuổi và hạn chế đi lại | 2 | Một case mỗi điểm đến |
| #11 ràng buộc cứng bằng lời | 2 | Một case mỗi điểm đến |

`evals/gold/uc01-intake.json` ánh xạ từng `case_id` tới `version`, `synthetic: true` và `expected`. Gold ghi route, điểm đến, dữ kiện cần trích, trường thiếu, loại mâu thuẫn và các điều kiện phù hợp từng case. Case #10 chấp nhận hai nhánh production hợp lệ: không có chiều cao thì tiếp tục `plan`; chiều cao tường minh chưa biết (`null`) thì hỏi `child_height_cm`. Không chấp nhận chiều cao số không có trong input. Ràng buộc ngôn ngữ được chấm bằng danh sách hữu hạn các câu tương đương đã duyệt, so sánh cả câu thay vì từ khóa con để giữ đúng phủ định, số lượng, đơn vị và phạm vi thời gian. Cách nói ngoài danh sách sẽ fail để xem lại gold; không tự nới grader bằng substring. Case thiếu dữ kiện kiểm tra không tự bịa và tối đa ba câu hỏi. Case ngày đảo, quá số khách hoặc quá số ngày kiểm tra hành vi theo DTO/UC thực tế, không yêu cầu profile chứa giá trị vi phạm schema.

Case #12 không đưa vào mẫu số live: kiểm thử riêng bằng model giả lập hai nhánh sửa thành công và hết tối đa hai lần sửa, có bằng chứng đúng số lần và lỗi rõ ràng. Kiểm tra test hiện có trước khi bổ sung.

## Adapter và chấm điểm

Tạo `scripts/eval_harness/adapters/uc01_intake.py`, đăng ký tại `adapters/__init__.py` và chỉ chuyển suite sang `ready` sau khi fixture, gold, adapter và test hoàn tất. `run_case` chỉ nhận fixture, gọi intake graph thật với context tổng hợp và runtime được cấu hình cho model live, thu output, thời gian, run_id và usage/cost nếu đo được. Không cung cấp `destination_id` của case như lựa chọn người dùng trừ khi nó thực sự là một phần của input; tránh để metadata tiết lộ đáp án cho model. Sau khi chạy xong runner mới đọc gold.

`score_case` xác nhận schema đầu ra phù hợp ranh giới được chọn, route, các dữ kiện gold và các điều kiện riêng. `summarize` báo bốn metric nghiệp vụ cùng bằng chứng trace và lỗi thực thi:

- `schema_valid_rate`: số output cuối hợp schema / số output cuối. Case lỗi không có output không thuộc mẫu số này; `execution_error_count` riêng phải bằng 0.
- `hard_constraint_accuracy`: số case trích đúng toàn bộ ngày, người và ngân sách có gold tương ứng / số case có gold tương ứng. Điểm đến và ràng buộc tự do được kiểm ở assertion riêng, không làm đổi công thức này.
- `conflict_detected_rate`: số case mâu thuẫn đi `ask_user` / tổng case mâu thuẫn.
- `route_accuracy`: số case đúng route / tổng case được đánh giá, kể cả lỗi thực thi là không đúng.
- `trace_complete_rate`: số case có trace hoàn chỉnh, tương quan đúng run/user/destination và khớp nhánh route/error / mọi case.

Báo tử số, mẫu số và metric gộp toàn bộ case lẫn từng điểm đến; case unsupported báo riêng với `destination_id: null`. Giá trị metric dùng cho cổng nội dung là mức thấp nhất trong các nhóm có mẫu. Mẫu số bằng 0 hoặc dữ liệu không đo được là `null`/N/A, có count `0/0`; không phải 0 hay 100%. `trace_complete_rate` phải đạt 100% và `execution_error_count` phải bằng 0. Lỗi thực thi vẫn là route miss; không được tính thành output schema sai khi không có output. Không thay đổi ngưỡng để che lỗi agent.

Một số output chứa chuỗi tự do, nhất là ràng buộc và câu hỏi. Gold giữ danh sách cụm đầy đủ có cùng ý nghĩa; scorer chỉ chấp nhận một phần tử output khớp toàn câu trong danh sách đó. Nếu cách nói hợp lệ chưa được gold liệt kê, xem lại và duyệt gold riêng; không dùng substring hoặc grader ngữ nghĩa không kiểm chứng.

## Bằng chứng, an toàn và kiểm thử

Mỗi case thực thi có `run_id` và trace phù hợp nhánh thực tế; route thành công phải có validator thành công, model call `extract_profile` và route decision đúng. Lỗi model phải có validator/error evidence tương ứng; lỗi cấu hình phải có `model_configuration` error. Tất cả event phải khớp run/user/destination; trace thiếu hoặc route decision không khớp làm suite fail. Live preflight yêu cầu `AGENT_MODEL_PROVIDER` và `AGENT_MODEL` được đặt tường minh, từ chối alias model trôi như `openrouter/free`; report ghi provider/model hiệu lực và không ghi API key. Không ghi prompt, dữ liệu cá nhân, secret, token, approval ID hoặc tọa độ chính xác trong kết quả/trace. Thời gian, token, chi phí không có dữ liệu giữ `null`.

Viết test tập trung cho chấm đúng/sai, thiếu gold, lỗi thực thi, mẫu số, ngưỡng theo điểm đến, tách gold và trace; kiểm thử hai nhánh sửa schema. Kiểm tra mọi ID fixture/gold khớp, đủ 22 case và phân bố đã duyệt. Chạy kiểm thử từ `apps/backend/` bằng `uv run --locked python -m unittest ...` cùng lint/type checks liên quan. Cập nhật `docs/quality/quality-ready.md` theo kết quả thực tế, giữ các thay đổi sẵn có của người dùng.

Chạy live với model cụ thể đã ghim và cấu hình môi trường cần thiết; không công bố suite đạt nếu chưa có lần chạy live và bằng chứng. Lệnh chạy từ `apps/backend/`:

```bash
cd apps/backend
uv run --locked python ../../scripts/run_eval.py --suite uc01-intake --mode live
```

Để so regression, lưu baseline và chạy lại cùng model, phiên bản fixture và điều kiện dữ liệu theo `docs/quality/eval-harness-guide.md`.
