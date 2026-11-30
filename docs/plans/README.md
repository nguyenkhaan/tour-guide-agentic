# Kế hoạch triển khai Tour Guide Agent

> **Phạm vi bắt buộc:** sáu UC là các lát cắt agentic dùng để chấm, không phải toàn bộ backlog application. Mỗi phase phải đồng thời duy trì các năng lực nền và nghiệp vụ đã được duyệt mà luồng người dùng phụ thuộc vào, kể cả khi chúng không có mã UC. Mọi chức năng mobile cần API FastAPI/OpenAPI/generated client thật. Workflow agentic dùng LangGraph tại `apps/backend/src/agentic/`; không tạo top-level `ai/`, và không ép auth/CRUD/validator deterministic chạy qua graph.

Bộ kế hoạch này chia dự án thành 3 giai đoạn lớn theo `docs/phase-plan.md`. Mỗi file là một phase con có thể giao cho nhóm thực hiện và kiểm tra độc lập.

## Cách triển khai theo dependency

Từ sau P1.2, mỗi phase con có năm luồng phối hợp. Application API và Agentic/LangGraph phát triển song song trên cùng DTO/service/tool; Data/Infrastructure và QA cũng có thể chạy song song, nhưng Frontend chỉ nối dữ liệu sau khi FastAPI đã có endpoint hoạt động và OpenAPI tương ứng. Mỗi bước có mã theo định dạng `PSPhaseNumber.StepNumber`, ví dụ `PS1.1.1`, `PS1.2.1`.

| Luồng              | Công việc                                                               | Cách không bị chặn                                               |
| ------------------- | ------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| Application API     | FastAPI router/DTO, auth, CRUD, permission, transaction, database model và OpenAPI | Khóa endpoint + DTO trước; không chờ graph để hoàn thành CRUD deterministic |
| Agentic/LangGraph   | Graph/state/node, checkpoint/interrupt, model/tool/skill và trace | Dùng cùng DTO/service/tool đã khóa; không trả raw graph state ra API |
| Frontend            | React Native, navigation, screen, state, API client và component test    | Dùng generated client để gọi trực tiếp endpoint đã sẵn sàng         |
| Data/Infrastructure | Supabase, Qdrant, migration, secret, dịch vụ fault injection, POI, corpus và nguồn | Làm từ P1, không chờ agent hoàn thiện                    |
| QA/API Integration  | Contract test, eval fixture, E2E và trace                                | Kiểm contract hằng ngày, tích hợp từng endpoint đã xong      |

### Nhịp làm việc trong mỗi phase

1. Đầu phase: khóa request/response, error envelope, fixture ID, graph input/output và các trạng thái UI.
2. Application API hoàn thành endpoint tối thiểu và phát OpenAPI; Agentic/LangGraph được gọi qua service dùng cùng DTO, không thiết kế contract HTTP riêng.
3. FE sinh generated client từ OpenAPI và gọi FastAPI thật; không gọi LangGraph/provider/database trực tiếp.
4. Tích hợp từng endpoint đã hoàn thành, chạy contract/integration/E2E/eval liên tục; mock weather/booking chỉ dùng cho fault injection bắt buộc.
5. Một thay đổi contract chỉ được merge khi cập nhật đồng thời Pydantic, graph state liên quan, OpenAPI, generated type và test.

## Dependency nền sau P1.2

```text
P1.2 UC-01 đang triển khai
        |
        v
P1.3 Application API + LangGraph foundation
        |
        +--> P2.1 Trip API + itinerary graph (UC-02)
        +--> P2.2 Conversation/narration API + RAG graph (UC-03)
        +--> P2.3 State/alert/approval API + incident graph (UC-04)
        +--> P3.1 Review/memory/ops API + reviewer subgraph (UC-06/07)
        v
P3.2 full-application E2E + regression + release
```

## Thứ tự thực hiện

