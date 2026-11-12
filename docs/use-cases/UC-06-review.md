# UC-06 — Hội đồng Planner và Ba Agent Review Độc lập (Multi-Agent Review)

- **Đầu vào:** Bản nháp `Itinerary` từ Planner (UC-02), `TripProfile` có `destination_id` đã khóa, cùng dữ kiện thời tiết/POI/di chuyển có nguồn.
- **Đầu ra:** Danh sách 3 báo cáo `ReviewReport` độc lập (`local_expert`, `budget_checker`, `safety_reviewer`) lưu trong `trip_states.state_json.review_reports`, lịch trình đã điều chỉnh sau tối đa **2 vòng review**, và chuỗi sự kiện phối hợp đa tác tử (`review_finding`) trong `trace_events`.
- **Trace mẫu đã che dữ liệu:** [`docs/traces/UC-06-review.jsonl`](../traces/UC-06-review.jsonl)

---

## 1. Phân quyền và Trách nhiệm của Bốn Tác tử

Hệ thống cưỡng chế nguyên tắc đặc quyền tối thiểu (least privilege) ngay tại `ToolRegistry` cho từng vai trò tác tử:

| Tác tử (`node`) | Trọng tâm đánh giá | Quyền công cụ được cấp (Allowlist) | Ranh giới cấm tuyệt đối |
| --- | --- | --- | --- |
| **Planner (`planner`)** | Tổng hợp dữ kiện, xếp slot và sửa lịch trình theo vi phạm từ Validator + findings từ 3 Reviewer | Các công cụ đọc dữ liệu của UC-02 (`search_poi`, `get_weather_forecast`, `get_travel_time`, `check_restricted_area`) | Không tự ý gọi `confirm_booking` hoặc `cancel_booking` khi chưa có `approval_id` của người dùng |
| **Local Expert (`local_expert`)** | Tính hợp lý thực địa, thứ tự tuyến đường nội đô/ngoại ô, thời điểm tham quan trong ngày và đặc thù văn hóa có nguồn | **Chỉ đọc (Read-only):** đọc bản sao lịch trình, thông tin POI, kho tri thức và thời gian di chuyển | Không có quyền ghi trạng thái, không có `memory_write`, không có bất kỳ công cụ booking nào; không bịa lễ hội/giờ đẹp không có nguồn |
| **Budget Checker (`budget_checker`)** | Đối soát tổng chi phí dự kiến so với `budget_vnd.total`, phát hiện các khoản `cost_vnd = null` (`unverified`) có nguy cơ đội ngân sách | **Chỉ đọc (Read-only):** đọc bản sao lịch trình, bảng giá POI và giá giữ chỗ giả lập | Không có quyền ghi trạng thái, `memory_write` hoặc booking; tuyệt đối không coi `cost_vnd = null` là `0 VND` |
| **Safety Reviewer (`safety_reviewer`)** | Kiểm tra vùng hạn chế/nguy hiểm (D-11), sự phù hợp với tuổi trẻ em / `mobility_notes`, và rủi ro thời tiết (mưa lớn, dông bão, biển động) | **Chỉ đọc (Read-only):** đọc bản sao lịch trình, `restrictions.yaml`, `weather_forecast` và hồ sơ `travelers` | Không có quyền ghi trạng thái, `memory_write` hoặc booking; không khẳng định vùng `status = "unknown"` là an toàn tuyệt đối |

---

## 2. Cấu trúc `ReviewReport` và Luồng Phối hợp (Tối đa 2 Vòng)

Mỗi reviewer trả về một đối tượng Pydantic `ReviewReport` độc lập:
```json
{
  "reviewer": "safety_reviewer",
  "verdict": "request_changes",
  "findings": [
    {
      "slot_ref": "day1-slot3",
      "severity": "high",
      "rule": "child_mobility_and_rain_safety",
      "message": "Slot tham quan ngoài trời kéo dài 2.5 giờ trong khung giờ dự báo mưa 14mm không phù hợp với bé 4 tuổi và ghi chú hạn chế leo dốc.",
      "suggestion": "Thay thế bằng Dinh III Bảo Đại (da-lat:poi:003) hoặc Bảo tàng trong nhà cùng điểm đến da-lat."
    }
  ]
}
```
- **Kiểm tra tính hợp lệ của Finding:** Mọi `slot_ref` trong `findings[]` bắt buộc phải tồn tại trong `itinerary.days[].slots[]`.
- **Vòng lặp Phối hợp (`review_round <= 2`):**
  1. Planner tạo lịch trình nháp đã qua validator cơ bản.
  2. Ba reviewer (`local_expert`, `budget_checker`, `safety_reviewer`) đánh giá độc lập và ghi sự kiện `review_finding` vào `trace_events`.
  3. Nếu bất kỳ reviewer nào trả `verdict = "request_changes"`, Planner gom toàn bộ findings để điều chỉnh lại các slot bị ảnh hưởng, chạy lại validator UC-02 và gửi lại cho hội đồng reviewer kiểm tra ở vòng 2.
  4. Sau tối đa **2 vòng review**, nếu vẫn còn finding mức `high`, hệ thống giữ nguyên cảnh báo trong `review_reports` và hiển thị rõ trên UI để du khách quyết định, tuyệt đối không xóa lịch sử bất đồng hoặc gắn nhãn an toàn giả tạo.

---

## 3. Điều kiện chấp nhận (Acceptance Criteria)

- **100% tuân thủ ranh giới chỉ đọc:** Kiểm thử cấu hình và kiểm thử tấn công xác nhận cả 3 reviewer đều bị `ToolRegistry` từ chối (`permission_denied`) nếu cố gọi công cụ ghi trạng thái, `memory_write` hoặc booking.
- Trên bộ **≥10 lịch trình cài sẵn 1–2 lỗi** (vượt ngân sách, xếp điểm ngược tuyến, vi phạm an toàn trẻ nhỏ/thời tiết, chèn POI sai địa điểm), hội đồng 3 reviewer phát hiện đúng **≥75% lỗi cài sẵn**.
- **100% `slot_ref`** trong các findings trỏ tới `slot_id` thực tế tồn tại trong lịch trình.
- Coordination trace trong `trace_events` ghi đầy đủ quyết định của từng reviewer qua các vòng (`run_id`, `trip_id`, `node`, `decision`, `rule`, `violation_refs`).
- Phát hiện và chặn **100%** trường hợp lịch trình chứa POI, vùng hạn chế hoặc nguồn dữ liệu không thuộc `destination_id` của chuyến đi.

---

## 4. Bộ Ca kiểm thử Tối thiểu

- Lịch trình hợp lệ, cân đối cho cả Đà Lạt và Nha Trang → cả 3 reviewer trả `verdict = "approve"`.
- Lịch trình có slot nằm trong vùng cảnh báo nguy hiểm hoặc thời tiết mưa dông lớn → `safety_reviewer` trả `request_changes`.
- Lịch trình vượt tổng ngân sách 20% hoặc chứa nhiều điểm tham quan đắt tiền nhưng gắn giá `null` → `budget_checker` trả `request_changes`.
- Lịch trình xếp hoạt động leo núi/mạo hiểm không phù hợp với trẻ 4 tuổi hoặc người hạn chế vận động → `safety_reviewer` và `local_expert` trả `request_changes`.
- Lịch trình xếp các điểm cách xa nhau ngược chiều di chuyển trong giờ cao điểm hoặc ngoài khung giờ mở cửa → `local_expert` trả `request_changes`.
- Lịch trình Đà Lạt bị chèn một `poi_id` của Nha Trang → bị phát hiện và bác bỏ ngay lập tức.
