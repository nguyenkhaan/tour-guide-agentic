# P1.2 — Luồng dọc UC-01 từ ứng dụng tới agent

**Mục tiêu:** Hoàn thành một luồng người dùng từ React Native tới FastAPI/agent cho UC-01, có trace và ít nhất 10 eval case chạy tự động; đồng thời bắt đầu Application API và LangGraph trên chính luồng này để P2 không phải thay kiến trúc.

**Thời lượng dự kiến:** Tuần 2 của P1.

**Chủ trì:** Minh (UC-01/harness), Khánh (mobile/eval). Thái review contract đầu ra dùng cho UC-02.

**Phụ thuộc:** P1.1 đã qua cổng hoàn thành.

## Kế hoạch triển khai theo dependency

| Luồng              | Công việc                                                                   | Mốc đồng bộ                                                   |
| ------------------- | ----------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| Application API     | Auth/session tối thiểu, agent session/message, endpoint UC-01, persistence và OpenAPI | Endpoint thật gọi được trước khi FE tích hợp |
| Agentic/LangGraph   | Intake graph, rule deterministic, tool/skill và trace | Graph trả kết quả qua endpoint UC-01, không tạo API riêng |
| Frontend            | Form/chat và profile review tích hợp endpoint UC-01 đã chạy được     | Generated client được sinh sau khi OpenAPI khóa               |
| Data/Infrastructure | Dữ liệu seed, nguồn được duyệt, Supabase migration và provider config | Cùng fixture ID với BE/FE/eval                                  |
| QA/API Integration  | ≥15 fixture, contract test, E2E và trace checker                            | Chạy hằng ngày, không chờ cuối tuần                        |

## PS1.2.1 — Hoàn thiện DTO, schema và fixture UC-01

- [x] Định nghĩa `CreateTripProfileRequest`, `UpdateTripProfileRequest` và `TripProfileResponse`; không nhận/trả `user_id`.
- [x] Định nghĩa DTO structured output cho `TripProfile` với ba nhánh `plan`, `ask_user`, `unsupported` và `destination_id`.
- [x] Viết test cho `TripProfile` đủ dữ kiện Đà Lạt và Nha Trang với `destination_id` tương ứng, đi nhánh `route=plan`.
- [x] Viết test cho yêu cầu thiếu ngày/ngân sách và nhánh `route=ask_user`.
- [x] Viết test cho số ngày mâu thuẫn, nhóm quá 6 người và chuyến quá 5 ngày.
- [x] Viết test cho điểm đến ngoài phạm vi và nhánh `route=unsupported`.
- [x] Viết test cho tiếng Việt, tiếng Anh và tên riêng có dấu.
- [x] Tạo ít nhất 15 fixture yêu cầu chuyến đi có gold constraints; chọn tối thiểu 10 case làm cổng P1.
- [x] Đảm bảo agent chỉ nhận input, không đọc gold constraints.
- [x] Bổ sung `agent_session_id` vào request/response UC-01 khi chạy trong hội thoại; server phải kiểm session thuộc đúng JWT `sub` và cùng `destination_id` khi đã xác định.
- [x] Khóa DTO tối thiểu cho register/login/refresh/logout, `agent_sessions` và `messages`; không nhận/trả `user_id`, `password_hash` hoặc `refresh_token_hash`.

## PS1.2.2 — Xây intake agent

- [ ] Tạo prompt/system instruction chỉ cho phép trích dữ liệu đã được người dùng nói rõ.
- [ ] Yêu cầu model qua lớp LangChain multi-provider trả structured output theo schema của `TripProfile`.
- [ ] Validate output bằng Pydantic trước khi workflow dùng kết quả.
- [ ] Khi output sai schema, cho phép sửa tối đa hai lần rồi trả lỗi rõ ràng.
- [ ] Phát hiện thiếu hoặc mâu thuẫn bằng rule deterministic trước khi chọn nhánh.
- [ ] Giới hạn tối đa ba câu hỏi bổ sung trong một lượt.
- [ ] Không tự điền ngày, ngân sách, số người hoặc điểm đến còn thiếu.
- [ ] Khi model timeout/quota lỗi, trả lỗi retryable và không tự chuyển sang `plan`.
- [ ] Triển khai intake bằng LangGraph trong `apps/backend/src/agentic/workflows/intake/`, gồm node extract → deterministic validate/route → response; không đưa auth, CRUD hoặc database permission vào LLM node.
- [ ] Graph nhận owner/run/session từ context đã xác thực, không lấy `user_id` từ model output hoặc request body.

