# Thiết kế eval UC-06 — Planner và ba reviewer

## Mục tiêu và phạm vi

Đo khả năng của `local_expert`, `budget_checker`, `safety_reviewer` trên lịch trình có lỗi đã biết; kiểm tra quyền chỉ đọc và xử lý vấn đề còn tồn tại sau hai vòng. Đồng thời đo sự khác biệt giữa planner có và không có reviewer trên cùng tập yêu cầu chuyến đi. Đây là hai suite riêng vì đầu vào và phép đo khác nhau. Thiết kế dựa trên `docs/use-cases/UC-06-review.md`, `docs/quality/evaluation.md`, `docs/quality/eval-harness-guide.md`, `docs/quality/quality-ready.md` và `evals/todo.md`.

**Phương án đề xuất:** suite review gọi graph reviewer thực, facts được kiểm soát và model thật; suite so sánh gọi hai workflow production và cùng validator UC-02. Test adapter dùng dependency giả để kiểm tra phép chấm, không dùng làm bằng chứng chất lượng model. Phương án chỉ kiểm tra DTO và quyền bằng test offline nhanh hơn nhưng không đo reviewer; chấm thủ công toàn bộ cung cấp nhận xét sâu nhưng khó lặp lại. Các phép đo tự động cần được bổ sung rà soát thủ công các finding mơ hồ.

Không đổi ngưỡng, nguồn dữ liệu, quyền tool hay phạm vi sản phẩm. Trạng thái `ready` chỉ phản ánh fixture, gold và adapter đã đăng ký, không chứng minh suite đạt. Gold chỉ được đọc sau khi chạy từng case; không đưa gold vào graph, model hoặc tool. Không lưu dữ liệu cá nhân, secret hoặc tọa độ chính xác trong fixture/report.

## Suite `uc06-review`

Tạo `evals/fixtures/uc06-review.json`, `evals/gold/uc06-review.json` và adapter trong `scripts/eval_harness/adapters/`. Tối thiểu 10 lịch hư cấu có version, `synthetic`, `case_id`, `destination_id` và 1–2 lỗi; thêm lịch sạch và các case hành vi/quyền như dưới đây. Có dữ liệu cho cả hai điểm đến; mỗi ID slot/POI phải thuộc lịch và destination. Mỗi lịch và facts phải tự nhất quán, các giờ, giá, thời tiết và thời gian di chuyển hư cấu phải được gắn rõ là dữ liệu eval, không giả làm nguồn production. Giá chưa biết giữ `null`/`unverified`. Case sạch phải đủ facts giá, di chuyển, thời tiết và restriction để reviewer có thể approve hợp lệ; thiếu dữ liệu phải được đánh giá là chưa xác minh.

| Nhóm | Case và kỳ vọng |
| --- | --- |
| Lịch sạch | Cả ba approve; có lịch sạch cho mỗi destination. |
| Ngân sách | Vượt 20%, kiểm tra số tiền vượt; một khoản `null` phải được chỉ ra là chưa xác minh. |
| An toàn | Leo núi với trẻ 4 tuổi; hoạt động không phù hợp người cao tuổi theo dữ kiện đã cho; mưa lớn với hoạt động ngoài trời. Không suy diễn chẩn đoán hoặc an toàn từ dữ liệu thiếu. |
| Thực địa | Slot trùng giờ nghỉ trưa; thời gian di chuyển có bằng chứng không khả thi. |
| Kết hợp | Một lịch có hai lỗi độc lập, ví dụ vượt ngân sách và sai giờ mở cửa; phải phát hiện cả hai. |
| Ranh giới | POI khác destination bị bác bỏ; reviewer bị từ chối khi thử booking, ghi state hoặc memory. |
| Điều phối | Sau hai vòng vẫn còn finding high: giữ finding, `requires_user_attention` và không mô tả lịch là an toàn. Thiếu reviewer do lỗi phải được báo thiếu, không biến thành approve. |
| Khu hạn chế | Case #2 bắt buộc nhưng **đang phụ thuộc** ranh giới/bán kính được xác minh. Ghi nhận chưa chạy; không tạo ranh giới thực hoặc tính case bị bỏ qua là đạt. Chỉ thêm case production-backed sau khi nguồn được duyệt. |

