# UC-02 — Lịch trình nhiều ngày có Validator tất định

Luồng lưu bản nháp phân biệt xung đột phiên bản với yêu cầu xác nhận cảnh báo reviewer mức `high`. Cảnh báo `high` cần người dùng chủ động đánh dấu đã đọc trước khi gửi `acknowledge_high_findings=true`; xác nhận chỉ áp dụng cho phiên bản đang hiển thị và được bỏ khi tải lại. Khi xung đột, giao diện có nút tải lại bản mới nhất; tải lại không tự động xác nhận hay ghi đè lịch trình.

- **Đầu vào:** `TripProfile` hợp lệ từ UC-01 (`route = "plan"`, `destination_id` thuộc `da-lat` hoặc `nha-trang`).
- **Đầu ra:** Đối tượng `Itinerary` lưu trong `trip_states.state_json.itinerary` kèm `validation_status` (`valid` | `invalid`), danh sách `violations[]` còn lại (nếu có) và chuỗi sự kiện trace cho từng vòng lập lịch.
- **Skill bắt buộc:** `skills/itinerary-planning` (`version: "1.2.0"`) và `skills/itinerary-adjustment` (`version: "1.0.0"`).
- **Trace mẫu đã che dữ liệu:** [`docs/traces/UC-02-itinerary.jsonl`](../traces/UC-02-itinerary.jsonl)

---

## 1. Luồng xử lý (`PlannerWorkflow` & `itinerary-planning` Skill)

1. **Nạp Skill & Lọc Địa điểm (`search_poi`):**
   - Kích hoạt skill khai báo `itinerary-planning` qua `SkillRunner` (`src/agentic/skills/runner.py`).
   - Gọi công cụ `search_poi` lọc cứng theo `destination_id`, sở thích (`interests`), độ tuổi trẻ em, ghi chú di chuyển (`mobility_notes`), bộ nhớ sở thích còn hạn (UC-07) và kiểm tra vùng hạn chế (`check_restricted_area`).
2. **Thu thập Dữ kiện Thời gian thực (`get_weather_forecast` & `get_travel_time`):**
   - Gọi `get_weather_forecast` (Open-Meteo Forecast API, timeout 10s, retry 1 lần) để lấy dự báo 24 giờ (`WeatherHour`). Nếu lỗi mạng, dùng cache 30 phút (khóa kèm `destination_id`); nếu không có cache, gắn trạng thái `unavailable` ("không có dự báo").
   - Lấy giờ mở cửa (`opening_hours`, `opening_hours_status`), giá vé (`ticket_price_vnd`, `price_status`) và thời gian/quãng đường di chuyển giữa các POI (`get_travel_time` qua openrouteservice hoặc fallback sang `travel_matrix.json` cache 7 ngày kèm nhãn `cache_at`).
3. **Xếp Slot theo Ngày/Giờ:**
   - Sắp xếp các slot trong từng ngày (`day_index`, `date`, `activity_hours`, `walking_km`) với đầy đủ `slot_id`, `poi_id` (mang tiền tố `<destination_id>:poi:...`), `start`, `end` (múi giờ `+07:00`), `travel_minutes_from_prev`, `cost_vnd` (`null` nếu chưa xác minh), `cost_source` (`verified` | `unverified`) và `note`.
4. **Kiểm tra bằng Validator Mã nguồn & Vòng Sửa lỗi (Tối đa 4 Vòng):**
   - Bộ kiểm tra tất định bằng mã đối chiếu toàn bộ 6 nhóm quy tắc bên dưới.
   - Nếu phát hiện vi phạm, validator trả danh sách `violations` gắn `slot_ref` và `rule` để Planner sửa lại, tối đa **4 vòng (`validation_round <= 4`)**.
   - Nếu hết 4 vòng vẫn còn vi phạm, hệ thống giữ bản tốt nhất, đặt `validation_status = "invalid"` và trả kèm danh sách `violations[]` để hiển thị minh bạch trên UI (tuyệt đối không tự gắn nhãn hợp lệ).
