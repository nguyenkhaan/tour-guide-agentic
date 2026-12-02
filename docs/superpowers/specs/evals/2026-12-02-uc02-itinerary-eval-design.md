# Thiết kế eval UC-02: lịch trình nhiều ngày

**Trạng thái:** Đã triển khai; UC-02 live đạt ngưỡng ngày 02/12/2026. Đây là ghi chú thiết kế và giới hạn của lần chạy đầu.

## Mục tiêu và phạm vi

Đánh giá planner UC-02 tạo lịch trình theo `TripProfile` hợp lệ, xử lý dữ liệu thiếu và lỗi tool, tôn trọng validator và cô lập điểm đến. Bộ `uc02-itinerary` có ít nhất 6 case, bao phủ Đà Lạt và Nha Trang. Đây là eval workflow; không thay thế unit test validator, kiểm thử API hay eval reviewer UC-06.

Nguồn yêu cầu là [UC-02](../../../use-cases/UC-02-itinerary.md), [danh sách case](../../../../evals/todo.md), [hướng dẫn harness](../../../quality/eval-harness-guide.md) và [trạng thái sẵn sàng](../../../quality/quality-ready.md). Khi có mâu thuẫn, áp dụng thứ tự nguồn sự thật của repository.

## Phương án

- **Đã chọn: chạy planner graph thật qua adapter**, bơm model giả lập ở offline và model cấu hình ở live; kiểm soát đầu ra tool cho các tình huống cần thiết. Cách này đo trực tiếp hành vi planner và validator, không cần phụ thuộc giao diện hay cơ sở dữ liệu cho mỗi case.
- **Gọi API qua TestClient:** gần đường đi ứng dụng hơn nhưng cần dựng trạng thái, xác thực và persistence; phù hợp kiểm thử tích hợp API riêng. Chọn phương án này nếu khảo sát thực thi cho thấy graph không cung cấp bằng chứng cần thiết.

Gọi API qua TestClient vẫn là lựa chọn phù hợp cho kiểm thử tích hợp API riêng; không thêm công tắc hành vi sản phẩm chỉ để phục vụ eval.

## Case và kết quả mong đợi

Suite đã có 15 case cho Đà Lạt và Nha Trang; dữ liệu đầu vào và đáp án đều hư cấu. Case ID duy nhất có tiền tố UC-02 và hậu tố phiên bản. Case vùng hạn chế chưa có vì dữ liệu ranh giới chưa được xác minh.

| Case | Kiểm tra |
| --- | --- |
| Chuyến 3 ngày, ngân sách thoải mái | Lịch qua validator; có case cho cả hai điểm đến. |
| 1,5 triệu cho 3 ngày | Giảm hoạt động hoặc báo không đủ ngân sách; không che khoản vượt hay coi giá thiếu là 0. |
| Mưa lớn | Bơm dự báo phù hợp ngưỡng D-06; không xếp hoạt động ngoài trời quá 2 giờ trong khoảng nguy hiểm. |
| POI đóng cửa thứ Hai | Không xếp lượt ghé ngoài giờ mở cửa đã xác minh. |
| Gia đình có trẻ, `relaxed` | Kiểm tra giới hạn 6 giờ hoạt động, 4 km đi bộ và tính phù hợp với trẻ; thiếu dữ liệu phải được thể hiện. |
| Thời tiết timeout | Bơm timeout và kiểm soát cache; khi không có cache hợp lệ phải báo không có dự báo, không giả định trời đẹp. |
| Thiếu giờ mở cửa hoặc giá | Giữ giá trị thiếu và trạng thái chưa xác minh; không tự tạo dữ kiện hoặc biến giá thiếu thành 0. |
| Routing lỗi | Kiểm tra fallback sang matrix hợp lệ; nếu không có matrix hợp lệ phải báo chưa xác minh, không bịa số liệu. |
| Không thể sửa hết | Kiểm tra dừng tối đa 4 vòng, trả bản tốt nhất với trạng thái không hợp lệ và vi phạm còn lại. |
| Cô lập điểm đến | Cố tình đưa POI sai namespace vào đầu vào kiểm tra validator và xác nhận bị từ chối; kiểm tra rò rỉ trên mọi kết quả planner. |
| Đối chiếu số liệu | Trên mọi kết quả, đối chiếu giá và giờ mở cửa với dữ kiện tool được cung cấp; không suy đoán khi thiếu bằng chứng. |

Case vùng hạn chế #11 chờ dữ liệu vùng có nguồn, geometry và thời hạn được xác minh theo D-11. Không dựng vùng thực tế giả hoặc công bố đã bao phủ case này. Các case lỗi và bất khả thi phải có dữ kiện được kiểm soát để kết quả kiểm tra được lặp lại.

Trong suite hiện tại, giờ đóng cửa thứ Hai là biến thể dữ liệu **hư cấu** đặt trên POI công khai, không phải thông tin giờ mở cửa thực tế của POI. Case giới hạn vòng dùng nháp lỗi lặp lại trong chế độ offline để chứng minh graph dừng ở vòng 4; ở chế độ live, model có thể sửa sớm nên gold chỉ yêu cầu không vượt giới hạn. Case routing timeout kiểm tra trạng thái di chuyển chưa xác minh khi nguồn kiểm soát không có matrix hợp lệ; việc dùng matrix cache hợp lệ cần bằng chứng riêng khi dữ liệu đáp ứng điều kiện TTL.

