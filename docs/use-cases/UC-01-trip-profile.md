# UC-01 — Thu thập nhu cầu thành hồ sơ chuyến đi (Trip Profile Intake)

- **Người dùng:** Du khách sử dụng tiếng Việt (`vi`) hoặc tiếng Anh (`en`).
- **Endpoint thực thi:** `POST /api/trips` (`CreateTripProfileRequest`) và `PATCH /api/trips/{trip_id}/profile` (`UpdateTripProfileRequest`).
- **Đầu vào:** Câu mô tả nhu cầu tự nhiên (`request_text`), `destination_id?`, `requested_destination?`, `language?` và các câu trả lời bổ sung hoặc chỉnh sửa trực tiếp (`profile`, `expected_version`).
- **Đầu ra:** `TripProfileResponse` (`src/api/dtos/trip_profile_response.py`) chứa `trip_id`, `run_id`, `destination_id`, `status` (`ready_for_plan`, `clarifying`, `unsupported`, `draft`), `version`, đối tượng `TripProfile` theo [contract](../design/contracts.md) kèm quyết định định tuyến `route` (`plan` | `ask_user` | `unsupported`) và `clarification_questions` (`0..3` câu hỏi).
- **Trace mẫu đã che dữ liệu:** [`docs/traces/UC-01-trip-profile.jsonl`](../traces/UC-01-trip-profile.jsonl)

---

## 1. Luồng xử lý (`TripProfileService` & `IntakeAgent`)

1. **Xác thực & Ngữ cảnh:** FastAPI xác thực Bearer JWT (`auth_middleware` → `CurrentUser`) để lấy `user_id` bất biến từ claim `sub` và khởi tạo `AsyncSession` theo request (`get_db()`).
2. **Trích xuất có cấu trúc:** `IntakeAgent` (LangGraph `extract_profile → route_profile → ask_user`, `src/agentic/workflows/intake/`; `TripProfileService` ở `src/modules/trip_profile/` chỉ gọi nó qua `TripWorkflow`) gọi lớp LangChain multi-provider (`src/agentic/model/`) để trích xuất điểm đến, `start_date`, `end_date`, `travelers` (`adults`, `children`, `mobility_notes`), `budget_vnd` (`total`, `includes`), `interests`, `pace` (`relaxed` | `moderate` | `packed`), `language` (`vi` | `en`) và `hard_constraints`.
   Form/calendar có thể gửi `profile_input` gồm ngày ISO, người đi/tuổi trẻ em, sở thích, pace và phương tiện. Giữ tương thích với client gửi `start_date`/`end_date` ở cấp request: phải gửi đủ cặp, validate 1–5 ngày và không mâu thuẫn với ngày trong `profile_input`. Backend dùng ngày đã chọn thay cho ngày model trích lại, vẫn hỏi nếu số ngày phát biểu mâu thuẫn. Không thay đổi schema database.
3. **Chuẩn hóa & Kiểm tra Ràng buộc Bằng Mã (`TripProfile` DTO):**
   - Đối chiếu điểm đến với `DestinationRegistry` (chỉ chấp nhận `da-lat` và `nha-trang`).
   - Kiểm tra độ dài chuyến đi từ `1..5` ngày (`0 <= (end_date - start_date).days <= 4`), tổng số người đi từ `1..6` người (`adults >= 1`), và phát hiện mâu thuẫn (ví dụ: người dùng nói đi 4 ngày nhưng khoảng `start_date`–`end_date` chỉ có 2 ngày, hoặc số người vượt quá 6).