## PS1.2.3 — Backend: API, persistence và trace

- [x] Tạo endpoint bắt đầu/cập nhật hồ sơ chuyến đi; request phải có JWT hợp lệ.
- [x] Endpoint nhận request DTO và `db: AsyncSession = Depends(get_db)`; response trả qua DTO đã khóa.
- [x] Định nghĩa `TripStateModel` và migration `trip_states` tối thiểu cho UC-01, gồm owner, `destination_id`, version, state JSON, timestamp và expiry. Model và migration đã có từ trước; integration test xác nhận chúng hoạt động.
- [x] Lấy `user_id` từ JWT `sub`, không lấy từ body hoặc query.
- [x] Ghi trace cho input đã che dữ liệu, model call, schema validation, nhánh workflow và lỗi.
- [x] Trả `run_id`, `trip_id`, trạng thái tiến trình và `TripProfile` cho mobile.
- [x] Lưu và trả `destination_id`; mọi trace của trip mang cùng giá trị.
- [x] Thêm integration test cho nhánh `plan`, `ask_user`, `unsupported` và model lỗi.
- [x] Thêm test sửa `user_id` trong request không làm thay đổi chủ sở hữu trip.
- [x] Service lưu draft/profile vào `trip_states` trực tiếp bằng session được inject; update dùng owner filter và version để phát hiện conflict.
- [x] Thêm integration test override `get_db()` bằng session shared-dev cô lập; kiểm commit, rollback, stale version và cross-user.
- [x] Phát OpenAPI UC-01, sinh TypeScript type và chạy contract test trước khi frontend bắt đầu tích hợp.
- [ ] Tạo migration/model tối thiểu cho `users`, `user_sessions`, `user_profiles`, `agent_sessions`, `messages` theo `docs/DATABASE.txt`; không triển khai `media_files` nếu UC-01 chưa cần upload.
- [ ] Tạo `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`; password và refresh token chỉ lưu dạng hash.
- [ ] Tạo API tạo/list `agent_sessions` và list/create `messages`; mọi query lọc owner, session và destination khi có.
- [ ] Khi UC-01 nhận câu người dùng, lưu user message; khi graph trả profile/câu hỏi bổ sung, lưu assistant message với cùng `run_id` nhưng không lưu prompt/provider response thô.
- [ ] Router gọi intake graph qua workflow service; không import graph node trực tiếp và không trả raw graph state ra response.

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
- [ ] Thêm luồng register/login/logout tối thiểu và auth guard; mobile chỉ gọi FastAPI, không dùng Supabase Auth.
- [ ] Tạo hoặc mở `agent_sessions` trước khi gửi UC-01 và tải lại `messages` khi mở lại hội thoại.

## PS1.2.5 — Data/Infrastructure: dữ liệu seed và nguồn ban đầu

- [x] Hoàn thiện ít nhất 10 POI seed, gồm tối thiểu 5 POI mỗi địa điểm, đã có source/license để tool demo sử dụng.
- [x] Duyệt ít nhất 20 tài liệu ứng viên, gồm tối thiểu 10 tài liệu mỗi địa điểm; ghi rõ tài liệu được chấp nhận hoặc lý do loại.
- [x] Tạo 15 yêu cầu chuyến đi có gold constraints và version fixture.
- [ ] Áp dụng migration `trip_states` lên shared dev và kiểm owner/version/expiry field.
- [x] Tạo tài khoản test A/B hoặc token fixture để kiểm cô lập dữ liệu. Đã kiểm xác thực hai danh tính và truy vấn dữ liệu chuyến đi theo owner trong schema test.
- [x] Kiểm mọi record seed truy ngược được về inventory entry; dữ liệu synthetic phải có nhãn rõ.
- [ ] Áp dụng migration nhóm `users`, `user_sessions`, `user_profiles`, `agent_sessions`, `messages` trên schema test trước shared dev; test rollback không ảnh hưởng bốn bảng hiện có.
- [ ] Tạo fixture user/session A/B để kiểm owner cho auth, hội thoại và trip; không lưu token thô trong fixture hoặc log.