| Giai đoạn                      | Thời lượng | Phase con                                                                 | Kết quả chính                                                             |
| -------------------------------- | ------------- | ------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| P1 — Bootstrap dự án          | Tuần 1       | [P1.Boostrap/01-khoi-tao-nen-tang.md](P1.Boostrap/01-khoi-tao-nen-tang.md) | Repo, CI, FE/BE scaffold, database/cloud, contract và source inventory |
| P1 — Bootstrap dự án          | Tuần 2       | [P1.Boostrap/02-luong-doc-uc01.md](P1.Boostrap/02-luong-doc-uc01.md) | UC-01 end-to-end, agent loop, dữ liệu seed và ít nhất 10 eval case |
| P1 — Nền application/agentic  | Sau P1.2, trước P2.1 | [P1.Boostrap/03-application-api-va-langgraph.md](P1.Boostrap/03-application-api-va-langgraph.md) | Auth/session/profile/conversation API, nhóm bảng nền và LangGraph foundation |
| P2 — Mở rộng năng lực       | Tuần 3       | [P2.MoRongNangLuc/01-du-lieu-va-uc02.md](P2.MoRongNangLuc/01-du-lieu-va-uc02.md) | Trip API và itinerary graph; POI/tool/validator/bản đồ UC-02 |
| P2 — Mở rộng năng lực       | Tuần 4       | [P2.MoRongNangLuc/02-rag-va-uc03.md](P2.MoRongNangLuc/02-rag-va-uc03.md) | Narration API và RAG graph; corpus/Qdrant/citation UC-03 |
| P2 — Mở rộng năng lực       | Tuần 5       | [P2.MoRongNangLuc/03-state-workflow-va-uc04.md](P2.MoRongNangLuc/03-state-workflow-va-uc04.md) | State/alert/approval API và incident graph; checkpoint/resume UC-04 |
| P3 — Hoàn thiện và báo cáo | Tuần 6       | [P3.HoanThienVaNop/01-uc06-uc07-an-toan-va-trace.md](P3.HoanThienVaNop/01-uc06-uc07-an-toan-va-trace.md) | Review/memory/ops API, reviewer graph, safety và trace |
| P3 — Hoàn thiện và báo cáo | Tuần 7–8    | [P3.HoanThienVaNop/02-regression-bao-cao-va-demo.md](P3.HoanThienVaNop/02-regression-bao-cao-va-demo.md) | Full-application E2E, regression, build, báo cáo và demo |

## Ma trận độ phủ

