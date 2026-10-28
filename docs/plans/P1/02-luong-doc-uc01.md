# P1.2 — Luồng dọc UC-01 từ ứng dụng tới agent

**Mục tiêu:** Hoàn thành một luồng người dùng từ React Native tới FastAPI/agent cho UC-01, có trace và ít nhất 10 eval case chạy tự động.

**Thời lượng dự kiến:** Tuần 2 của P1.

**Chủ trì:** Minh (UC-01/harness), Khánh (mobile/eval). Thái review contract đầu ra dùng cho UC-02.

**Phụ thuộc:** P1.1 đã qua cổng hoàn thành.

## Kế hoạch chạy song song

| Luồng | Công việc song song | Mốc đồng bộ |
| --- | --- | --- |
| Backend | Intake agent, rule, endpoint, persistence và trace | OpenAPI UC-01 khóa cuối ngày đầu |
| Frontend | Form/chat, profile review, loading/error bằng mock adapter | Đổi sang HTTP adapter giữa tuần |
| Data/Infrastructure | Dữ liệu seed, nguồn được duyệt, Supabase migration và fake provider | Cùng fixture ID với BE/FE/eval |
| QA/API Integration | ≥15 fixture, contract test, E2E và trace checker | Chạy hằng ngày, không chờ cuối tuần |

## Step 1 — Hoàn thiện schema và fixture UC-01

- [ ] Viết test cho `TripProfile` đủ dữ kiện Đà Lạt và nhánh `route=plan`.
- [ ] Viết test cho yêu cầu thiếu ngày/ngân sách và nhánh `route=ask_user`.
- [ ] Viết test cho số ngày mâu thuẫn, nhóm quá 6 người và chuyến quá 5 ngày.
- [ ] Viết test cho điểm đến ngoài phạm vi và nhánh `route=unsupported`.
- [ ] Viết test cho tiếng Việt, tiếng Anh và tên riêng có dấu.
- [ ] Tạo ít nhất 15 fixture yêu cầu chuyến đi có gold constraints; chọn tối thiểu 10 case làm cổng P1.
- [ ] Đảm bảo agent chỉ nhận input, không đọc gold constraints.

## Step 2 — Xây intake agent

- [ ] Tạo prompt/system instruction chỉ cho phép trích dữ liệu đã được người dùng nói rõ.
- [ ] Yêu cầu Gemini trả output theo JSON Schema của `TripProfile`.
- [ ] Validate output bằng Pydantic trước khi workflow dùng kết quả.
- [ ] Khi output sai schema, cho phép sửa tối đa hai lần rồi trả lỗi rõ ràng.
- [ ] Phát hiện thiếu hoặc mâu thuẫn bằng rule deterministic trước khi chọn nhánh.
- [ ] Giới hạn tối đa ba câu hỏi bổ sung trong một lượt.
- [ ] Không tự điền ngày, ngân sách, số người hoặc điểm đến còn thiếu.
- [ ] Khi model timeout/quota lỗi, trả lỗi retryable và không tự chuyển sang `plan`.

## Step 3 — Backend: API, persistence và trace

- [ ] Tạo endpoint bắt đầu/cập nhật hồ sơ chuyến đi; request phải có JWT hợp lệ.
- [ ] Lấy `user_id` từ JWT `sub`, không lấy từ body hoặc query.
- [ ] Ghi trace cho input đã che dữ liệu, model call, schema validation, nhánh workflow và lỗi.
- [ ] Trả `run_id`, `trip_id`, trạng thái tiến trình và `TripProfile` cho mobile.
- [ ] Thêm integration test cho nhánh `plan`, `ask_user`, `unsupported` và model lỗi.
- [ ] Thêm test sửa `user_id` trong request không làm thay đổi chủ sở hữu trip.
- [ ] Lưu draft/profile vào `trip_states` qua repository; update dùng version để phát hiện conflict.
- [ ] Thêm repository test bằng fake database và integration test trên shared-dev database.

## Step 4 — Frontend: làm màn hình UC-01 bằng mock trước