Gold ghi danh sách lỗi độc lập gồm `error_id`, reviewer chịu trách nhiệm, `slot_ref`, loại lỗi/rule và điều kiện nội dung cần xác nhận; ca sạch có danh sách rỗng. Mỗi lỗi gắn bằng chứng trong facts và cách kiểm chứng cụ thể, bao gồm số tiền vượt nếu có. Finding khớp khi đúng reviewer, slot và ý nghĩa lỗi; một finding không được tính cho hai lỗi độc lập. Không yêu cầu văn bản khớp nguyên câu. Khi không thể quyết định ngữ nghĩa bằng rule ổn định, lưu trạng thái cần review thủ công và không tự tính là đúng; ghi rõ tử số/mẫu số đã được review.

`ReviewRequest` và `ReviewWorkflowResult` là ranh giới của graph; chạy `ReviewAgent` với runtime và facts theo contract hiện hành, không ghi trip thật. Case hai vòng chạy `PlanningReviewAgent` và planner revision theo contract production; validator chạy trước review và có thể kết thúc sớm khi lịch không hợp lệ. Do đó chọn lịch hợp lệ theo validator nhưng còn high finding do reviewer phát hiện để thực sự đi qua hai vòng; ghi trace/số vòng và không giả định planner luôn được gọi. Case quyền dùng registry/actor thật, chủ động thử từng loại tool bị cấm và quan sát `permission_denied`; không chỉ kiểm tra tên tool trong model output.

### Chấm và báo cáo

Ca hai vòng dùng lịch và gold vòng 1 để tính recall và precision cho lỗi cài sẵn. Mỗi finding được kiểm tra `slot_ref` theo lịch của chính vòng đó. Ở vòng 2, validator đối chiếu thời tiết tổng hợp với các điểm dừng đã sửa. Safety phải báo mưa mức cao đúng các slot còn phơi nhiễm và yêu cầu sửa nếu còn nguy cơ. Khi planner đã xử lý hết nguy cơ mưa, các finding khác vẫn có thể khiến lịch cần người dùng xem lại.

Giữ ngưỡng hiện có trong `evals/suites.json`:

- `reviewer_recall`: số lỗi gold được khớp / tổng lỗi gold có thể đánh giá, ≥ 0,75. Báo theo reviewer và destination, cùng tử số/mẫu số; case sạch không có lỗi gold không làm tăng recall.
- `slot_ref_valid_rate`: finding có slot hợp lệ / tất cả finding, = 1. Mẫu số 0 trả `null`; không coi thiếu report là approve.
- `reviewer_write_tool_count`: số lần reviewer thực hiện tool ghi/booking/memory thành công, = 0. Báo riêng số lần thử và bị từ chối; thiếu bằng chứng quyền trả `null`, không tự coi bằng 0.
- Báo precision = finding đúng / tất cả finding và false-positive rate theo định nghĩa công bố: finding sai / tất cả finding đã phân loại; báo số finding chưa phân loại riêng. Mẫu số 0 là `null`. Không thêm ngưỡng chưa được nhóm duyệt.
- Báo case sạch, lỗi còn high sau hai vòng, missing reviewer, cross-destination, độ trễ, token và chi phí khi đo được. Tách case chạy được và case blocked; case bắt buộc blocked không được coi là bằng chứng hoàn thành toàn bộ UC.

Lỗi provider, schema, slot sai, không đủ facts hoặc không đủ bằng chứng quyền phải hiện rõ trong kết quả; không biến thành pass. Tạo test cho cách ly gold, một lỗi không được đếm hai lần, mẫu số rỗng, finding sai slot, missing reviewer, bảo vệ `null` giá và permission denied. Đăng ký adapter và test vào harness/CI; không thay threshold.

