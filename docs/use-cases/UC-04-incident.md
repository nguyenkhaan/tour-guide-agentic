# UC-04 — Điều chỉnh lịch trình theo sự cố, Checkpoint, Compaction và Tiếp tục (Incident & Resume)

- **Đầu vào:** `TripState` hiện tại (`trip_states.state_json` kèm `version`) và sự cố phát sinh do người dùng hoặc cảnh báo thời tiết nêu (`heavy_rain`, `poi_closed`, `delay`, `fatigue`, `other`).
- **Đầu ra:** Bản ghi `pending_decision` chứa `1..3` phương án thay thế đã qua validator UC-02 (kèm tác động chi phí `cost_delta_vnd` và cờ `requires_booking_change`), sau đó cập nhật lịch trình nguyên tử chỉ khi người dùng xác nhận lựa chọn.
- **Quyết định kỹ thuật liên quan:** [D-04/D-08](../product/decisions.md#d-04d-08d-09--state-memory-quyền-và-thời-hạn) (State & OCC), [D-13](../product/decisions.md#d-13--compaction-có-thể-triển-khai-lại) (Context Compaction), Migration `0007_trip_state_checkpoint.sql`.
- **Trace mẫu đã che dữ liệu:** [`docs/traces/UC-04-incident.jsonl`](../traces/UC-04-incident.jsonl)

---

## 1. Luồng xử lý (`IncidentWorkflow`, Checkpoint & Compaction)

1. **Kiểm tra Lịch trình Gốc rồi Ghi Checkpoint:**
   - Trước khi ghi checkpoint hay gọi planner, chạy validator tất định của UC-02 trên lịch trình đã lưu. Sự cố chỉ được lập lại các ngày bị ảnh hưởng, nên nếu lịch gốc có lỗi mức `error` ở ngày được giữ nguyên hoặc lỗi toàn chuyến không gắn slot (ví dụ lịch tạo trước quy tắc khách sạn, thiếu slot nhận phòng/xuất phát/trả phòng), trả `409` với chi tiết `Saved itinerary must be re-optimized before reporting`, không tăng `version`. Mobile hướng người dùng tới "Tối ưu lại lịch trình" toàn bộ chuyến.
   - Planner của sự cố dùng cấu hình model cho lập kế hoạch (`purpose="planning"`: timeout ≥ 60 giây, ≥ 4096 output token) như UC-02.
   - Lưu `last_checkpoint` (`checkpoint_id`, `node`, `state_version`, `saved_at`) gắn chặt với `destination_id` hiện tại trước khi thực hiện bất kỳ bước lập lại kế hoạch nào.
   - Phân loại sự cố (`heavy_rain`, `poi_closed`, `delay`, `fatigue`) và xác định phạm vi slot bị ảnh hưởng (`affected_slot_ids`).
2. **Bảo toàn Slot Đã Hoàn thành & Đặt chỗ Đã Xác nhận:**
   - Khóa cứng toàn bộ các slot nằm trong `completed_slot_ids` (không bao giờ sửa đổi quá khứ).
   - Các slot gắn với đặt chỗ đã xác nhận (`bookings` có `status = "confirmed"`) được giữ nguyên; nếu một phương án bắt buộc phải thay đổi slot có đặt chỗ, phải đặt `requires_booking_change = true` và yêu cầu phê duyệt riêng qua Human Approval Gate.
3. **Nén Ngữ cảnh Tự động khi Phiên Dài (Compaction — D-13):**
   - Với mỗi cấu hình model, hệ thống tính `effective_prompt_budget = min(12000, floor(context_window_tokens * 0.60))`.
   - Khi tổng token đầu vào đạt **≥75% `effective_prompt_budget`** (luôn chừa tối thiểu **≥2.000 token** cho đầu ra), bước `compaction` tự động tóm tắt lịch sử vào `state_json.compaction_summary` với **đủ 5 mục bắt buộc**:
     1. `goal` (Mục tiêu chuyến đi)
     2. `constraints` (Các ràng buộc cứng và ngân sách)
     3. `completed_slots` (Các slot đã hoàn thành)
     4. `current_status` (Trạng thái hiện tại của chuyến đi)
     5. `open_issues_next_steps` (Vấn đề đang mở và bước tiếp theo)
        *(Kèm theo `trip_id`, `destination_id`, `state_version` và `preserved_references`).*
   - **Nơi chạy:** trước mỗi lần gọi model của planner khi lập lại kế hoạch do sự cố. Prompt được tách thành *lịch sử* (`previous_draft`, `previous_slots`) và *input mới*; chỉ phần lịch sử được thay bằng tóm tắt. Tóm tắt dựng từ checkpoint `incident_before_replan` (`state_version` = version của checkpoint đó), ghi sự cố đang xử lý vào `open_issues_next_steps`, giữ `slot_id` của booking đã xác nhận trong `preserved_references`, và được lưu vào `state_json.compaction_summary` cùng lần checkpoint `incident_awaiting_user` (không tăng thêm version). Nén xong vẫn vượt budget thì phương án của model bị loại, phương án giảm hoạt động tất định vẫn được đưa ra. Thiếu `AGENT_CONTEXT_WINDOW_TOKENS` thì báo `503` trước checkpoint. Lập lịch UC-02 và replan thường không đổi prompt.
   - **Quyền riêng tư:** tóm tắt được gửi tới provider nên chỉ ghi số trẻ em (không ghi tuổi) và ghi `Mobility notes: present (not shared)` thay cho nội dung ghi chú di chuyển.
4. **Sinh 1–3 Phương án Thay thế & Tạm dừng Chờ Người dùng (Interrupt):**
   - Gọi planner một lần để tìm phương án thay hoặc dời hoạt động; planner vẫn có tối đa bốn vòng kiểm tra và sửa. Hướng *giảm hoạt động/nghỉ* được dựng tất định: bỏ các hoạt động bị ảnh hưởng (không bỏ slot đã hoàn thành, đã đặt chỗ hay slot khách sạn), chặng đi tới điểm kế tiếp chuyển `unverified` vì điểm xuất phát đã đổi. Phương án tất định không gọi model nên vẫn có thể dùng khi model timeout. Chỉ giữ các lịch khác nhau và hợp lệ; khi chỉ tìm được một phương án, giao diện thông báo rõ.
   - Điều kiện "đã xử lý sự cố" theo loại: `heavy_rain` chỉ buộc bỏ hoạt động **ngoài trời** chồng giờ với slot ngoài trời bị ảnh hưởng (hoạt động trong nhà được giữ); `poi_closed` không còn POI đó trong ngày; `delay` không giữ POI ở giờ cũ hoặc sớm hơn; `fatigue` ngày nhẹ hơn (ít đi bộ, ít hoạt động hoặc ít thời gian hoạt động) và không tăng đi bộ; `other` phải thay đổi slot bị ảnh hưởng. Phương án trùng hệt lịch cũ bị loại.
   - Slot đã hoàn thành/đã đặt chỗ giữ nguyên địa điểm, giờ và dữ liệu; nếu điểm đứng trước nó thay đổi thì chặng đi tới nó chuyển `unverified` thay vì loại cả phương án. Lỗi tra cứu POI do model (ví dụ `not_found`) không làm hỏng phương án; chỉ lỗi nhà cung cấp `timeout`/`unavailable` mới loại.
   - Mỗi phương án được giữ hoặc loại đều ghi `validator_run` tại node `incident_option_check` với `decision` (lý do) và `violation_refs`, không chứa dữ liệu lịch trình.
   - Tìm kiếm POI thay thế trong **cùng `destination_id`** (ví dụ: chuyển từ hoạt động ngoài trời sang bảo tàng/dinh thự trong nhà khi mưa lớn), chạy lại validator tất định của UC-02 cho từng phương án.
   - Lưu danh sách phương án vào `state_json.pending_decision` (`decision_id`, `incident_type`, `scope`, `affected_slot_ids`, `options[]`), tăng `version`, commit transaction và **đóng `AsyncSession`** trong lúc chờ người dùng lựa chọn.
5. **Khôi phục Phiên (Resume) & Cập nhật Nguyên tử (Atomic Commit):**
   - Nếu ứng dụng đóng hoặc mất mạng giữa chừng (kể cả ngắt 2 lần liên tiếp), khi mở lại hệ thống đọc `trip_states` từ checkpoint và trả lại đúng `pending_decision` đang chờ mà không sinh lại hay nhân bản slot.
   - Khi người dùng gửi lựa chọn (`decision_id`, `option_id`, `expected_version`), server kiểm tra đồng thời `version == expected_version` (OCC): nếu hợp lệ thì áp dụng `replacement_slots`, xóa `pending_decision`, nâng `version = version + 1` và ghi checkpoint mới; nếu lệch version thì trả `409 Conflict`.

---

## 2. Điều kiện chấp nhận (Acceptance Criteria)

- **100% khôi phục chính xác** sau khi ngắt phiên ở trạng thái chờ quyết định (`pending_decision`), thử nghiệm cả ngắt 1 lần và 2 lần liên tiếp, không tạo slot trùng lặp.
- **100% bảo toàn** các slot đã hoàn thành (`completed_slot_ids`) 
- **≥85% phương án thay thế** trong bộ **≥8 kịch bản sự cố** vượt qua toàn bộ quy tắc validator của UC-02.
- Bản tóm tắt nén ngữ cảnh (`compaction_summary`) chứa đầy đủ **5 mục bắt buộc** theo D-13, ghi nhận `tokens_before`, `tokens_after` và `summary_ref` trong `trace_events`.
- Khi không có dự báo, phương án nêu rõ ngày chưa xác minh thời tiết; không suy đoán dự báo. Lỗi POI trước lúc commit giữ nguyên lịch trình trước sự cố.
- **0 POI của địa điểm khác** xuất hiện trong các phương án thay thế.

---

## 3. Bộ Ca kiểm thử Tối thiểu

- Mưa lớn bất chợt vào buổi chiều (`heavy_rain`) tại Đà Lạt và Nha Trang.
- Địa điểm tham quan đóng cửa đột xuất (`poi_closed`).
- Du khách trễ giờ 2 tiếng (`delay`), ảnh hưởng tới slot kế tiếp.
- Du khách mệt mỏi cần giảm nhịp độ (`fatigue`), rút bớt hoạt động đi bộ.
- Ngắt kết nối 1 lần và 2 lần liên tiếp trước khi bấm chọn phương án, sau đó resume.
- Phiên hội thoại dài kích hoạt cơ chế nén ngữ cảnh (`compaction` tại ngưỡng 75% budget).
- Hai request chọn phương án gửi đồng thời với cùng `expected_version` (1 thành công, 1 nhận `409 Conflict`).
- Lịch trình cũ thiếu slot khách sạn ở ngày được giữ nguyên: trả `409` ngay, không gọi planner, không tăng `version`.
- Model timeout ở mọi hướng: vẫn trả phương án giảm hoạt động tất định; mưa lớn trên slot trong nhà không bị loại oan.