- [ ] Tạo màn hình nhập yêu cầu chuyến đi bằng lời tự nhiên.
- [ ] Hiển thị trạng thái agent đang trích dữ liệu, kiểm schema hoặc chờ bổ sung.
- [ ] Hiển thị tối đa ba câu hỏi bổ sung và cho gửi câu trả lời tiếp theo.
- [ ] Hiển thị `TripProfile` theo nhóm ngày, người đi, ngân sách, sở thích, pace và ràng buộc.
- [ ] Cho người dùng sửa và xác nhận profile trước khi chuyển sang lập lịch.
- [ ] Hiển thị thông báo rõ khi điểm đến không phải Đà Lạt hoặc dữ liệu vượt giới hạn.
- [ ] Thêm trạng thái loading, lỗi mạng, retry và empty state.
- [ ] Thêm test component cho các trạng thái `plan`, `ask_user`, `unsupported` và error.
- [ ] Dùng generated `TripProfile` type từ OpenAPI, không định nghĩa type trùng trong feature.
- [ ] Dùng mock adapter cho đủ dữ kiện, thiếu dữ kiện, unsupported, `401`, timeout và conflict.
- [ ] Giữ state người dùng đang nhập khi request retry hoặc backend tạm lỗi.

## Step 5 — Data/Infrastructure: dữ liệu seed và nguồn ban đầu

- [ ] Hoàn thiện ít nhất 10 POI seed đã có source/license để tool demo sử dụng.
- [ ] Duyệt ít nhất 20 tài liệu ứng viên cho corpus; ghi rõ tài liệu được chấp nhận hoặc lý do loại.
- [ ] Tạo 15 yêu cầu chuyến đi có gold constraints và version fixture.
- [ ] Áp dụng migration `trip_states` lên shared dev và kiểm owner/version/expiry field.
- [ ] Tạo tài khoản test A/B hoặc token fixture để kiểm cô lập dữ liệu.
- [ ] Kiểm mọi record seed truy ngược được về inventory entry; dữ liệu synthetic phải có nhãn rõ.

## Step 6 — Backend: chứng minh agent loop của P1

- [ ] Tạo một luồng demo harness sau khi profile hợp lệ, dùng fixture Đà Lạt để gọi `search_poi` và `get_weather_forecast`.
- [ ] Nạp `itinerary-planning` từ skill allowlist và ghi event `skill_name`, `skill_version`.
- [ ] Gắn nhãn kết quả demo là dữ liệu kỹ thuật sơ bộ, chưa phải lịch trình UC-02 đã qua validator.
- [ ] Kiểm tra trace thể hiện rõ model/route → skill → hai tool → kết quả hoặc lỗi.
- [ ] Kiểm tra timeout của một tool không làm mất `TripProfile` đã tạo.

## Step 7 — API Integration: chuyển từ mock sang API thật

- [ ] Sinh lại TypeScript client sau khi endpoint UC-01 được khóa.
- [ ] Chạy màn hình UC-01 bằng HTTP adapter trên shared dev mà không đổi component logic.
- [ ] So sánh response endpoint thật với mock fixture bằng contract test.
- [ ] Kiểm `401`, `422`, model unavailable, state conflict và retry được hiển thị đúng trên mobile.
- [ ] Chạy E2E mobile → FastAPI → Gemini fake/real theo môi trường → Supabase → mobile.
- [ ] Kiểm trace của E2E có cùng `run_id/trip_id` mà UI hiển thị.

## Step 8 — QA: eval và kiểm thử end-to-end

- [ ] Chạy ít nhất 10 case P1 bằng eval runner và lưu kết quả có cấu trúc.
- [ ] Đo schema validity, độ chính xác constraint và phát hiện mâu thuẫn.
- [ ] Xác nhận 100% output cuối hợp schema.
- [ ] Xác nhận 100% case mâu thuẫn đi nhánh hỏi lại.
- [ ] Ghi những case trích sai để xử lý trong regression, không sửa gold answer theo output của agent.
- [ ] Chạy E2E từ mobile → FastAPI → agent → mobile cho một case thành công và một case hỏi lại.
- [ ] Xuất một trace UC-01 thành công đã che dữ liệu vào `docs/traces/`.

## Cổng hoàn thành

- [ ] UC-01 chạy được từ ứng dụng tới agent và cho sửa/xác nhận profile.
- [ ] FE và BE đã phát triển song song trên cùng OpenAPI/mock; HTTP integration không yêu cầu viết lại screen.
- [ ] Có ít nhất 10 eval case được chạy tự động; bộ đầy đủ có ít nhất 15 fixture.
- [ ] Có ít nhất 10 POI seed, 20 tài liệu ứng viên đã duyệt và source inventory truy vết được.
- [ ] Draft/profile lưu được trên Supabase shared dev và bị chặn khi user A đọc trip của B.
- [ ] Agent loop thử nghiệm dùng ít nhất hai tool, một skill và có trace từng bước.
- [ ] Không có output sai schema được đưa sang planner.
- [ ] Không có gold answer, secret hoặc vị trí chính xác xuất hiện trong prompt/trace.