4. **Quyết định Định tuyến (`route` & `status`):**
   - **`route = "plan"` (`status = "ready_for_plan"`):** Điểm đến hợp lệ trong registry, đủ ngày đi/về, số khách và tổng ngân sách (`budget_vnd.total != null`), `missing_info` và `clarification_questions` đều rỗng.
   - **`route = "ask_user"` (`status = "clarifying"`):** Thiếu dữ kiện bắt buộc hoặc có mâu thuẫn; các trường thiếu giữ nguyên `null` (tuyệt đối không tự đoán ngày hoặc ngân sách), liệt kê trong `missing_info` và sinh tối đa **3 câu hỏi làm rõ (`clarification_questions`)** cho mỗi lượt.
   - **`route = "unsupported"` (`status = "unsupported"`):** Điểm đến ngoài phạm vi hỗ trợ (ví dụ `"Bangkok"`, `"Huế"`, `"Phú Quốc"`); đặt `destination_id = null` và lưu tên nguyên văn vào `requested_destination` để giải thích rõ cho du khách.
5. **Tự sửa Schema & Lưu trữ Nguyên tử:**
   - Nếu model trả về JSON lệch schema, hệ thống thử sửa tối đa **2 lần** trước khi trả lỗi `503`/`422`; không bao giờ đẩy object sai sang bước lập lịch UC-02.
   - Lưu hồ sơ vào `trip_states.state_json` (trạng thái bảng ở mức `draft`, kiểm soát đồng thời qua `version` và `expected_version` — lệch version trả `409 Conflict`).
   - Ghi nhận sự kiện đã che mờ PII vào `trace_events` qua `DatabaseTraceSink`.
6. **Human-in-the-loop (`ask_user` + `interrupt`):** khi `route = "ask_user"` và `IntakeAgent` được tạo với checkpointer, node `ask_user` gọi LangGraph `interrupt()` kèm các câu hỏi; `IntakeAgent.resume(thread_id, answer)` nối câu trả lời (đã che PII) vào message, trích lại và định tuyến lại, tối đa **3 vòng**. Không có checkpointer thì node không làm gì và `collect()` trả ngay kết quả `ask_user`. **Hiện trạng:** `TripProfileService` chưa truyền checkpointer, nên API vẫn hỏi lại qua nhiều request `PATCH` với state trong `trip_states` (bước 5). Dùng `interrupt` trong API cần checkpoint bền vững (bảng mới), phải được duyệt và ghi vào `docs/product/decisions.md` trước.

---

## 2. Điều kiện chấp nhận (Acceptance Criteria)

- **100% output** vượt qua kiểm tra Pydantic schema `TripProfileResponse`; số lần thử sửa lỗi schema tối đa không quá **2 lần**.
- Trích xuất đúng ràng buộc cứng (`hard_constraints`, ngày, ngân sách, số khách) đạt **≥90%** trên bộ **≥15 yêu cầu chuyến đi** chuẩn (bằng chứng live 2026-12-14: 22/22 case đạt mọi ngưỡng, xem `evals/results/baselines/2026-12-14-uc01-intake-live.json`; bộ cũ để tham khảo: `evals/legacy/fixtures/uc01-trip-requests.json`; bộ mới thuộc suite `uc01-intake` trong `evals/suites.json`).
- **100% ca mâu thuẫn** (sai lệch số ngày, vượt 6 khách) được chuyển sang `ask_user` để hỏi lại; mỗi lượt hỏi tối đa **3 câu**.
- **100% điểm đến ngoài phạm vi** đi vào nhánh `unsupported` (`destination_id = null`) và được ghi vết quyết định rõ ràng trong `trace_events`.

---

## 3. Bộ Ca kiểm thử Tối thiểu

- Đủ dữ kiện tại Đà Lạt (`da-lat`) → `route = "plan"`.
- Đủ dữ kiện tại Nha Trang (`nha-trang`) → `route = "plan"`.
- Thiếu ngày khởi hành và tổng ngân sách → `route = "ask_user"` (hỏi ≤3 câu).
- Số ngày nói trong câu mâu thuẫn với `start_date`/`end_date` → `route = "ask_user"`.
- Yêu cầu bằng tiếng Anh (`language = "en"`) → phản hồi đúng ngôn ngữ.
- Điểm đến ngoài danh mục (`requested_destination = "Bangkok"`) → `route = "unsupported"`.
- Nhóm khách vượt quá 6 người → chặn bởi validator hoặc yêu cầu điều chỉnh.