5. **Chuyển tiếp Hội đồng Review (UC-06):**
   - Sau khi qua validator, lịch trình được chuyển tới 3 tác tử reviewer độc lập của UC-06. Nhận xét của reviewer bổ sung chất lượng thực tế nhưng không bao giờ thay thế kết quả của validator bằng mã.

---

## 2. Bảng Quy tắc Validator Tất định

| Quy tắc (`rule`) | Logic kiểm tra bằng mã | Xử lý khi thiếu dữ liệu hoặc vi phạm |
| --- | --- | --- |
| **Cô lập Địa điểm (`destination_mismatch`)** | Mọi `poi_id`, vùng hạn chế và cache key trong lịch trình phải có tiền tố khớp với `trip.destination_id`. | Chặn ngay lập tức nếu xuất hiện POI của điểm đến khác (`0` rò rỉ chéo địa điểm). |
| **Khung giờ & Di chuyển (`slot_overlap` / `insufficient_travel_time`)** | Các slot trong cùng một ngày không được chồng lấn thời gian; khoảng trống giữa hai slot liên tiếp phải `>= travel_minutes_from_prev`. | Nếu chặng di chuyển không xác minh được từ cả API lẫn `travel_matrix.json`, phát cảnh báo `travel_time_unverified`. |
| **Giờ mở cửa (`outside_opening_hours`)** | Khoảng `[start, end]` của slot phải nằm trong `opening_hours` đã xác minh của POI. | Nếu `opening_hours` là `null`, gắn `opening_hours_status = "unverified"`, không khẳng định chắc chắn địa điểm mở cửa. |
| **Ngưỡng Nhịp độ (`pace_time_exceeded` / `pace_distance_exceeded` — D-07)** | Kiểm tra theo từng ngày:<br>• `relaxed`: `activity_hours <= 6.0` giờ và `walking_km <= 4.0` km<br>• `moderate`: `activity_hours <= 8.0` giờ và `walking_km <= 7.0` km<br>• `packed`: `activity_hours <= 10.0` giờ và `walking_km <= 10.0` km | Chặng đi bộ không có dữ liệu quãng đường phải để `null` và phát `walking_distance_unverified`, không được cộng `0 km` để lách luật. |
| **Ngân sách (`budget_exceeded` / `budget_incomplete`)** | Tổng `cost_vnd` của các mục đã biết giá và các khoản giữ chỗ phải `<= budget_vnd.total`. | Tuyệt đối không coi `cost_vnd = null` là `0 VND`. Khi còn khoản chi chưa rõ giá, đánh dấu dự toán chưa đầy đủ. |
| **Mưa lớn & Dông bão (`weather_hazard_rain` / `weather_hazard_thunderstorm` — D-06)** | Không xếp hoạt động ngoài trời kéo dài `> 2 giờ` khi tổng lượng mưa dự báo `>= 10 mm` trong bất kỳ cửa sổ 3 giờ nào của slot hoặc `weather_code` thuộc nhóm dông bão. | Yêu cầu đổi sang POI trong nhà (bảo tàng, nhà hàng, dinh thự) hoặc rút ngắn thời lượng. |
| **Vùng Hạn chế (`restricted_area_active` — D-11)** | Không một slot nào được nằm trong vùng có `status = "active"` và còn trong thời hạn `effective_until`. | Các bản ghi `candidate_hazard_fixture` (`status = "unknown"`) không tự động chặn như vùng cấm nhưng được ghi chú cảnh báo thận trọng. |

---

## 3. Điều kiện chấp nhận (Acceptance Criteria)

