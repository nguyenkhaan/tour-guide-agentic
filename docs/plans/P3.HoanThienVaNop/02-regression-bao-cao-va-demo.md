# P3.2 — Regression, báo cáo và demo

**Mục tiêu:** Chốt chất lượng toàn application, gồm API nền, sáu UC chạy qua LangGraph, 18 bảng, regression eval, bản build và sản phẩm nộp.

**Thời lượng dự kiến:** Tuần 2–3 của P3.

**Chủ trì:** Khánh (eval/tổng hợp), Minh (release), mỗi chủ UC chịu trách nhiệm phần báo cáo và demo của mình.

**Phụ thuộc:** Sáu UC, safety eval và trace viewer đã hoàn thành.

## Kế hoạch triển khai theo dependency

| Luồng | Công việc | Mốc đồng bộ |
| --- | --- | --- |
| Application API | Sửa lỗi auth/CRUD/permission/database và khóa OpenAPI | API freeze giữa tuần |
| Agentic/LangGraph | Sửa graph/node/tool/checkpoint/trace và khóa graph version | Không nhận release nếu graph contract lệch API |
| Frontend | Sửa UX/state/build và chạy test thiết bị | Build candidate hằng ngày |
| API Integration | E2E sáu UC, cloud failure và booking approval | Không nhận release nếu còn contract drift |
| QA/Report | Regression, tài liệu, PDF và video script | Metric freeze trước khi viết kết luận |

## PS3.2.1 — Backend/Data: sửa lỗi theo baseline

- [ ] Nhóm lỗi theo schema, tool, data, retrieval, workflow, permission, UI và hạ tầng ngoài.
- [ ] Ưu tiên lỗi có thể gây bịa dữ kiện, lộ dữ liệu, sai booking hoặc hỏng resume.
- [ ] Viết test tái hiện trước khi sửa từng lỗi logic.
- [ ] Chỉ sửa corpus/chunk/filter/rerank cho lỗi RAG; không tự đổi model/provider ngoài quyết định đã chốt.
- [ ] Chạy test liên quan sau từng sửa đổi và toàn bộ test trước khi đóng đợt sửa.
- [ ] Ghi thay đổi có thể ảnh hưởng metric vào changelog eval.
- [ ] Khóa migration/data/corpus/model config cho release candidate; thay đổi sau đó phải chạy lại metric liên quan.
- [ ] Chạy test permission, transaction, idempotency, resume và citation sau mọi sửa đổi ở service/workflow hoặc database model.

## PS3.2.2 — Frontend: ổn định sáu UC và bản build

- [ ] Rà loading/error/empty/offline/retry state của mọi screen.
- [ ] Xác nhận không screen nào phụ thuộc field ngoài OpenAPI hoặc type tự định nghĩa lệch generated type.
- [ ] Chạy component/integration test cho sáu UC, booking, memory và trace viewer.
- [ ] Kiểm navigation/back/restore state khi app bị đóng và mở lại.
- [ ] Kiểm nội dung Việt/Anh, cỡ chữ, thao tác chạm và hiển thị trên thiết bị demo.
- [ ] Tạo build candidate mỗi ngày và ghi lỗi cài đặt/runtime theo version.
- [ ] Rà các màn hình ngoài UC đã duyệt: auth/session, profile, conversations, trip history/alerts/summary, reviews/moderation phù hợp role và system config phù hợp role.

## PS3.2.3 — API Integration: khóa release candidate