Bộ dữ liệu, fixture và cách xác nhận shared dev nằm trong [bàn giao PS1.2.5](../../reports/PS1.2.5-seed-and-test-data.md).

## PS1.2.6 — Backend: chứng minh agent loop của P1

[Bằng chứng demo API → harness](../../reports/PS1.2.6-api-harness-demo.md) ghi lệnh
chạy và kết quả integration test trên schema cô lập. Mục liên kết message qua API
hội thoại vẫn mở; PS1.2.3 cũng yêu cầu API tối thiểu và lưu message cùng `run_id`,
PS1.3.4 sở hữu API hội thoại đầy đủ.

- [x] Tạo luồng demo harness sau khi profile hợp lệ, dùng fixture của `destination_id` đã chọn để gọi `search_poi` và `get_weather_forecast`.
- [x] Nạp `itinerary-planning` từ skill allowlist và ghi event `skill_name`, `skill_version`.
- [x] Gắn nhãn kết quả demo là dữ liệu kỹ thuật sơ bộ, chưa phải lịch trình UC-02 đã qua validator.
- [x] Kiểm tra trace thể hiện rõ model/route → skill → hai tool → kết quả hoặc lỗi.
- [x] Kiểm tra timeout của một tool không làm mất `TripProfile` đã tạo.
- [x] Kiểm tool không nhận POI hoặc cache của địa điểm còn lại.
- [ ] Trace phải thể hiện LangGraph node/edge cùng tool/skill call; cùng `run_id`, `trip_id`, `agent_session_id` được liên kết qua API và `messages`.

## PS1.2.7 — API Integration: ổn định kết nối UC-01

- [ ] Sinh lại TypeScript client sau khi endpoint UC-01 được khóa.
- [ ] Chạy màn hình UC-01 bằng generated HTTP client trên shared dev.
- [ ] Kiểm response endpoint thật khớp OpenAPI bằng contract test.
- [ ] Kiểm `401`, `422`, model unavailable, state conflict và retry được hiển thị đúng trên mobile.
- [ ] Chạy E2E mobile → FastAPI → model provider đã cấu hình → Supabase → mobile.
- [ ] Kiểm trace của E2E có cùng `run_id/trip_id` mà UI hiển thị.
- [ ] Chạy E2E register → login → tạo `agent_sessions` → gửi message UC-01 → lưu `trip_states` → đọc lại `messages` sau khi mở app.
- [ ] Chạy refresh/logout và xác nhận session bị revoke không gọi được UC-01.

## PS1.2.8 — QA: eval và kiểm thử end-to-end

- [ ] Chạy ít nhất 10 case P1 bằng eval runner và lưu kết quả có cấu trúc.
- [ ] Đo schema validity, độ chính xác constraint và phát hiện mâu thuẫn; độ chính xác trích ràng buộc cứng phải đạt ít nhất 90% trên bộ 15 fixture.
- [ ] Xác nhận 100% output cuối hợp schema.
- [ ] Xác nhận 100% case mâu thuẫn đi nhánh hỏi lại.
- [ ] Ghi những case trích sai để xử lý trong regression, không sửa gold answer theo output của agent.
- [ ] Chạy E2E từ mobile → FastAPI → agent → mobile cho một case thành công và một case hỏi lại.
- [ ] Xuất một trace UC-01 thành công đã che dữ liệu vào `docs/traces/`.
- [ ] Chạy test A/B: user B không đọc `user_profiles`, `agent_sessions`, `messages`, `trip_states` hoặc trace của user A.
- [ ] Dùng lại fixture để đối chiếu kết quả/route UC-01 qua LangGraph vẫn đạt các ngưỡng đã khóa trong task này.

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
- [ ] Register/login/refresh/logout và agent session/message API chạy được qua generated client; không có plaintext password/refresh token.
- [ ] Intake UC-01 chạy bằng LangGraph trong backend và không đổi contract HTTP đã khóa.