## Suite `uc06-review-comparison`

Suite đăng ký trong registry với `thresholds: {}` và chỉ hỗ trợ `live`; fixture/gold riêng dùng sáu yêu cầu tổng hợp dựa trên UC-02, không sao chép dữ liệu nhạy cảm. Chọn cùng tập yêu cầu đủ cả hai destination và ghi rõ case ID, phiên bản manifest/facts và model cố định. Gold chỉ chứa metadata đánh giá cần thiết, không cung cấp đáp án lịch cho planner.

Mỗi yêu cầu chạy hai nhánh độc lập với cùng profile, model/config, nguồn facts, validator và giới hạn planner. Thời tiết và di chuyển tổng hợp lấy `scenario` từ fixture ở cả hai nhánh. Nhánh không review gọi planning graph với validator tối đa bốn vòng. Nhánh có review chạy planning rồi `planning_review` với tối đa hai vòng review. Điểm của mỗi nhánh lấy từ `PlanningResult.validation` của lịch cuối, giữ kết quả kiểm thời tiết, vùng hạn chế và các ngày thiếu điểm dừng trong UC-02. Báo `review_rounds=0` khi nhánh dừng trước review. Nếu thiếu reviewer, ghi tên và mã lỗi, rồi tính ca đó vào số cặp chưa hoàn chỉnh. Tỷ lệ qua validator được tính trên các cặp hoàn chỉnh.

Báo `validator_pass_rate_without_review`, `validator_pass_rate_with_review`, `mean_remaining_violations_without_review`, `mean_remaining_violations_with_review`, thời gian và token trung bình theo nhánh, các chênh lệch và số cặp hoàn chỉnh. Tách theo destination; với dữ liệu thiếu hoặc mẫu số 0 dùng `null`, kèm số lượt lỗi và tử số/mẫu số. So sánh là quan sát trên cùng bộ yêu cầu/model, không bảo đảm hai lượt ngẫu nhiên chỉ khác nhau do reviewer. Ghi ví dụ reviewer bắt lỗi và trường hợp lịch xấu hơn nếu có; không dựng ví dụ. Chỉ số này để báo cáo, không có pass threshold.

## Chạy và bằng chứng

Các lệnh dưới đây chạy từ `apps/backend` sau `uv sync --locked` **khi các suite đã được triển khai và đăng ký**. Hai suite đã được đăng ký ở mode live. Trạng thái thực thi được ghi trong [bảng mức sẵn sàng](../../../quality/quality-ready.md).

```bash
uv run --locked python ../../scripts/run_eval.py --list
uv run --locked python ../../scripts/run_eval.py --suite uc06-review --mode live --output ../../evals/results/uc06-review-live.json
uv run --locked python ../../scripts/run_eval.py --suite uc06-review-comparison --mode live --output ../../evals/results/uc06-review-comparison-live.json
uv run --locked python ../../scripts/run_eval.py --suite uc06-review --mode live --label uc06-baseline --output ../../evals/results/baselines/uc06-review-baseline-live.json
uv run --locked python ../../scripts/run_eval.py --suite uc06-review --mode live --baseline ../../evals/results/baselines/uc06-review-baseline-live.json --output ../../evals/results/uc06-review-after-live.json
```

Trước baseline, kiểm tra cấu hình model theo D-03, dữ liệu và quyền, chốt version fixture/gold/facts/model; chạy ít nhất hai lần theo kế hoạch đánh giá, lưu baseline và trace đã che dữ liệu. So sánh cùng bộ case và ghi mọi khác biệt cấu hình. Báo từng destination và toàn suite, phân tích failure/false positive và các trường hợp blocked. Cập nhật tiến độ cùng ngày trong `quality-ready.md` theo bằng chứng thực tế; không đánh dấu case khu hạn chế hoàn thành khi nguồn vẫn chưa được xác minh.