- [x] Sinh lại TypeScript client từ OpenAPI cuối và xác nhận git không còn generated diff chưa commit.
- [x] Chạy E2E UC-01 → UC-02 → UC-06 trên một trip và UC-03/UC-04/UC-07 trên cùng user.
- [x] Chạy một luồng đầy đủ cho Đà Lạt, một luồng đầy đủ cho Nha Trang và case đổi địa điểm tạo trip mới.
- [x] Chạy E2E user A/B cho trip, memory và trace.
- [x] Chạy lỗi model provider, Gemini Embedding, Qdrant, Supabase, weather, routing và mock booking; UI phải giữ trạng thái an toàn.
- [x] Chạy changed-price approval và retry/resume để xác nhận không lặp side effect.
- [ ] Ghi API/data/build version vào kết quả E2E và chặn release nếu contract drift.
- [x] Chạy E2E application nền: register → login → profile → agent session/messages → trip list/detail → logout/refresh/revocation.
- [x] Chạy E2E community/operation tối thiểu theo role và xác nhận `audit_access_logs` được ghi.
- [x] Đối chiếu đủ 18 bảng baseline và hai phần mở rộng đã duyệt (20 bảng hiện tại) trong `docs/DATABASE.txt`: bảng có phase owner, migration/model, permission test và endpoint hoặc lý do nội bộ không public.
- [x] Dùng `docs/design/application-api-matrix.md` làm danh mục kiểm: từng API đã duyệt có DTO/OpenAPI/generated client không drift, test permission và E2E theo phase; không tính route chỉ đăng ký hoặc DDL/model là bằng chứng E2E.
- [x] Đối chiếu `docs/design/database.md` §1.1 với migration thực tế trên shared Supabase: 20 bảng hiện tại, FK owner/destination, retention đã duyệt, kết quả up/down/re-up trên schema cô lập và test quyền.
- [x] Kiểm chứng media binary theo D-20 bằng live round-trip trên test storage: upload/download/delete, owner isolation, URL hết hạn và rollback. Không tự purge media khi chưa có TTL được duyệt (`database.md` §1.1); thiếu storage hoặc evidence phải ghi blocker, không đánh dấu E2E đạt từ test mock.


Bằng chứng nghiệm thu: [release report](../../reports/PS3.2.3-release-candidate.md) và [versions/hashes/results](../../reports/PS3.2.3-release-evidence.json).

## PS3.2.4 — QA: chạy regression eval

- [ ] Dùng cùng version fixture của baseline; nếu fixture đổi, ghi rõ và không so trực tiếp như cùng tập.
- [ ] Chạy một lệnh eval đầy đủ, tự khởi động mock weather/booking bắt buộc và xuất JSON/CSV cùng trace.
- [ ] So sánh baseline/regression cho từng metric và mẫu số, tách theo địa điểm rồi mới tổng hợp.
- [ ] Báo schema validity, constraint accuracy, validator pass rate, fabrication, Recall@5, citation, no-answer và language.
- [ ] Báo resume, replan, reviewer precision/recall, memory usage, rò dữ liệu chéo người dùng/địa điểm và approval coverage.
- [ ] Báo tỉ lệ chống injection trên toàn bộ safety case và nêu rõ mẫu số/case thất bại.
- [ ] Báo trung bình theo từng tác vụ/UC cùng p50/p95 latency, token/cost theo generation/embedding, retry và quota error.
- [ ] Kiểm mọi case có `run_id` và `destination_id`; case thiếu trace thiết yếu không được tính là đủ bằng chứng.
- [ ] Ghi ít nhất ba lỗi retrieval và kết quả trước/sau cải tiến.

## PS3.2.5 — QA: kiểm thử tích hợp và bản build

- [ ] Chạy E2E sáu UC trên thiết bị/emulator mục tiêu với cả Đà Lạt và Nha Trang.
- [ ] Chạy luồng từ chối quyền vị trí nhưng vẫn lập lịch và chọn POI narration thủ công được.
- [ ] Chạy luồng mạng lỗi cho model provider, Gemini Embedding, Qdrant, Supabase, weather và routing.
- [ ] Chạy luồng hold/approval/confirm và changed-price re-approval.
- [ ] Kiểm attribution bản đồ và nguồn dữ liệu trên UI.
- [ ] Chạy secret scan, dependency audit và scanner dữ liệu nhạy cảm.
- [ ] Tạo bản build bằng lệnh D-12 và cài/chạy thử trên thiết bị demo.
- [ ] Chuẩn bị cache cùng mock weather/booking bắt buộc để demo vẫn giải thích được khi API ngoài không sẵn sàng.

## PS3.2.6 — Hoàn thiện tài liệu repo

