# Kế hoạch triển khai Tour Guide Agent

Bộ kế hoạch này chia dự án thành 3 giai đoạn lớn theo `docs/phase-plan.md`. Mỗi file là một phase con có thể giao cho nhóm thực hiện và kiểm tra độc lập.

## Cách triển khai song song

Mỗi phase con có bốn luồng chạy cùng lúc. Thứ tự Step 1, Step 2, Step 3 dùng để trình bày và theo dõi, **không có nghĩa phải hoàn thành backend rồi mới bắt đầu frontend**.

| Luồng | Công việc | Cách không bị chặn |
| --- | --- | --- |
| Backend/Agent | FastAPI, schema, workflow, tool, repository và test | Phát OpenAPI/fixture sớm cho FE |
| Frontend | React Native, navigation, screen, state, API client và component test | Dùng generated type + mock adapter trước khi API thật sẵn sàng |
| Data/Infrastructure | Supabase, Qdrant, migration, secret, mock service, POI, corpus và nguồn | Làm từ P1, không chờ agent hoàn thiện |
| QA/API Integration | Contract test, eval fixture, E2E và trace | Kiểm contract hằng ngày, tích hợp từng endpoint đã xong |

### Nhịp làm việc trong mỗi phase

1. Đầu phase: khóa request/response, error envelope, fixture ID và các trạng thái UI.
2. FE và BE cùng bắt đầu: BE triển khai endpoint; FE triển khai bằng mock response đúng contract.
3. Giữa phase: chạy contract test, sinh lại TypeScript type từ OpenAPI và sửa lệch contract ngay.
4. Cuối phase: đổi FE sang HTTP adapter, chạy integration/E2E và giữ mock adapter cho test/demo lỗi.
5. Một thay đổi contract chỉ được merge khi cập nhật đồng thời Pydantic/OpenAPI, generated type, mock và test.

## Thứ tự thực hiện

| Giai đoạn | Thời lượng | Phase con | Kết quả chính |
| --- | --- | --- | --- |
| P1 — Bootstrap dự án | Tuần 1 | [P1/01-khoi-tao-nen-tang.md](P1/01-khoi-tao-nen-tang.md) | Repo, CI, FE/BE scaffold, database/cloud, contract và source inventory |
| P1 — Bootstrap dự án | Tuần 2 | [P1/02-luong-doc-uc01.md](P1/02-luong-doc-uc01.md) | UC-01 end-to-end, agent loop, dữ liệu seed và ít nhất 10 eval case |
| P2 — Mở rộng năng lực | Tuần 3 | [P2/01-du-lieu-va-uc02.md](P2/01-du-lieu-va-uc02.md) | Dataset POI, tool thật, planner/validator, lịch trình và bản đồ UC-02 |
| P2 — Mở rộng năng lực | Tuần 4 | [P2/02-rag-va-uc03.md](P2/02-rag-va-uc03.md) | Corpus ≥60 tài liệu, Qdrant, narration UI và UC-03 có citation |
| P2 — Mở rộng năng lực | Tuần 5 | [P2/03-state-workflow-va-uc04.md](P2/03-state-workflow-va-uc04.md) | LangGraph, checkpoint/resume, compaction, incident UI và booking approval |
| P3 — Hoàn thiện và báo cáo | Tuần 6 | [P3/01-uc06-uc07-an-toan-va-trace.md](P3/01-uc06-uc07-an-toan-va-trace.md) | Multi-agent UC-06, memory UC-07, safety eval và trace viewer |
| P3 — Hoàn thiện và báo cáo | Tuần 7 | [P3/02-regression-bao-cao-va-demo.md](P3/02-regression-bao-cao-va-demo.md) | Regression, bản build, báo cáo PDF, video demo và hồ sơ nộp |

## Ma trận độ phủ

| Hạng mục bắt buộc | Phase chịu trách nhiệm chính |
| --- | --- |
| Repo, CI, lệnh root, FastAPI và React Native scaffold | P1.1 |
| Supabase, Qdrant, migration, secret và môi trường shared dev/demo | P1.1; hoàn thiện theo P2.3/P3.1 |
| Tìm nguồn, license, source inventory | Bắt đầu P1.1, seed ở P1.2, đủ POI ở P2.1, đủ corpus ở P2.2 |
| Agent loop ≥2 tool, ≥1 skill và trace từng bước | P1.1–P1.2 |
| UC-01 và ≥10 eval case end-to-end | P1.2 |
| UC-02, weather/routing, validator và bản đồ | P2.1 |
| UC-03, RAG song ngữ và citation | P2.2 |
| LangGraph, checkpoint/resume, compaction, UC-04 | P2.3 |
| Mock booking và human approval | P2.3 |
| UC-06 multi-agent và reviewer permission | P3.1 |
| UC-07 memory, consent, isolation và expiry | P3.1 |
| Trace viewer và ≥5 safety attack case | P3.1 |
| Baseline/regression eval, full E2E và build | P3.1–P3.2 |
| Báo cáo PDF, video ≤15 phút và hồ sơ nộp | P3.2 |

## Nguyên tắc dùng chung

