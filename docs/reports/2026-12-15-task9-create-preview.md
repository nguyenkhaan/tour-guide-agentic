# Task 9 — Tạo chuyến từ Chat tổng bằng preview

Baseline: fix/chatbot-assitant@977ea55. Scope: Task 9 trong docs/superpowers/plans/2026-12-15-travel-chatbots.md. Không triển khai Task 10–14.

## Thay đổi

- Graph phân biệt planning và giữ câu hỏi intake đang chờ; dịch vụ tái dùng run_plan_intake, hỏi từng field và lưu draft 24 giờ.
- Planner prepare_candidate chỉ tính toán; ready mới issue proposal 30 phút. Không gọi create_draft_plan_for_chat hoặc confirm từ model/OK.
- Thay yêu cầu/hủy intake vô hiệu preview cũ. Giữ identity JWT trong run record phía server, không trong graph state; planner nhận đúng session_jti.
- Proposal message giữ run binding để replay sau mất registry không chạy planner lại. Trước xác nhận không tạo trip; API proposal hiện có áp snapshot và kiểm OCC/dependencies/idempotency.
- Card hiển thị hồ sơ, ngày/stop, dữ kiện chưa xác minh, validator/reviewer findings và xác nhận cảnh báo cao; confirm/cancel tách riêng memory. Mất response đối soát GET, không tự retry POST. PlanBoardCard chỉ xuất hiện sau applied và mở được lịch trình.
- Thêm regression unit, component, PostgreSQL HTTP và E2E auth. Generated OpenAPI/types và danh sách CI cập nhật cùng thay đổi.

## Bằng chứng đã chạy

- Backend ruff format/check và mypy: PASS. Nhóm unit intake/graph/selection/candidate/proposal: 65 PASS; thêm test cancel intake sau đó trong module Task9: 7 PASS.
- PostgreSQL integration trên schema test đã có: assistant_chat_api + itinerary_proposal_api 11 PASS; sau bổ sung mô phỏng mất registry, assistant_chat_api chạy lại 6 PASS. Ca mới preview→confirm→retry chạy riêng PASS, chứng minh đúng một trip và snapshot itinerary đã xem; lớp metadata bao ngoài được so sánh riêng đúng schema. Một lượt trước từng nhận transient HTTP503 database; không thay cấu hình hoặc thêm retry để che lỗi, lượt chạy lại đã tới và xác minh commit. Preview/cancel/replay không tạo trip trước xác nhận.
- Mobile Bun 1.3.14 (binary chính thức trong /tmp, không thay runtime global): lint, typecheck, api:check-generated PASS; Jest 78 suites/771 tests PASS; bun run test:integration 10 PASS.
- Component tests preview: xác nhận bằng nút, hủy, expired/superseded/cancelled/applied và GET đối soát khi mất response; regression screen hiện có PASS (15 tests tập trung sau bản UI cuối). Thẻ kết quả lấy status/itinerary_confirmation từ TripResponse thực, không gán mặc định draft.
- bun run test:e2e -- e2e/assistant-chat.spec.ts: 2 PASS (mobile/tablet), chỉ kiểm API auth gồm get/confirm/cancel proposal, không phải browser preview journey.
- Secret scan PASS; git diff --check PASS.

## Giới hạn nghiệm thu

Chưa chạy LLM live/eval chất lượng ngữ nghĩa; fake models không chứng minh chất lượng hiểu ý định của provider thật. Chưa chạy browser journey create-preview/confirm/cancel/revise hoàn chỉnh: AssistantChatScreen đã đăng ký route nhưng các lối vào production vẫn legacy trước Task13. Không thêm lối vào/debug route để vượt cutover. Step5 của Task9 giữ chưa tick đầy đủ đến khi có bằng chứng này; không coi auth E2E là bằng chứng UI journey.

Không sửa .env, chạy migration/DDL hoặc thay provider/model. Test DB chỉ dùng schema đã cấu hình qua fixture an toàn hiện có. Không thay lockfile. docs/design.md, chatbot.md và các phần Task khác của plan được bảo toàn.