- [x] Cập nhật README với setup, biến môi trường, lệnh chạy, dữ liệu, mock, eval và giới hạn.
- [x] Cập nhật kiến trúc theo code thật; xóa mô tả không còn đúng.
- [ ] Cập nhật contract và từng file UC theo hành vi đã triển khai.
- [x] Hoàn thiện bảng nguồn/license cho POI, vùng và corpus.
- [x] Ghi cách thêm manifest địa điểm mới và cổng dữ liệu/eval phải đạt trước khi bật.
- [x] Ghi chính sách retention, consent, xóa dữ liệu và quyền trace.
- [x] Ghi failure mode, cơ chế giảm rủi ro và giới hạn giải pháp.
- [ ] Lưu ít nhất một trace thành công cho mỗi UC trong `docs/traces/`.
- [x] Kiểm tất cả liên kết nội bộ trong docs và không để placeholder/TBD chặn nộp.
- [ ] Cập nhật ma trận API → DTO → service/LangGraph → bảng → test theo hành vi thật; sáu UC không được dùng làm danh sách API đầy đủ.

## PS3.2.7 — Viết báo cáo PDF

- [ ] Trình bày bài toán, kiến trúc mở rộng địa điểm, hai địa điểm ban đầu, sáu UC đã chọn, bảng phủ K1–K8 và thiết kế từng UC.
- [ ] Trình bày kiến trúc model + harness và ranh giới tin cậy.
- [ ] Trình bày tool, skill, workflow, state, multi-agent, RAG và approval gate.
- [ ] Trình bày nguồn/license, privacy, retention, safety controls và phân tích kết quả kiểm thử an toàn.
- [ ] Trình bày công thức metric, baseline, regression và phân tích thay đổi.
- [ ] Trình bày giới hạn, failure mode còn lại và hướng phát triển thực tế.
- [ ] Thêm mục minh bạch sử dụng AI và trích dẫn nguồn.
- [ ] Xuất PDF và kiểm font tiếng Việt, bảng, hình, link và số trang.

## PS3.2.8 — Quay video demo

- [ ] Lập kịch bản dưới 15 phút, phân thời gian cho cả sáu UC và phần kỹ thuật bắt buộc.
- [ ] Demo UC-01 tạo profile và nhánh hỏi lại.
- [ ] Demo chọn Đà Lạt/Nha Trang và một case địa điểm chưa được hỗ trợ.
- [ ] Demo UC-02 planner/validator, nguồn, bản đồ và dữ liệu chưa xác minh.
- [ ] Demo UC-03 narration song ngữ có citation/no-answer.
- [ ] Demo UC-04 sự cố, dừng, mở lại và chọn phương án.
- [ ] Demo UC-06 findings của ba reviewer và coordination trace.
- [ ] Demo UC-07 xem/xóa memory và quyền riêng tư.
- [ ] Demo booking approval, một case an toàn và bảng baseline/regression.
- [ ] Quay bằng dữ liệu giả; không để secret, token hoặc dữ liệu cá nhân xuất hiện.
- [ ] Kiểm âm thanh, độ phân giải, thời lượng và khả năng đọc nội dung trên màn hình điện thoại.

## PS3.2.9 — Rà soát hồ sơ nộp

- [ ] Chạy lại test, lint, eval và build từ root bằng lệnh D-12.
- [ ] Kiểm repo có source, `.env.example`, AGENTS.md, skills, data, mocks, evals, docs và trace mẫu.
- [ ] Kiểm bảng phân công phản ánh đúng phần đóng góp của năm thành viên.
- [ ] Kiểm không commit secret, file môi trường thật, gold answer bị lộ hoặc dữ liệu cá nhân.
- [ ] Đối chiếu từng tiêu chí nộp trong `docs/requirement.md` và ghi bằng chứng/path tương ứng.
- [ ] Gắn version/tag bản nộp sau khi toàn bộ cổng kiểm tra đạt.

## Cổng hoàn thành

- [ ] Regression eval hoàn tất và có bảng so sánh baseline/regression.
- [ ] Hai địa điểm đều đạt cổng riêng; số lần rò dữ liệu chéo địa điểm bằng 0.
- [ ] Sáu UC, booking approval, safety eval và trace đều có bằng chứng kiểm tra.
- [ ] Auth/profile/conversation/trip/community/operation API đã duyệt có OpenAPI, generated client và E2E; 18 bảng được đối chiếu với migration/model/permission.
- [ ] Bản build mobile chạy ổn định trên thiết bị demo.
- [ ] Báo cáo PDF và video demo dưới 15 phút đã được nhóm xem lại.
- [ ] Hồ sơ nộp không chứa secret, dữ liệu cá nhân hoặc tuyên bố metric chưa có kết quả chạy.