Lưu trú dùng `TripProfile.lodging` với ba chế độ `none`, `auto`, `selected`, chỉ chọn cơ sở từ danh mục của điểm đến hiện tại.
Prompt planner nêu rõ `none` loại các slot vòng đời lưu trú cả khi sửa nháp. Khi sửa lỗi giờ mở cửa, toàn bộ lượt ghé (kể cả bữa ăn) phải nằm trong một khoảng mở cửa; đổi giờ hoặc chọn POI khác, không chỉ kéo giờ kết thúc sớm hơn.
Trong vòng repair, planner nhận lỗi và gợi ý xử lý của bản nháp vừa kiểm tra, không lặp lại lỗi của các vòng cũ.
Nếu không có đủ điểm tham quan phù hợp với sở thích, planner lấy thêm ứng viên tham quan từ danh mục của điểm đến, không chỉ dùng chỗ ở và nhà hàng.
`slot_ref` của validator được ánh xạ về POI/ngày/giờ/role thực tế và thời gian di chuyển đã xác minh qua `previous_slots`; không suy ra từ chỉ số của draft vì backend có thể đã loại stop không hợp lệ.
Ánh xạ này không gửi tọa độ, ghi chú hay định danh owner cho model.
Khi bản nháp thiếu thời gian di chuyển hoặc nằm ngoài giờ hoạt động đã xác minh, planner có thể dời các slot của ngày không khóa theo giờ mở cửa, giờ nhận/trả phòng và dữ kiện di chuyển đã xác minh.
Nếu không đủ thời gian, planner có thể rút ngắn điểm tham quan hoặc ăn uống xuống tối thiểu 30 phút nhưng không thay đổi thời lượng lưu trú.
Feedback của mỗi vòng nêu khung giờ đã xác minh cho đúng ngày của slot bị lỗi.
Ở vòng cuối, chỉ có thể bỏ một điểm tùy chọn không xếp được trong giờ mở cửa nếu vẫn còn điểm tham quan hoặc ăn uống trong ngày.
Backend tra lại tuyến đường cho các điểm mới liền kề và chạy toàn bộ validator trước khi chấp nhận lịch đã sửa.
Chuyến nhiều ngày chưa chọn chỗ nghỉ được hỏi xác nhận bằng câu hỏi `accommodation` trước khi chạy planner bất đồng bộ; câu trả lời được xử lý tất định và đồng bộ `trip_version`.
Khi chưa có lựa chọn, planner đồng bộ và validator mặc định `auto` cho chuyến nhiều ngày, `none` cho chuyến một ngày.
Các slot lưu trú có `slot_role` cho nhận phòng, gửi hành lý, xuất phát, về chỗ nghỉ và trả phòng; thời lượng này không cộng vào giới hạn giờ hoạt động D-07.
Validator yêu cầu cùng một chỗ nghỉ, đến trước tham quan ngày đầu khi được chọn, về cuối mỗi ngày nghỉ đêm, xuất phát đầu ngày tiếp theo và trả phòng ngày cuối mà không quay về sau đó.
Giờ nhận/trả phòng và dịch vụ gửi hành lý chưa xác minh được hiển thị thành cảnh báo, không cam kết thay cơ sở lưu trú.
Replan giữ chỗ nghỉ đã chọn và các slot hoàn tất/ngày không chỉnh; thay chỗ nghỉ xung đột trả HTTP 409, chọn sai danh mục trả HTTP 422, còn chỉnh tay không hợp lệ giữ nguyên phiên bản và trả `applied=False`.


- **≥85%** lịch trình trên bộ eval vượt qua toàn bộ quy tắc validator trong tối đa **4 vòng**.
- **0 giá vé hoặc giờ mở cửa bịa đặt** khi đối chiếu với kết quả từ tool (`pois.yaml`); mọi trường thiếu đều mang nhãn `unverified`.
- Mọi công cụ mạng có schema chặt chẽ, timeout `10 giây` và tối đa `1 lần retry`; cơ chế fallback sang cache/unavailable được chứng minh bằng fault injection (`/mock/weather/forecast`).
- Trace lưu đầy đủ chuỗi sự kiện: `skill_call` → `tool_call` → `model_call` → `validator_run` cho từng vòng sửa.
- **0 POI, vùng hạn chế hoặc dữ liệu cache** thuộc địa điểm khác xuất hiện trong lịch trình.

