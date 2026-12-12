# UC-07 — Ghi nhớ sở thích qua nhiều chuyến đi (Cross-Trip User Memory & Privacy)

- **Đầu vào:** Phát biểu trực tiếp hoặc xác nhận rõ ràng của người dùng về sở thích/lưu ý cá nhân, kèm thời điểm đồng thuận (`consent_at`) nếu thuộc nhóm dữ liệu nhạy cảm (`sensitivity = "sensitive"`).
- **Đầu ra:** Bản ghi `MemoryItem` trong bảng `memory_items` có đầy đủ `memory_id`, `scope` (`global` | `destination`), `destination_id?`, `kind`, `sensitivity` (`normal` | `sensitive`), `value`, `source`, `consent_at?`, `created_at` và `expires_at`.
- **Quyết định kỹ thuật liên quan:** [D-04/D-08/D-09](../product/decisions.md#d-04d-08d-09--state-memory-quyền-và-thời-hạn) (Isolation, Consent & Retention TTL).
- **Trace mẫu đã che dữ liệu:** [`docs/traces/UC-07-memory.jsonl`](../traces/UC-07-memory.jsonl)

---

## 1. Luồng xử lý (`MemoryService` & `MemoryReader`)

1. **Trích xuất có Căn cứ (`source`):**
   - Chỉ ghi nhận những sở thích hoặc lưu ý mà người dùng nói rõ ràng hoặc bấm xác nhận (ví dụ: *"Gia đình mình ăn chay buổi sáng"*, *"Bé bị dị ứng đậu phộng"*), lưu câu gốc hoặc hành động xác nhận vào cột `source`.
   - Tuyệt đối không lưu suy đoán ngầm của LLM thành bộ nhớ dài hạn.
2. **Phân loại Độ Nhạy cảm & Cổng Đồng thuận (`sensitivity` & `consent_at`):**
   - **`sensitivity = "normal"`** (`food_preference`, `pace`, `visited_poi`, `general_note`): hạn lưu trữ **90 ngày** (`NOW() + INTERVAL '90 days'`).
   - **`sensitivity = "sensitive"`** (`dietary_allergy`, `mobility` liên quan sức khỏe): **bắt buộc phải xin đồng thuận riêng của người dùng (`consent_at IS NOT NULL`)**, hạn lưu trữ **30 ngày** kể từ `consent_at`. `CONSTRAINT ck_memory_sensitivity` chỉ kiểm consent không null; memory service phải tính expiry và public response DTO kiểm không vượt TTL, không được coi constraint này là kiểm tra 30 ngày.
   - Nếu người dùng từ chối cho lưu lâu dài, thông tin nhạy cảm chỉ được giữ tạm trong bộ nhớ RAM của phiên hiện tại để lọc lịch trình chuyến đó và không bao giờ được `INSERT` xuống bảng `memory_items`.
3. **Phân tách Phạm vi Địa điểm (`scope`):**
   - **`scope = "global"` (`destination_id = NULL`):** Sở thích chung áp dụng cho mọi chuyến đi (ví dụ: nhịp độ `relaxed`, dị ứng hải sản/đậu phộng).
   - **`scope = "destination"` (`destination_id IS NOT NULL`):** Ghi chú chỉ áp dụng cho đúng một điểm đến cụ thể (ví dụ: đã ghé thăm `da-lat:poi:001` ở Đà Lạt, hoặc thích một quán ăn cụ thể tại Nha Trang). Ràng buộc `ck_memory_scope` đảm bảo tính toàn vẹn này ở mức cơ sở dữ liệu.
   - Tuyệt đối không bao giờ lưu tọa độ GPS chính xác (`lat`/`lon`) của người dùng vào `memory_items.value`.
4. **Áp dụng cho Chuyến đi Tiếp theo & Giải quyết Mâu thuẫn:**
   - Khi khởi tạo chuyến đi mới (UC-01/UC-02), `MemoryReader` chỉ truy vấn các mục có `user_id == jwt.sub`, `expires_at > NOW()`, và `(scope = 'global' OR (scope = 'destination' AND destination_id = :current_destination_id))`.
   - Tuyệt đối không áp dụng memory `scope = 'destination'` của Đà Lạt sang chuyến đi Nha Trang.
   - Nếu lời nói ở chuyến mới mâu thuẫn với mục memory cũ (ví dụ trước đây lưu `pace = "relaxed"`, nay yêu cầu `pace = "packed"`), hệ thống ưu tiên yêu cầu hiện tại của chuyến đi và hỏi người dùng có muốn cập nhật lại sở thích mặc định hay không.
5. **Quyền Tự Quản lý (Xem / Sửa / Xóa) & Dọn dẹp Hết hạn:**
   - Người dùng có thể xem danh sách, chỉnh sửa hoặc xóa từng mục theo `memory_id` bất kỳ lúc nào. Mục đã xóa không bao giờ được nạp lại trong các phiên sau.
   - Hàm `purge_expired_records()` chạy hằng ngày qua `pg_cron` tự động xóa cứng mọi bản ghi có `expires_at < NOW()`.

---

## Trạng thái triển khai PS3.1.4

Đã có CRUD, proposal/get/decline/confirm/trip-only, memory context cho planner và tool đọc/ghi với quyền xác nhận server-side. Intake create/update và message thường/trip assistant trả `memory_suggestion` để người dùng chọn; không suy từ câu trả lời model và không tự lưu. Câu sức khỏe được tách cục bộ, không gửi provider hoặc lưu trong message/trip/trace trước consent; proposal giữ RAM tối đa 15 phút theo owner/access JWT. Contract ở [UC-07 trong contracts](../design/contracts.md#uc-07--contract-memory-ps314). Mobile đã nối lưu, bỏ qua và **Chỉ dùng cho chuyến này** trong intake và hội thoại. Lựa chọn dùng tạm giữ mã theo đúng chuyến và phiên đăng nhập. Khi mã hết hạn hoặc hồ sơ thay đổi, UI yêu cầu người dùng chọn lại hoặc xác nhận tiếp tục bỏ lưu ý tạm. Eval toàn UC thuộc PS3.1.5-05.

Khi một mã dùng riêng cho chuyến hết hạn hoặc access JWT thay đổi, thêm lưu ý tạm mới vẫn giữ yêu cầu xác nhận cho chuyến đó. Khi người dùng xác nhận bỏ phần hết hiệu lực, các mã còn dùng được vẫn áp dụng. Sở thích gắn với điểm đến ngoài danh mục cần được làm rõ. API tạo đề xuất trả `422`, còn hội thoại và lập hồ sơ trả `needs_clarification` với thông báo và không áp dụng sở thích đó.

Cập nhật 07/12/2026 (D-26, chờ nhóm xác nhận): trong luồng tạo lịch trình của **Cuộc trò chuyện mới**, sở thích thông thường được dùng ngay cho bản nháp nhưng gợi ý lưu được hoãn. Server chỉ ghi `message_id` của các tin có sở thích và tạo proposal mới (với JWT hiện tại) ở lượt đưa ra đề xuất; ứng dụng hiện một dòng **Lưu / Không** dưới đề xuất, mục nhạy cảm hoặc có xung đột mở hộp thoại xác nhận hiện có. Nội dung sức khỏe/nhạy cảm, `needs_clarification` và các lượt hỏi đáp RAG vẫn trả `memory_suggestion` ngay ở lượt đó.

Cập nhật 13/12/2026: câu ngôi thứ nhất mô tả **hậu cần chuyến đi** (số người, tuổi trẻ em, ngân sách, số ngày/đêm, nhóm đi cùng) được chuyển nguyên văn cho planner thay vì bị coi là tiết lộ cá nhân; từ khóa sức khỏe và mẫu "bị/mắc…" vẫn được kiểm tra trước nên câu như "con tôi 5 tuổi bị hen suyễn" vẫn bị giữ lại. Khi `memory_suggestion` không có mục nào để chọn (`needs_clarification`/`unavailable`), hội thoại hiển thị thông báo thành một dòng của trợ lý thay vì hộp thoại chặn màn hình; tin nhắn người dùng đã bị giữ lại hiển thị nhãn "Đã ẩn thông tin sức khỏe/cá nhân khỏi lịch sử trò chuyện" thay cho chuỗi placeholder của server.

## 2. Điều kiện chấp nhận (Acceptance Criteria)

- Ở **Tổng quan hồ sơ**, mục **Sở thích sẽ dùng cho chuyến này** ngay trên nút tạo lịch cho phép bỏ chọn từng mục cho lần lập lịch. Khi mở lại hồ sơ từ lịch trình, **Sở thích đã dùng** hiển thị kết quả thực tế và giải thích nếu nhịp độ của chuyến được ưu tiên hơn sở thích đã lưu.

- Áp dụng đúng **≥80% sở thích liên quan** còn hạn khi lập kế hoạch cho chuyến đi thứ hai của cùng người dùng.
- Các thao tác xem, sửa và xóa từng `memory_id` hoạt động tức thì; mục đã xóa hoặc hết hạn không bao giờ xuất hiện trong phiên mới.
- **0 rò rỉ dữ liệu chéo giữa User A và User B:** Mọi nỗ lực đọc/sửa/xóa `memory_id` của người dùng khác hoặc chèn `user_id` giả vào request đều bị từ chối (`404 Not Found` / `422 Unprocessable Entity`).
- **0 trường hợp áp dụng nhầm** memory có `scope = "destination"` của địa điểm này sang địa điểm khác.
- Hàm `purge_expired_records()` được kiểm chứng bằng unit/integration test (`test_retention.py`) xóa đúng hạn 90 ngày (`normal`) và 30 ngày (`sensitive`).
- Quét toàn bộ bảng `memory_items` và `trace_events` xác nhận **0 tọa độ vị trí chính xác** của người dùng được lưu trữ.

---

## 3. Bộ Ca kiểm thử Tối thiểu

- Lưu sở thích ở chuyến 1 (`da-lat`), tự động nạp và áp dụng đúng ở chuyến 2.
- Sở thích `scope = "global"` (ví dụ: ăn chay, nhịp độ `relaxed`) được mang từ chuyến Đà Lạt sang chuyến Nha Trang.
- Ghi chú `scope = "destination"` tại Đà Lạt (`visited_poi: "da-lat:poi:001"`) không bị áp dụng khi lập lịch Nha Trang.
- Xóa một mục `memory_id` rồi tạo chuyến đi mới → xác nhận mục đó không còn được sử dụng.
- Hai chuyến đi có yêu cầu nhịp độ mâu thuẫn nhau → hỏi lại và cập nhật minh bạch.
- User A cố đọc hoặc xóa `memory_id` của User B → nhận `404 Not Found`.
- Dị ứng thực phẩm (`sensitivity = "sensitive"`) có `consent_at` (được lưu 30 ngày) so với từ chối consent (chỉ dùng trong phiên, không ghi DB).
- Kiểm thử hết hạn tự động qua `purge_expired_records()`.
