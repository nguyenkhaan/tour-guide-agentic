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
  1. Hội đồng dùng kết quả validator UC-02 của bản nháp hiện tại. Nếu lịch trình `invalid` (ví dụ có slot trong vùng đã xác minh và đang có hiệu lực), luồng dừng trước lượt review.
  2. Ba reviewer (`local_expert`, `budget_checker`, `safety_reviewer`) đánh giá độc lập và ghi sự kiện `review_finding` vào `trace_events`.
  3. Nếu bất kỳ reviewer nào trả `verdict = "request_changes"`, Planner gom toàn bộ findings để điều chỉnh lại các slot bị ảnh hưởng, chạy lại validator UC-02 và gửi lại cho hội đồng reviewer kiểm tra ở vòng 2.
  4. Sau tối đa **2 vòng review**, nếu vẫn còn finding mức `high`, hệ thống giữ nguyên cảnh báo trong `review_reports` và hiển thị rõ trên UI để du khách quyết định, tuyệt đối không xóa lịch sử bất đồng hoặc gắn nhãn an toàn giả tạo.

---

## 3. Điều kiện chấp nhận (Acceptance Criteria)

### Guardrail đối chiếu facts và luồng xác nhận (17/11/2026)

- Budget bắt buộc `cost_unverified` cho từng slot còn giá thiếu/chưa xác minh. Nếu tổng chi phí đã biết vượt `budget.total`, bắt buộc `budget_exceeded` ngay cả khi còn khoản chưa rõ; số 0 đã xác minh vẫn hợp lệ. Backend tính yêu cầu từ facts, không tin verdict của model.
- Safety bắt buộc finding high `active_restriction` đúng slot khi tool xác minh vùng đang có hiệu lực. Report gắn `active_restriction` cho slot thiếu bằng chứng, bỏ sót finding bắt buộc hoặc approve mâu thuẫn với facts sẽ bị từ chối và sửa tối đa hai lần, sau đó báo thiếu reviewer. Nguy cơ weather dùng rule/ngưỡng của validator D-07. Mobility có nhu cầu chưa xác nhận tạo `mobility_unverified`.
- `ItineraryResponse` thêm `review_round`, `review_complete`, `requires_user_attention`, `has_high_findings`. Complete chỉ nói đủ reports, không phải chứng nhận an toàn. Luồng chưa chạy review trả `review_complete=false`, `requires_user_attention=true`; khi tạo itinerary mới phải xóa snapshot review cũ.
- `POST /api/trips/{trip_id}/itinerary/confirm`: nếu còn finding high mà không có `acknowledge_high_findings=true` thì trả 409, không ghi state. Người dùng vẫn có quyền quyết định sau khi đọc cảnh báo theo UC-06; acknowledgement ràng buộc `expected_version` qua optimistic concurrency. Xác nhận không xóa finding high hoặc đổi report thành approve. Phiên bản và vòng review đã xác nhận được ghi vào `state_json.itinerary.review_acknowledgement`.
- Contract không cần migration: bổ sung metadata trong JSON state hiện có. Service trùng `src/services/trip_review_service.py` không có caller đã được loại bỏ; service module và transaction của planner là đường thực thi chính.

### Ghi chú triển khai reviewer (15/11/2026)

- Backend thu thập facts trước model call bằng actor riêng: `local_reviewer` chỉ đọc POI/knowledge/travel; `budget_reviewer` chỉ đọc bảng giá POI; `safety_reviewer` đọc POI/restriction/weather. Reviewer không nhận session database hoặc tool ghi. Quyền được registry kiểm tra, không lấy từ output model.
- Budget nhận ngân sách từ profile, giá từng slot, subtotal đã biết và total `null` khi còn giá chưa xác minh. Giá 0 đã xác minh vẫn hợp lệ; không thay giá thiếu bằng 0.
- Safety nhận tuổi trẻ em và cờ `mobility_requires_confirmation`; ghi chú mobility thô không gửi sang provider. Thiếu knowledge/routing/weather được gắn `unavailable`, restriction `unknown` không mang nghĩa an toàn. POI hoặc restriction sai destination làm reviewer thất bại có kiểm soát.
- Structured output được thử sửa tối đa hai lần sau lần đầu, dùng lại facts. Sai reviewer, slot_ref hoặc verdict/findings không nhất quán cũng cần sửa. Timeout/provider error không kích hoạt schema repair. Hết giới hạn ghi missing reviewer, không giả approve.
- Trace lỗi parser ghi category cố định trong `rule`: `structured_parse_error`, `structured_schema_error`, `structured_shape_error`; không lưu raw response/prompt. Trace repair ghi `action=schema_repair`. Không cần thay schema database.
- Chẩn đoán timeout (16/11/2026): event `workflow_step`, `action=review_prompt` ghi `tokens_before/tokens_after` ước lượng trước/sau rút gọn knowledge; `model_call` ghi `prompt_chars`, `prompt_tokens`, `prompt_token_source`, `timeout_ms`, `retry_limit`, `output_token_limit` và duration, kể cả khi lỗi. Số token này chỉ tính messages, không phải usage tính phí hay token schema bổ sung của provider. Không lưu nội dung prompt.
- Knowledge gửi model tối đa hai excerpt/POI, 600 ký tự/excerpt và 6.000 ký tự evidence toàn vòng; giữ nguồn/chunk/doc/section và đánh dấu `excerpt_truncated`/`evidence_omitted`. POI chưa còn ngân sách evidence không được coi là đã kiểm chứng đầy đủ. Đính kèm knowledge vẫn giữ weather/routing cache chung của planner. Routing không có provider key và không có chặng cache còn hạn ghi `rule=routing_no_provider_no_fresh_cache`; dữ liệu vẫn `unavailable`, không suy diễn phút di chuyển.
- Sau hai vòng, mọi yêu cầu sửa còn lại đều đặt `requires_user_attention`; report high được giữ và API `/reviews` trả `has_high_findings`. Tiêu chí UI/eval vẫn cần kiểm chứng riêng.
- Kiểm chứng verdict với facts (16/11/2026): local expert không được approve vô điều kiện nếu chặng giữa hai slot trong ngày chưa xác minh trong itinerary hoặc thiếu kết quả routing có số phút hợp lệ. Bắt buộc `request_changes` và finding `rule=travel_time_unverified` cho từng slot đích còn thiếu. Không áp dụng cho slot đầu ngày; không diễn giải thiếu dữ liệu thành tuyến bất khả thi. Report không đáp ứng bị guardrail `review_travel_evidence` từ chối, dùng cùng giới hạn hai lần repair; hết giới hạn vẫn thiếu reviewer, không tự chế report thay model. Không thay DTO hoặc schema DB, không sửa các report cũ đã lưu.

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