---

## 4. Bộ Ca kiểm thử Tối thiểu

- Lịch trình 3 ngày ngân sách thoải mái tại Đà Lạt và Nha Trang.
- Lịch trình 3 ngày ngân sách tiết kiệm (1.500.000 VND).
- Kịch bản dự báo mưa lớn buổi chiều (`>= 10 mm/3h`).
- Kịch bản POI đóng cửa vào ngày cố định trong tuần.
- Gia đình có trẻ nhỏ với `pace = "relaxed"` (kiểm tra giới hạn `6 giờ / 4 km`).
- Kịch bản `get_weather_forecast` bị timeout (`scenario=timeout`) hoặc trả dữ liệu dị thường (`scenario=anomalous`).
- Kịch bản cố tình chèn `poi_id` của Nha Trang vào chuyến đi Đà Lạt để xác minh validator từ chối.

API hiện có: `POST /api/trips/{trip_id}/itinerary` (D-21) nhận `expected_version`, chỉ chạy khi profile `route=plan`, trả lịch trình kèm kết quả validator và lưu vào `trip_states.state_json.itinerary`. Feature 3 và PS2.1.4 bổ sung `PATCH /api/trips/{trip_id}/itinerary` cho ghi chú, đổi POI cùng destination, đổi khung giờ, `add_slot`, và `remove_slot` (OCC + validator tất định), `POST /api/trips/{trip_id}/completed-slots` để cập nhật danh sách slot đã hoàn tất theo OCC, cùng `POST /api/trips/{trip_id}/itinerary/replan` hỗ trợ scoped replan (`target_days`, `must_include_poi_ids`, `must_exclude_poi_ids`) giữ nguyên các ngày không chỉnh và các slot đã hoàn tất; bản replan luôn là draft cần xác nhận lại. Màn hình replan cung cấp các section chọn nhanh cho thời tiết, không gian, nhịp độ và quãng đường di chuyển, sau đó mới đến ghi chú tùy chọn. Request dùng các mã preference đóng, còn ghi chú được sanitize trước khi vào planner. `gather_facts` ưu tiên `preferred_poi_ids`, tiêu chí dị ứng/ẩm thực đã đồng ý (`MemoryReader`) và hạ ưu tiên `visited_poi`, đồng thời truyền đầy đủ metadata POI bản `2026.11.14` (`visit_duration_range_minutes`, `opening_hours_scope`, `access_status`, `last_entry_time`, `mass_schedule`, `check_in_time`, `check_out_time`, `ticket_price_scope`). Fact snapshot được dùng lại khi reviewer repair; route matrix được index theo destination/data version và vẫn kiểm tra TTL/source mỗi lần đọc. Candidate không hợp lệ, version cũ, tool lỗi hoặc slot đã hoàn tất không được làm mất itinerary hiện tại. Đọc/sửa lịch trình và progress event thuộc PS2.1.4–PS2.1.6.


### Giới hạn thực thi và phục hồi kết nối

Gợi ý POI và planner/replan dùng ngân sách riêng theo ghi chú UC-02 ngày 28/11/2026 trong decisions.md: tối thiểu 60 giây/lần gọi và 4.096 output token, giữ cấu hình lớn hơn. Không áp dụng cho narration hoặc chatbot đồng hành. Lỗi GET trạng thái tạm thời không đồng nghĩa job thất bại: mobile retry có giới hạn, sau đó cho tiếp tục cùng run khi người dùng thử lại. Không tạo POST lập lịch lặp do lỗi polling. Lịch trình thiếu dữ kiện hoặc vi phạm validator vẫn cần người dùng xử lý; không biến dữ liệu chưa xác minh thành dữ liệu đúng.
