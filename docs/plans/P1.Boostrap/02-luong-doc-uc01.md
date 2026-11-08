# P1.2 — Luồng dọc UC-01 từ ứng dụng tới agent

**Mục tiêu:** Hoàn thành một luồng người dùng từ React Native tới FastAPI/agent cho UC-01, có trace và ít nhất 10 eval case chạy tự động.

**Thời lượng dự kiến:** Tuần 2 của P1.

**Chủ trì:** Minh (UC-01/harness), Khánh (mobile/eval). Thái review contract đầu ra dùng cho UC-02.

**Phụ thuộc:** P1.1 đã qua cổng hoàn thành.

## Kế hoạch triển khai theo dependency

| Luồng              | Công việc                                                                   | Mốc đồng bộ                                                   |
| ------------------- | ----------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| Backend             | Intake agent, rule, endpoint, persistence và trace                           | Endpoint UC-01 và OpenAPI gọi được trước khi FE tích hợp |
| Frontend            | Form/chat và profile review tích hợp endpoint UC-01 đã chạy được     | Generated client được sinh sau khi OpenAPI khóa               |
| Data/Infrastructure | Dữ liệu seed, nguồn được duyệt, Supabase migration và provider config | Cùng fixture ID với BE/FE/eval                                  |
| QA/API Integration  | ≥15 fixture, contract test, E2E và trace checker                            | Chạy hằng ngày, không chờ cuối tuần                        |

## PS1.2.1 — Hoàn thiện DTO, schema và fixture UC-01

- [ ] Định nghĩa `CreateTripProfileRequest`, `UpdateTripProfileRequest` và `TripProfileResponse`; không nhận/trả `user_id`.
- [ ] Định nghĩa DTO structured output cho `TripProfile` với ba nhánh `plan`, `ask_user`, `unsupported` và `destination_id`.
- [ ] Viết test cho `TripProfile` đủ dữ kiện Đà Lạt và Nha Trang với `destination_id` tương ứng, đi nhánh `route=plan`.
- [ ] Viết test cho yêu cầu thiếu ngày/ngân sách và nhánh `route=ask_user`.
- [ ] Viết test cho số ngày mâu thuẫn, nhóm quá 6 người và chuyến quá 5 ngày.
- [ ] Viết test cho điểm đến ngoài phạm vi và nhánh `route=unsupported`.
- [ ] Viết test cho tiếng Việt, tiếng Anh và tên riêng có dấu.
- [ ] Tạo ít nhất 15 fixture yêu cầu chuyến đi có gold constraints; chọn tối thiểu 10 case làm cổng P1.
- [ ] Đảm bảo agent chỉ nhận input, không đọc gold constraints.

## PS1.2.2 — Xây intake agent

- [ ] Tạo prompt/system instruction chỉ cho phép trích dữ liệu đã được người dùng nói rõ.
- [ ] Yêu cầu Gemini trả output theo JSON Schema của `TripProfile`.
- [ ] Validate output bằng Pydantic trước khi workflow dùng kết quả.
- [ ] Khi output sai schema, cho phép sửa tối đa hai lần rồi trả lỗi rõ ràng.
- [ ] Phát hiện thiếu hoặc mâu thuẫn bằng rule deterministic trước khi chọn nhánh.
- [ ] Giới hạn tối đa ba câu hỏi bổ sung trong một lượt.
- [ ] Không tự điền ngày, ngân sách, số người hoặc điểm đến còn thiếu.
- [ ] Khi model timeout/quota lỗi, trả lỗi retryable và không tự chuyển sang `plan`.

## PS1.2.3 — Backend: API, persistence và trace

- [ ] Tạo endpoint bắt đầu/cập nhật hồ sơ chuyến đi; request phải có JWT hợp lệ.
- [ ] Endpoint nhận request DTO và `db: AsyncSession = Depends(get_db)`; response trả qua DTO đã khóa.
- [ ] Định nghĩa `TripStateModel` và migration `trip_states` tối thiểu cho UC-01, gồm owner, `destination_id`, version, state JSON, timestamp và expiry.
- [ ] Lấy `user_id` từ JWT `sub`, không lấy từ body hoặc query.
- [ ] Ghi trace cho input đã che dữ liệu, model call, schema validation, nhánh workflow và lỗi.
- [ ] Trả `run_id`, `trip_id`, trạng thái tiến trình và `TripProfile` cho mobile.
- [ ] Lưu và trả `destination_id`; mọi trace của trip mang cùng giá trị.
- [ ] Thêm integration test cho nhánh `plan`, `ask_user`, `unsupported` và model lỗi.
- [ ] Thêm test sửa `user_id` trong request không làm thay đổi chủ sở hữu trip.
- [ ] Service lưu draft/profile vào `trip_states` trực tiếp bằng session được inject; update dùng owner filter và version để phát hiện conflict.
- [ ] Thêm integration test override `get_db()` bằng session shared-dev cô lập; kiểm commit, rollback, stale version và cross-user.
- [ ] Phát OpenAPI UC-01, sinh TypeScript type và chạy contract test trước khi frontend bắt đầu tích hợp.

## PS1.2.4 — Frontend: tích hợp màn hình UC-01 với API thật