---

## 4. Xử lý Lỗi & Phụ thuộc

- Khi model timeout hoặc không khả dụng sau khi retry, giữ nguyên phiên bản `trip_states` trước đó (nếu đang `PATCH`), ghi sự kiện lỗi vào `trace_events` và trả HTTP `503` theo `ErrorEnvelope` chuẩn (`{path, timestamp, detail}`).
- Truy cập `trip_id` của người dùng khác trả `404 Not Found` (cô lập chống dò quét).
- Bước lập lịch trình (UC-02) chỉ chấp nhận đầu vào khi `profile.route == "plan"` và `destination_id` đã khóa.

## 5. Gợi ý POI cho chuyến đi

Danh sách ứng viên được đọc đầy đủ từ catalog đã kiểm tra schema, đối chiếu nguồn `approved` và metadata xác minh, sau đó mới lọc `hard_constraints` và lấy tối đa 20 POI để gửi model. Backend chỉ tự xử lý loại trừ theo tên/ID **khớp chính xác một POI đã duyệt** (ví dụ `Không ghé địa điểm Hồ Tuyền Lâm`); ràng buộc khác, không nhận diện được hoặc nhập nhằng khiến API trả `needs_clarification` mà không gọi model. Chỉ gửi các giá trị tùy chọn có schema giới hạn (`interests`, `pace`, `transport`, `language`) cùng tên/ID/category/tags POI công khai cho model; không gửi chuỗi `hard_constraints` thô, vị trí chính xác hay thông tin cá nhân/nhạy cảm. Trạng thái `needs_clarification` trong trường hợp này chỉ báo cần xác nhận lại ràng buộc; endpoint chưa sinh câu hỏi bổ sung. Khi version/destination thay đổi trong lúc model chạy, backend trả `409` và lưu các event trace đã lọc dữ liệu vào DB mà không ghi đè trip; nếu destination thay đổi, trace gắn owner/run nhưng không gắn `trip_id` để tránh sai ràng buộc destination.

Sau khi có trip, client có thể yêu cầu gợi ý POI bằng `POST /api/trips/{trip_id}/suggestions` với `{ "expected_version": <version hiện tại> }`. Backend chỉ trả tối đa ba POI từ nguồn đã duyệt thuộc destination của trip; lý do do model tạo dựa trên dữ kiện được cung cấp, tên và nguồn do backend xác minh. API không tạo lịch trình, không lưu lựa chọn hay thay đổi version. Trạng thái `needs_clarification` tiếp tục sử dụng các câu hỏi từ intake; `unsupported` và `temporarily_unavailable` không chứa gợi ý. Version xung đột nhận `409`, trip không thuộc JWT nhận `404`, dữ liệu/model tạm lỗi nhận `503`. Theo cập nhật D-21 ngày 13/11/2026, wizard luôn đi qua TRIP-03. Profile đủ dữ kiện tải gợi ý thật theo trip/version; profile thiếu dữ kiện hiển thị tối đa ba câu hỏi. Câu trả lời hoặc lựa chọn POI được gửi qua PATCH. Nếu profile đã sẵn sàng từ trước và lưu mong muốn/POI thành công với `route=plan`, chuyển ngay sang TRIP-04, không tự gọi lại suggestions ở màn hình nằm dưới trong stack. Khi câu trả lời làm profile lần đầu đủ dữ kiện, ở lại TRIP-03 để hiển thị gợi ý đầu tiên; nếu vẫn thiếu thì hiển thị câu hỏi tiếp theo. Chỉ tải gợi ý version mới khi thực sự cần hiển thị TRIP-03; effect bị cleanup trước khi chạy (như StrictMode) không được gửi request. Lựa chọn POI là sở thích tùy chọn, không tự tạo ràng buộc bắt buộc.