- Chỉ hỗ trợ Đà Lạt, chuyến đi 1–5 ngày, nhóm 1–6 người, tiếng Việt và tiếng Anh.
- Sáu use case phải hoàn thành là UC-01, UC-02, UC-03, UC-04, UC-06 và UC-07.
- Backend dùng Python 3.12 + FastAPI; frontend dùng React Native + TypeScript.
- Chỉ FastAPI gọi Gemini, Qdrant, Supabase, Open-Meteo và openrouteservice. Không đưa secret vào ứng dụng React Native.
- Dữ liệu thiếu phải để `null` và có trạng thái “chưa xác minh”; không dùng giá trị đoán để vượt validator.
- Mọi thay đổi state hoặc booking phải kiểm quyền theo `user_id` lấy từ JWT; không tin `user_id` từ request body.
- Mỗi task phải có test phù hợp và trace đủ để giải thích kết quả.
- Gold answer của eval không được đưa vào prompt, tool hoặc context của agent.
- Không mở rộng sang thành phố thứ hai, thanh toán thật, OTA thật, TTS hoặc UC ngoài phạm vi trước khi sáu UC chính đạt cổng hoàn thành.
- Chưa ghi lệnh install/dev/test/lint/eval/build cho đến khi manifest thật được tạo trong P1. Sau đó cập nhật D-12 và dùng đúng các lệnh đã chạy thành công.

## Cấu trúc repo dự kiến cần khóa trong P1

| Đường dẫn | Trách nhiệm |
| --- | --- |
| `backend/app/api/` | FastAPI router, auth dependency và response mapping |
| `backend/app/domain/` | Pydantic/domain model và error envelope |
| `backend/app/workflows/` | Agent/LangGraph workflow theo UC |
| `backend/app/tools/` | Tool registry và client dịch vụ ngoài |
| `backend/app/repositories/` | Truy cập Supabase; mọi query kiểm owner |
| `backend/migrations/` | Migration versioned cho state, memory, trace và approval |
| `backend/tests/` | Unit, contract và integration test Python |
| `mobile/src/api/generated/` | Type/API client sinh từ OpenAPI; không sửa tay |
| `mobile/src/api/mock/` | Mock adapter cùng interface với HTTP adapter |
| `mobile/src/features/` | Screen/component/state theo từng UC |
| `mobile/tests/` | Component và integration test React Native |
| `data/destinations/da-lat/` | POI, knowledge, vùng hạn chế, travel cache và inventory nguồn |
| `data/sources/` | URL ứng viên, license, ngày lấy, người kiểm và trạng thái duyệt |
| `skills/` | Contract của `itinerary-planning` và ít nhất một skill dùng lại khác |
| `mocks/` | Mock weather, routing và booking có thể bơm lỗi |
| `evals/` | Fixture, gold answer tách biệt, runner và kết quả baseline/regression |
| `docs/traces/` | Trace mẫu đã che dữ liệu, ít nhất một trace thành công cho mỗi UC |

Nếu cấu trúc scaffold thực tế khác, nhóm phải cập nhật bảng này và các path trong phase liên quan trước khi tiếp tục.

## Môi trường và database/cloud

| Môi trường | Mục đích | Quy tắc dữ liệu |
| --- | --- | --- |
| Local dev | FE/BE phát triển với mock/fake provider | Chỉ fixture synthetic hoặc dữ liệu công khai |
| Shared dev | Tích hợp FastAPI với Supabase/Qdrant/API thật | Dataset dev có version, không có PII |
| Demo | Quay video và trình bày | Snapshot đã kiểm nguồn, có cache/mock dự phòng |

- Supabase Postgres Free là database managed cho trip state, memory và trace; mobile không kết nối trực tiếp.
- Qdrant Cloud Free là index có thể dựng lại; corpus và manifest trong repo mới là nguồn gốc.
- Secret chỉ nằm ở backend environment hoặc CI secret store; `.env.example` chỉ chứa tên biến.
- CI mặc định chạy fake provider; cloud integration job chỉ chạy trong môi trường được cấp secret.
- Migration phải versioned, chạy lặp an toàn trên database mới và có test owner/retention trước khi dùng chung.

## Quy trình tìm kiếm và duyệt nguồn

- [ ] Ghi URL ứng viên vào `data/sources/` trước khi đưa nội dung vào POI/corpus.
- [ ] Kiểm đơn vị xuất bản, ngày cập nhật, nội dung sử dụng và điều kiện/license.
- [ ] Gắn trạng thái `approved`, `needs_review` hoặc `rejected`; chỉ `approved` được phát hành.
- [ ] Giữ giờ, giá và vùng nguy hiểm chưa xác minh ở `null/unknown`.
- [ ] Một người thu thập và một người khác kiểm mẫu nguồn quan trọng.
- [ ] Mọi POI/chunk/eval factual phải truy được về inventory entry và URL gốc.

## Quy tắc hoàn thành một phase con

- Tất cả checklist bắt buộc đã được đánh dấu.
- Backend test, frontend test, contract test, lint và eval liên quan chạy bằng lệnh thật đã ghi ở D-12.
- FE chạy được với mock từ đầu phase và với API thật tại integration gate.
- OpenAPI, generated TypeScript type, mock response và endpoint thật không lệch contract.
- Migration liên quan chạy được trên shared dev và có test quyền/retention.
- Không còn lỗi mức chặn trong tiêu chí nghiệm thu của phase.
- Contract và tài liệu liên quan đã được cập nhật theo hành vi thật của hệ thống.
- Có người khác chủ sở hữu review các phần an toàn, quyền dữ liệu hoặc contract dùng chung.