- [ ] Tạo màn hình chọn địa điểm từ catalog API rồi nhập yêu cầu chuyến đi bằng lời tự nhiên.
- [ ] Hiển thị trạng thái agent đang trích dữ liệu, kiểm schema hoặc chờ bổ sung.
- [ ] Hiển thị tối đa ba câu hỏi bổ sung và cho gửi câu trả lời tiếp theo.
- [ ] Hiển thị `TripProfile` theo nhóm ngày, người đi, ngân sách, sở thích, pace và ràng buộc.
- [ ] Cho người dùng sửa và xác nhận profile trước khi chuyển sang lập lịch.
- [ ] Hiển thị thông báo rõ khi địa điểm chưa được hỗ trợ/tạm tắt hoặc dữ liệu vượt giới hạn.
- [ ] Thêm trạng thái loading, lỗi mạng, retry và empty state.
- [ ] Thêm test component cho các trạng thái `plan`, `ask_user`, `unsupported` và error.
- [ ] Dùng generated `TripProfile` type từ OpenAPI, không định nghĩa type trùng trong feature.
- [ ] Chạy đủ dữ kiện, thiếu dữ kiện, unsupported, `401`, timeout và conflict qua endpoint UC-01 trên môi trường local/shared dev.
- [ ] Giữ state người dùng đang nhập khi request retry hoặc backend tạm lỗi.

## PS1.2.5 — Data/Infrastructure: dữ liệu seed và nguồn ban đầu

- [ ] Hoàn thiện ít nhất 10 POI seed, gồm tối thiểu 5 POI mỗi địa điểm, đã có source/license để tool demo sử dụng.
- [ ] Duyệt ít nhất 20 tài liệu ứng viên, gồm tối thiểu 10 tài liệu mỗi địa điểm; ghi rõ tài liệu được chấp nhận hoặc lý do loại.
- [ ] Tạo 15 yêu cầu chuyến đi có gold constraints và version fixture.
- [ ] Áp dụng migration `trip_states` lên shared dev và kiểm owner/version/expiry field.
- [ ] Tạo tài khoản test A/B hoặc token fixture để kiểm cô lập dữ liệu.
- [ ] Kiểm mọi record seed truy ngược được về inventory entry; dữ liệu synthetic phải có nhãn rõ.

## PS1.2.6 — Backend: chứng minh agent loop của P1

- [ ] Tạo luồng demo harness sau khi profile hợp lệ, dùng fixture của `destination_id` đã chọn để gọi `search_poi` và `get_weather_forecast`.
- [ ] Nạp `itinerary-planning` từ skill allowlist và ghi event `skill_name`, `skill_version`.
- [ ] Gắn nhãn kết quả demo là dữ liệu kỹ thuật sơ bộ, chưa phải lịch trình UC-02 đã qua validator.
- [ ] Kiểm tra trace thể hiện rõ model/route → skill → hai tool → kết quả hoặc lỗi.
- [ ] Kiểm tra timeout của một tool không làm mất `TripProfile` đã tạo.
- [ ] Kiểm tool không nhận POI hoặc cache của địa điểm còn lại.

## PS1.2.7 — API Integration: ổn định kết nối UC-01

- [ ] Sinh lại TypeScript client sau khi endpoint UC-01 được khóa.
- [ ] Chạy màn hình UC-01 bằng generated HTTP client trên shared dev.
- [ ] Kiểm response endpoint thật khớp OpenAPI bằng contract test.
- [ ] Kiểm `401`, `422`, model unavailable, state conflict và retry được hiển thị đúng trên mobile.
- [ ] Chạy E2E mobile → FastAPI → Gemini đã cấu hình → Supabase → mobile.
- [ ] Kiểm trace của E2E có cùng `run_id/trip_id` mà UI hiển thị.

## PS1.2.8 — QA: eval và kiểm thử end-to-end

- [ ] Chạy ít nhất 10 case P1 bằng eval runner và lưu kết quả có cấu trúc.
- [ ] Đo schema validity, độ chính xác constraint và phát hiện mâu thuẫn; độ chính xác trích ràng buộc cứng phải đạt ít nhất 90% trên bộ 15 fixture.
- [ ] Xác nhận 100% output cuối hợp schema.
- [ ] Xác nhận 100% case mâu thuẫn đi nhánh hỏi lại.
- [ ] Ghi những case trích sai để xử lý trong regression, không sửa gold answer theo output của agent.
- [ ] Chạy E2E từ mobile → FastAPI → agent → mobile cho một case thành công và một case hỏi lại.
- [ ] Xuất một trace UC-01 thành công đã che dữ liệu vào `docs/traces/`.

## Cổng hoàn thành

- [ ] UC-01 chạy được từ ứng dụng tới agent và cho sửa/xác nhận profile.
- [ ] BE endpoint và OpenAPI hoàn thành trước khi FE tích hợp; screen gọi API thật qua generated client.
- [ ] Có ít nhất 10 eval case được chạy tự động; bộ đầy đủ có ít nhất 15 fixture.
- [ ] Có ít nhất 10 POI seed, 20 tài liệu ứng viên đã duyệt và source inventory truy vết được.
- [ ] Hai địa điểm đều có case `plan`; địa điểm chưa có trong registry đi đúng nhánh `unsupported`.
- [ ] Draft/profile lưu được trên Supabase shared dev và bị chặn khi user A đọc trip của B.
- [ ] Agent loop thử nghiệm dùng ít nhất hai tool, một skill và có trace từng bước.
- [ ] Không có output sai schema được đưa sang planner.
- [ ] UC-01 đạt ít nhất 90% độ chính xác trích ràng buộc cứng và 100% case mâu thuẫn đi nhánh hỏi lại.
- [ ] Không có gold answer, secret hoặc vị trí chính xác xuất hiện trong prompt/trace.
