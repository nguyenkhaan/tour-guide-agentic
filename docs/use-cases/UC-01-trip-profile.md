# UC-01 — Thu thập nhu cầu thành hồ sơ

**Người dùng:** du khách Việt hoặc Anh. **Đầu vào:** câu mô tả tự nhiên và các câu trả lời bổ sung. **Đầu ra:** `TripProfile` theo [contract](../design/contracts.md), kèm quyết định `plan`, `ask_user` hoặc `unsupported`.

## Luồng

1. Trích điểm đến, ngày, người đi, ngân sách, sở thích, pace, ngôn ngữ và ràng buộc cứng từ lời người dùng.
2. Chuẩn hóa thành schema; tra destination registry, kiểm ngày 1–5, 1–6 người và các mâu thuẫn (ví dụ số ngày không khớp ngày đi/về).
   Khi người dùng chọn ngày trên form/calendar, mobile gửi `start_date` và `end_date` ISO trong request create/update. Backend validate và dùng trực tiếp cặp ngày đã chọn, không phụ thuộc model trích lại từ `request_text`. Vẫn hỏi lại nếu người dùng nêu số ngày mâu thuẫn với cặp ngày; không tự suy ra số ngày đã phát biểu từ ngày bắt đầu/kết thúc.
3. Nếu thiếu dữ kiện cần để lập lịch hoặc có mâu thuẫn, ghi `missing_info`, chọn `ask_user` và hỏi tối đa ba câu cụ thể mỗi lượt. Không tự đoán ngày/ngân sách.
4. Nếu địa điểm không có hoặc chưa bật trong registry, chọn `unsupported` kèm giải thích. Nếu đủ dữ kiện, ghi `destination_id` và chọn `plan`.
5. Validate output; nếu model trả sai schema, sửa tối đa hai lần rồi báo lỗi rõ, không đưa object sai vào planner.

## Điều kiện chấp nhận

- 100% output qua schema; lỗi sửa không quá hai lần.
- Trích đúng ràng buộc cứng ≥90% trên ≥15 yêu cầu có đáp án.
- 100% case mâu thuẫn được hỏi lại; các trường hợp thiếu hỏi tối đa ba câu/lượt.
- Điểm đến ngoài phạm vi đi đúng nhánh và trace thể hiện quyết định.

## Case tối thiểu

Đủ dữ kiện Đà Lạt; đủ dữ kiện Nha Trang; thiếu ngày và ngân sách; số ngày mâu thuẫn; yêu cầu tiếng Anh; điểm đến Bangkok; thêm trường hợp người đi vượt 6 để kiểm giới hạn. Fixture không cấp gold constraints cho agent.

## Lỗi và phụ thuộc

Schema invalid hoặc model timeout trả trạng thái có thể thử lại, không tự chuyển `plan`. UI phải cho sửa profile trước khi lập lịch. UC-02 chỉ nhận profile có `route=plan` và đã qua schema.

API bắt đầu bằng `POST /api/trips` và cập nhật bằng `PATCH /api/trips/{trip_id}/profile`; cả hai yêu cầu JWT. Backend lưu profile vào `trip_states.state_json`, trả version để mobile gửi `expected_version` khi cập nhật. Mỗi lượt có `run_id` riêng; trace input chỉ ghi trạng thái đã che dữ liệu, model call, schema validation, route và lỗi, không lưu prompt hay request text thô. Nếu extraction lỗi, trạng thái trip trước đó giữ nguyên; trace lỗi vẫn được lưu.