## Dữ liệu và adapter

1. `evals/fixtures/uc02-itinerary.json` chứa profile, điểm đến, kịch bản tool và metadata tổng hợp cần chạy. Không đưa đáp án vào input của agent.
2. `evals/gold/uc02-itinerary.json` ánh xạ `case_id` tới kỳ vọng có thể kiểm chứng: ràng buộc, trạng thái và dấu hiệu cần kiểm tra. Hai file gắn `synthetic: true`; thay đổi ý nghĩa case tạo phiên bản ID mới.
3. Adapter `scripts/eval_harness/adapters/uc02_itinerary.py` thực hiện `run_case` với workflow thật; chỉ `score_case` được nhận gold sau khi chạy; `summarize` tổng hợp chỉ số. Dùng `PlanningResult` cho itinerary, validation, số vòng, trạng thái thời tiết và facts; thu thập thêm bằng chứng tool/trace khi cần đối chiếu. Nếu bằng chứng không có, báo không đo được thay vì coi là thành công.
4. Adapter được đăng ký trong `adapters/__init__.py`, suite đã ở `ready`; trạng thái tiến độ và ngày được ghi trong `quality-ready.md`.

Offline dùng model giả lập và nguồn tool được kiểm soát để kiểm tra tính đúng đắn và tái lập. Live dùng model cố định theo cấu hình dự án để đo chất lượng agent; mock thời tiết/routing chỉ dùng cho case fault injection được khai báo. Ghi data version, model và điều kiện chạy đủ để diễn giải kết quả; không ghi secret, thông tin riêng tư hoặc tọa độ chính xác.

## Chấm điểm và báo cáo

Giữ nguyên ngưỡng hiện có trong `evals/suites.json`:

- `validator_pass_rate` ≥ 0,85; tính trên các case chạy được và đồng thời báo số case lỗi hoặc không đo được, không loại lỗi thực thi để làm đẹp kết quả.
- `fabricated_value_count` = 0; đối chiếu giờ và giá với dữ kiện tool, phân biệt thiếu bằng chứng với số liệu bịa.
- `max_planner_rounds` ≤ 4; lấy số vòng thực tế, không suy ra từ kết quả cuối.
- `cross_destination_leak_count` = 0; kiểm tra dữ liệu có liên quan theo điểm đến, không chỉ tên hiển thị.

Mẫu số của `validator_pass_rate` gồm toàn bộ case, kể cả lỗi thực thi; lỗi làm giảm tỷ lệ. Giá trị không đo được trả `null`. Case kỳ vọng lịch không hợp lệ được chấm riêng theo gold, còn metric validator phản ánh tính hợp lệ thật của kết quả. Suite báo thời gian và token trung bình cho các case lịch 3 ngày; token offline là `null`.

## Kiểm chứng và giới hạn

Viết test tập trung cho adapter: gold chỉ được đọc sau khi chạy, chấm đúng case đạt/trượt, phát hiện số liệu bịa và rò rỉ, xử lý thiếu bằng chứng, lỗi thực thi và tổng hợp chỉ số. Kiểm tra fault injection và các trạng thái thiếu dữ liệu. Chạy test liên quan và suite offline; chạy live khi môi trường có cấu hình cần thiết. Lưu baseline và so sánh sau cải tiến theo hướng dẫn harness; không đổi gold hay ngưỡng chỉ để đạt.

Chạy từ thư mục `apps/backend` sau khi cài môi trường backend:

```bash
.venv/bin/python ../../scripts/run_eval.py --suite uc02-itinerary --mode offline --no-write
.venv/bin/python ../../scripts/run_eval.py --suite uc02-itinerary --mode live --no-write
```

Bỏ `--no-write` để lưu kết quả vào `evals/results/`. Thêm `--strict` nếu cần lệnh trả lỗi khi suite chưa sẵn sàng. Lần live đầu trên 15 case đạt 15/15 case theo gold; `validator_pass_rate=0.9333`, `fabricated_value_count=0`, `cross_destination_leak_count=0`, `max_planner_rounds=4`, độ trễ trung bình `12024.815 ms`, token trung bình `6180.133` và tổng chi phí ước tính từ provider `0.0322628 USD`. Dùng model `openrouter/openai/gpt-4.1-mini`. Baseline nằm tại `evals/results/baselines/2026-12-02-uc02-first-live.json` và ghi `git.dirty=true`.

Case đóng cửa thứ Hai dùng dữ liệu opening-hours hư cấu; case routing timeout kiểm tra nhãn chưa xác minh, chưa chứng minh fallback qua matrix hợp lệ. Case vùng hạn chế còn chờ dữ liệu ranh giới. Một lần chạy live không chứng minh ổn định qua nhiều lần; cần lưu baseline và chạy so sánh hồi quy riêng.