| Hạng mục bắt buộc                                                 | Phase chịu trách nhiệm chính                                     |
| --------------------------------------------------------------------- | -------------------------------------------------------------------- |
| Repo, CI, lệnh root, FastAPI và React Native scaffold               | P1.1                                                                 |
| Supabase, Qdrant, migration, secret và môi trường shared dev/demo | P1.1; hoàn thiện theo P2.3/P3.1                                    |
| Tìm nguồn, license, source inventory                                | Bắt đầu P1.1, seed ở P1.2, đủ POI ở P2.1, đủ corpus ở P2.2 |
| Destination registry, manifest và cô lập dữ liệu theo địa điểm      | P1.1–P1.2; kiểm đầy đủ ở P2.1–P3.2                              |
| Agent loop ≥2 tool, ≥1 skill và trace từng bước                 | P1.1–P1.2                                                           |
| Sáu UC được chọn và bảng phủ đủ K1–K8                            | P1.1; xác nhận lại trong báo cáo P3.2                               |
| UC-01 và ≥10 eval case end-to-end                                   | P1.2                                                                 |
| `users`, `user_sessions`, `user_profiles`, `agent_sessions`, `messages`, `media_files` và API đã đủ điều kiện triển khai | P1.3 sở hữu; một phần khởi động từ P1.2, media binary vẫn unavailable |
| [Ma trận API application](../design/application-api-matrix.md): auth/profile/conversation, trip, community, operation, UC và endpoint media đang 503 | P1.3 khóa danh mục; từng phase sở hữu hoàn thiện DTO/OpenAPI/generated client/test/E2E |
| Nền LangGraph và đối chiếu kết quả UC-01                            | P1.2–P1.3                                                           |
| UC-02, weather/routing, validator và bản đồ                       | P2.1                                                                 |
| UC-03, RAG song ngữ và citation                                     | P2.2                                                                 |
| Workflow, checkpoint/resume, compaction, UC-04                        | P2.3                                                                 |
| Mock booking và human approval                                       | P2.3                                                                 |
| UC-06 multi-agent và reviewer permission                             | P3.1                                                                 |
| UC-07 memory, consent, isolation và expiry                           | P3.1                                                                 |
| Trace viewer và ≥5 safety attack case                               | P3.1                                                                 |
| `trip_alerts`, `trip_summaries`                                     | P2.3                                                                 |
| Reviews/moderation, `operator_proposals`, `audit_access_logs`, `system_configs` | P3.1 |
| [Sổ cái 18 bảng](../design/database.md#11-sổ-cái-18-bảng-và-phase-chịu-trách-nhiệm): 4 bảng baseline từ `0001`, 14 bảng thêm ở `0005`, hardening `0006/0007` | P1.3/P2.3/P3.1 theo owner chức năng; P3.2 đối chiếu migration/model/permission/E2E |
| Baseline/regression eval, full E2E và build                          | P3.1–P3.2                                                           |
| Báo cáo PDF, video ≤15 phút và hồ sơ nộp                      | P3.2                                                                 |

## Nguyên tắc dùng chung

- Kiến trúc hỗ trợ mở rộng địa điểm; lần triển khai đầu có Đà Lạt (`da-lat`) và Nha Trang (`nha-trang`), chuyến đi 1–5 ngày, nhóm 1–6 người, tiếng Việt và tiếng Anh.
- Sáu use case phải hoàn thành là UC-01, UC-02, UC-03, UC-04, UC-06 và UC-07.
- Backend dùng Python 3.12 + FastAPI; frontend dùng React Native + TypeScript.
- Backend dùng Pydantic request/response DTO, SQLAlchemy database model và `AsyncSession` theo từng request; service/workflow truy vấn trực tiếp qua biến `db` được inject.
- Chỉ FastAPI gọi model provider đã cấu hình, Gemini Embedding, Qdrant, Supabase, Open-Meteo và openrouteservice. Không đưa secret vào ứng dụng React Native.
- Dữ liệu thiếu phải để `null` và có trạng thái “chưa xác minh”; không dùng giá trị đoán để vượt validator.
- Mọi thay đổi state hoặc booking phải kiểm quyền theo `user_id` lấy từ JWT; không tin `user_id` từ request body.
- Mỗi task phải có test phù hợp và trace đủ để giải thích kết quả.
- Gold answer của eval không được đưa vào prompt, tool hoặc context của agent.
- Không thêm địa điểm ngoài hai manifest ban đầu, thanh toán thật, OTA thật hoặc UC ngoài phạm vi trước khi sáu UC chính đạt cổng hoàn thành.
  Ngoại lệ TTS theo D-26 ngày 29/11/2026 chỉ cho phép đọc thuyết minh trên thiết bị hoặc trình duyệt trong màn **Thuyết minh**, không thay thế cổng chất lượng UC-03.
- Chưa ghi lệnh install/dev/test/lint/eval/build cho đến khi manifest thật được tạo trong P1. Sau đó cập nhật D-12 và dùng đúng các lệnh đã chạy thành công.

## Cấu trúc repo dự kiến cần khóa trong P1

```text
.
├── apps/
│   ├── backend/
│   │   ├── src/
│   │   │   ├── api/
│   │   │   │   ├── routes/
│   │   │   │   └── dtos/
│   │   │   ├── models/
│   │   │   ├── services/
│   │   │   ├── agentic/
│   │   │   │   ├── model/
│   │   │   │   ├── state/
│   │   │   │   ├── workflows/
│   │   │   │   ├── tools/
│   │   │   │   ├── skills/
│   │   │   │   └── trace/
│   │   │   ├── modules/
│   │   │   │   └── mocks/
│   │   │   ├── core/
│   │   │   └── db.py
│   │   ├── migrations/
│   │   └── tests/
│   └── mobile/
│       ├── src/
│       └── tests/
├── data/
│   ├── destinations/
│   │   ├── da-lat/
│   │   │   └── manifest.yaml
│   │   └── nha-trang/
│   │       └── manifest.yaml
│   └── sources/
├── skills/
├── mocks/
├── evals/
└── docs/
    └── traces/
```

| Đường dẫn                 | Trách nhiệm                                                                  |
| ----------------------------- | ------------------------------------------------------------------------------ |
| `apps/backend/src/api/routes/`   | FastAPI router, auth dependency và response mapping                           |
| `apps/backend/src/api/dtos/`     | Pydantic request/response DTO, tool error và schema sinh OpenAPI               |
| `apps/backend/src/models/`       | SQLAlchemy model ánh xạ các bảng cần lưu                                      |
| `apps/backend/src/services/`     | Nghiệp vụ và truy vấn database trực tiếp bằng session được inject              |
| `apps/backend/src/agentic/workflows/` | Graph và node LangGraph cho các luồng agentic; không chứa API route hoặc ORM model |
| `apps/backend/src/agentic/state/` | State schema của graph, không phải ORM model                                  |
| `apps/backend/src/agentic/tools/`, `skills/`, `trace/`, `model/` | Tool registry, skill registry/runner, trace và lớp model LangChain multi-provider |
| `apps/backend/src/core/`         | Cấu hình (`setting.py`), Qdrant client (`qdrant.py`) và migration helper       |
| `apps/backend/src/modules/mocks/` | Mock router/weather và registry fixture chỉ dành cho mock/eval               |
| `apps/backend/src/db.py`         | Async engine, session factory và dependency `get_db()`                         |
| `apps/backend/migrations/`       | Migration versioned cho 18 bảng trong `docs/DATABASE.txt`, triển khai theo phase |
| `apps/backend/tests/`            | Unit, contract và integration test Python                                     |
| `apps/mobile/src/api/generated/` | Type/API client sinh từ OpenAPI; không sửa tay                              |
| `apps/mobile/src/api/client/`    | Cấu hình HTTP client, auth và ánh xạ lỗi cho generated client                 |
| `apps/mobile/src/features/`      | Screen/component/state theo từng UC                                           |
| `apps/mobile/tests/`             | Component và integration test React Native                                    |
| `data/destinations/<destination_id>/` | Manifest, POI, knowledge, vùng hạn chế, travel cache và inventory của từng địa điểm |
| `data/sources/`             | URL ứng viên, license, ngày lấy, người kiểm và trạng thái duyệt     |
| `skills/`                   | Contract của `itinerary-planning` và ít nhất một skill dùng lại khác |
| `mocks/`                    | Mock weather và booking bắt buộc, chỉ dùng để bơm lỗi dịch vụ ngoài       |
| `evals/`                    | Fixture, gold answer tách biệt, runner và kết quả baseline/regression     |
| `docs/traces/`              | Trace mẫu đã che dữ liệu, ít nhất một trace thành công cho mỗi UC   |

Nếu cấu trúc scaffold thực tế khác, nhóm phải cập nhật bảng này và các path trong phase liên quan trước khi tiếp tục.

## Môi trường và database/cloud

| Môi trường | Mục đích                                       | Quy tắc dữ liệu                                    |
| ------------- | ------------------------------------------------- | ----------------------------------------------------- |
| Local dev     | FE gọi FastAPI local qua HTTP; BE kết nối provider thật bằng secret dev | Chỉ fixture synthetic hoặc dữ liệu công khai |
| Shared dev    | Tích hợp FastAPI với Supabase/Qdrant/API thật | Dataset dev có version, không có PII               |
| Demo          | Quay video và trình bày                        | Snapshot đã kiểm nguồn; cache và mock weather/booking dự phòng |

- Supabase Postgres Free là database managed cho trip state, memory và trace; mobile không kết nối trực tiếp.
- Chỉ engine/session factory được dùng chung; mỗi request có một `AsyncSession` riêng và không trả SQLAlchemy model trực tiếp ra API.
- Qdrant Cloud Free là index có thể dựng lại; corpus và manifest trong repo mới là nguồn gốc.
- Secret chỉ nằm ở backend environment hoặc CI secret store; `.env.example` chỉ chứa tên biến.
- CI chạy contract/integration với FastAPI thật; chỉ mock weather/booking được khởi động để bơm lỗi theo yêu cầu, còn cloud integration chỉ chạy khi được cấp secret.
- Migration phải versioned, chạy lặp an toàn trên database mới và có test owner/retention trước khi dùng chung.

## Quy trình tìm kiếm và duyệt nguồn

- [ ] Ghi URL ứng viên và `destination_id` vào `data/sources/` trước khi đưa nội dung vào POI/corpus.
- [ ] Kiểm đơn vị xuất bản, ngày cập nhật, nội dung sử dụng và điều kiện/license.
- [ ] Gắn trạng thái `approved`, `needs_review` hoặc `rejected`; chỉ `approved` được phát hành.
- [ ] Giữ giờ, giá và vùng nguy hiểm chưa xác minh ở `null/unknown`.
- [ ] Một người thu thập và một người khác kiểm mẫu nguồn quan trọng.
- [ ] Mọi POI/chunk/eval factual phải truy được về inventory entry và URL gốc.
- [ ] Mỗi địa điểm đạt riêng ≥30 POI, ≥5 vùng hạn chế/nguy hiểm có nguồn và ≥60 tài liệu trước khi bật trong registry.

## Quy tắc hoàn thành một phase con

- Tất cả checklist bắt buộc đã được đánh dấu.
- Backend test, frontend test, contract test, lint và eval liên quan chạy bằng lệnh thật đã ghi ở D-12.
- Endpoint BE liên quan phải chạy được trước khi FE tích hợp và FE chỉ gọi qua generated HTTP client.
- OpenAPI, generated TypeScript type và endpoint thật không lệch contract.
- Migration liên quan chạy được trên shared dev và có test quyền/retention.
- Không còn lỗi mức chặn trong tiêu chí nghiệm thu của phase.
- Contract và tài liệu liên quan đã được cập nhật theo hành vi thật của hệ thống.
- Có người khác chủ sở hữu review các phần an toàn, quyền dữ liệu hoặc contract dùng chung.
