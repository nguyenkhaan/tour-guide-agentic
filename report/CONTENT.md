# Nội dung báo cáo SE373: TGA Lang Thang

## 1. Mục lục

```text
Báo cáo
├── Phần đầu
│   ├── Lời cảm ơn
│   ├── Mục lục
│   ├── Danh sách hình vẽ
│   ├── Danh sách bảng
│   ├── Danh sách từ viết tắt
│   └── Tóm tắt đồ án
├── Mở đầu
│   ├── Lý do chọn đề tài
│   ├── Mục tiêu của đề tài
│   ├── Đối tượng và phạm vi nghiên cứu
│   ├── Phương pháp thực hiện
│   └── Bố cục báo cáo
├── Chương 1. Tổng quan đề tài
│   ├── 1.1 Bối cảnh và bài toán
│   │   ├── 1.1.1 Khó khăn của du khách trước và trong chuyến đi
│   │   └── 1.1.2 Rủi ro thông tin sai và vai trò của harness
│   ├── 1.2 Mục tiêu và người dùng mục tiêu
│   │   ├── 1.2.1 Mục tiêu của hệ thống
│   │   └── 1.2.2 Chân dung người dùng
│   ├── 1.3 Phạm vi đề tài
│   │   ├── 1.3.1 Trong phạm vi
│   │   ├── 1.3.2 Ngoài phạm vi
│   │   └── 1.3.3 Điểm đến hỗ trợ: Đà Lạt và Nha Trang
│   ├── 1.4 Danh sách use case và bảng phủ kiến thức K1–K8
│   │   ├── 1.4.1 Các use case đã chọn
│   │   └── 1.4.2 Bảng phủ mảng kiến thức K1–K8
│   └── 1.5 Tổ chức nhóm và phân công
│       ├── 1.5.1 Bảng phân công use case
│       ├── 1.5.2 Phân công phần harness và phần mềm
│       └── 1.5.3 Quy trình review chéo
├── Chương 2. Cơ sở lý thuyết và công nghệ sử dụng
│   ├── 2.1 Cơ sở lý thuyết về hệ thống Agentic AI
│   │   ├── 2.1.1 Mô hình ngôn ngữ lớn, structured output và agent loop (K1)
│   │   ├── 2.1.2 Tool use và skill (K2)
│   │   ├── 2.1.3 Retrieval-Augmented Generation (K3)
│   │   ├── 2.1.4 Memory, state và context compaction (K4)
│   │   ├── 2.1.5 Workflow và human-in-the-loop (K5)
│   │   ├── 2.1.6 Hệ đa agent (K6)
│   │   ├── 2.1.7 Kiểm chứng và đánh giá agent (K7)
│   │   └── 2.1.8 Bảo mật và khả năng quan sát (K8)
│   └── 2.2 Công nghệ sử dụng
│       ├── 2.2.1 Ứng dụng di động: Expo, React Native và TypeScript
│       ├── 2.2.2 Backend: FastAPI, Pydantic và SQLAlchemy async
│       ├── 2.2.3 LangGraph và LangChain
│       ├── 2.2.4 Supabase PostgreSQL
│       ├── 2.2.5 Qdrant Cloud và Gemini Embedding 2
│       ├── 2.2.6 Dịch vụ ngoài: Open-Meteo, openrouteservice và Google Routes
│       └── 2.2.7 Bản đồ: OpenStreetMap và Leaflet
├── Chương 3. Phân tích yêu cầu
│   ├── 3.1 Tác nhân và user story
│   ├── 3.2 Yêu cầu chức năng
│   │   ├── 3.2.1 Nhóm chức năng ứng dụng
│   │   └── 3.2.2 Nhóm chức năng agentic (UC-01 đến UC-07)
│   ├── 3.3 Yêu cầu phi chức năng
│   │   ├── 3.3.1 Tính trung thực dữ liệu
│   │   ├── 3.3.2 Bảo mật và quyền riêng tư
│   │   ├── 3.3.3 Hiệu năng, độ trễ và chi phí
│   │   └── 3.3.4 Khả năng mở rộng điểm đến
│   ├── 3.4 Sơ đồ use case tổng quát
│   └── 3.5 Các quyết định thiết kế và giả định
├── Chương 4. Thiết kế hệ thống
│   ├── 4.1 Kiến trúc tổng thể
│   │   ├── 4.1.1 Sơ đồ kiến trúc
│   │   ├── 4.1.2 Trách nhiệm của từng lớp
│   │   └── 4.1.3 Ranh giới tin cậy
│   ├── 4.2 Các lớp harness
│   │   ├── 4.2.1 Lớp model: đa nhà cung cấp và structured output
│   │   ├── 4.2.2 Tool registry và tool gateway
│   │   ├── 4.2.3 Skill dạng contract khai báo
│   │   ├── 4.2.4 State, checkpoint và context compaction
│   │   ├── 4.2.5 Memory dài hạn
│   │   ├── 4.2.6 Guardrail và approval gate
│   │   ├── 4.2.7 Trace và audit
│   │   └── 4.2.8 Eval runner
│   ├── 4.3 Thiết kế cơ sở dữ liệu
│   │   ├── 4.3.1 Sơ đồ quan hệ thực thể
│   │   ├── 4.3.2 Các bảng lõi của agent
│   │   ├── 4.3.3 Các bảng ứng dụng
│   │   └── 4.3.4 Kiểm soát đồng thời và chống lặp
│   ├── 4.4 Thiết kế API và contract
│   │   ├── 4.4.1 Quy ước API và định dạng lỗi
│   │   ├── 4.4.2 DTO và OpenAPI
│   │   └── 4.4.3 Sinh client cho ứng dụng di động
│   ├── 4.5 Dữ liệu điểm đến và kho tri thức
│   │   ├── 4.5.1 Manifest và DestinationRegistry
│   │   ├── 4.5.2 Dữ liệu POI
│   │   ├── 4.5.3 Vùng hạn chế và cảnh báo
│   │   ├── 4.5.4 Ma trận di chuyển
│   │   └── 4.5.5 Kho tri thức song ngữ
│   ├── 4.6 Xác thực và phân quyền
│   │   ├── 4.6.1 Xác thực bằng JWT
│   │   └── 4.6.2 Cô lập theo người dùng và theo điểm đến
│   └── 4.7 Thiết kế giao diện ứng dụng di động
│       ├── 4.7.1 Cấu trúc điều hướng
│       ├── 4.7.2 Các màn hình chính
│       └── 4.7.3 Bản đồ và trạng thái giao diện
├── Chương 5. Thiết kế và hiện thực các use case
│   ├── 5.1 UC-01: Thu thập nhu cầu thành hồ sơ chuyến đi
│   │   ├── 5.1.1 Mô tả và mảng kiến thức
│   │   ├── 5.1.2 Luồng xử lý (LangGraph workflow)
│   │   ├── 5.1.3 Schema đầu vào và đầu ra
│   │   ├── 5.1.4 Thành phần harness
│   │   ├── 5.1.5 Định tuyến plan, ask_user và unsupported
│   │   ├── 5.1.6 Phát hiện thông tin thiếu và mâu thuẫn
│   │   ├── 5.1.7 Xử lý lỗi
│   │   ├── 5.1.8 Giao diện người dùng
│   │   └── 5.1.9 Trace minh họa
│   ├── 5.2 UC-02: Lập lịch trình nhiều ngày có kiểm tra ràng buộc
│   │   ├── 5.2.1 – 5.2.4 Mô tả · Luồng xử lý · Schema · Thành phần harness
│   │   ├── 5.2.5 Skill itinerary-planning
│   │   ├── 5.2.6 Validator ràng buộc
│   │   ├── 5.2.7 Vòng lặp lập kế hoạch và sửa lỗi
│   │   └── 5.2.8 – 5.2.10 Xử lý lỗi · Giao diện người dùng · Trace minh họa
│   ├── 5.3 UC-03: Thuyết minh song ngữ có trích dẫn
│   │   ├── 5.3.1 – 5.3.4 Mô tả · Luồng xử lý · Schema · Thành phần harness
│   │   ├── 5.3.5 Pipeline ingestion, chunking và embedding
│   │   ├── 5.3.6 Truy xuất: dense, hybrid BM25 + RRF và reranking
│   │   ├── 5.3.7 Sinh câu trả lời và cơ chế checker
│   │   └── 5.3.8 – 5.3.10 Xử lý lỗi · Giao diện người dùng · Trace và kiểm tra hành vi
│   ├── 5.4 UC-04: Điều chỉnh lịch trình khi có sự cố
│   │   ├── 5.4.1 – 5.4.4 Mô tả · Luồng xử lý · Schema · Thành phần harness
│   │   ├── 5.4.5 Phân loại sự cố và phạm vi ảnh hưởng
│   │   ├── 5.4.6 Checkpoint, pending decision và resume
│   │   ├── 5.4.7 Context compaction
│   │   └── 5.4.8 – 5.4.10 Xử lý lỗi · Giao diện người dùng · Trace minh họa
│   ├── 5.5 UC-06: Planner và nhóm ba agent review
│   │   ├── 5.5.1 – 5.5.4 Mô tả · Luồng xử lý · Schema · Thành phần harness
│   │   ├── 5.5.5 Vai trò và quyền của từng reviewer
│   │   ├── 5.5.6 Giao thức phối hợp và giới hạn vòng lặp
│   │   ├── 5.5.7 ReviewReport và tổng hợp kết quả
│   │   └── 5.5.8 – 5.5.10 Xử lý lỗi · Giao diện người dùng · Trace minh họa
│   ├── 5.6 UC-07: Ghi nhớ sở thích qua nhiều chuyến đi
│   │   ├── 5.6.1 – 5.6.4 Mô tả · Luồng xử lý · Schema · Thành phần harness
│   │   ├── 5.6.5 Mô hình dữ liệu memory
│   │   ├── 5.6.6 Đồng thuận cho dữ liệu nhạy cảm
│   │   ├── 5.6.7 Cô lập, chỉnh sửa, xóa và hết hạn
│   │   └── 5.6.8 – 5.6.10 Xử lý lỗi · Giao diện người dùng · Trace minh họa
│   └── 5.7 Các năng lực ứng dụng bổ trợ
│       ├── 5.7.1 Tài khoản, phiên đăng nhập và khôi phục mật khẩu
│       ├── 5.7.2 Cẩm nang và hỏi đáp địa điểm
│       ├── 5.7.3 Trợ lý chuyến đi và trợ lý hành trình
│       ├── 5.7.4 Đặt chỗ giả lập và approval gate
│       └── 5.7.5 Quản lý media
├── Chương 6. Dữ liệu, quyền riêng tư và an toàn
│   ├── 6.1 Bảng nguồn và giấy phép dữ liệu
│   │   ├── 6.1.1 Nguồn dữ liệu POI
│   │   ├── 6.1.2 Nguồn kho tri thức
│   │   ├── 6.1.3 Nguồn vùng hạn chế
│   │   └── 6.1.4 Kiểm tra tính nhất quán của nguồn
│   ├── 6.2 Chính sách dữ liệu cá nhân
│   │   ├── 6.2.1 Dữ liệu vị trí
│   │   ├── 6.2.2 Bộ nhớ sở thích
│   │   ├── 6.2.3 Thời gian lưu giữ và tự động xóa
│   │   ├── 6.2.4 Quyền xem, sửa và xóa của người dùng
│   │   └── 6.2.5 Ranh giới dữ liệu khi gọi dịch vụ ngoài
│   ├── 6.3 Failure mode và cơ chế giảm rủi ro
│   │   ├── 6.3.1 Dịch vụ bên ngoài không khả dụng hoặc trả dữ liệu sai
│   │   ├── 6.3.2 Bảo toàn trạng thái khi lỗi hoặc gửi lặp
│   │   └── 6.3.3 Thiếu bằng chứng và câu hỏi ngoài phạm vi
│   ├── 6.4 Phân tích an toàn
│   │   ├── 6.4.1 Mô hình mối đe dọa
│   │   ├── 6.4.2 Các case tấn công và kết quả
│   │   └── 6.4.3 Phòng vệ nhiều lớp và điểm duyệt hành động
│   └── 6.5 Khả năng quan sát và trace
│       ├── 6.5.1 Run ID và các sự kiện trace
│       ├── 6.5.2 Che dữ liệu nhạy cảm trong trace
│       └── 6.5.3 Trình bày tiến trình trên ứng dụng
├── Chương 7. Kiểm thử và đánh giá
│   ├── 7.1 Phương pháp đánh giá
│   │   ├── 7.1.1 Khung eval harness
│   │   ├── 7.1.2 Bộ dữ liệu chấm và đáp án
│   │   └── 7.1.3 Dịch vụ giả lập và bơm lỗi
│   ├── 7.2 Chỉ số và ngưỡng đánh giá
│   ├── 7.3 Kết quả đánh giá theo use case
│   │   ├── 7.3.1 – 7.3.6 Kết quả UC-01 · UC-02 · UC-03 · UC-04 · UC-06 · UC-07
│   │   └── 7.3.7 Kết quả các case tấn công
│   ├── 7.4 Regression evaluation
│   │   └── 7.4.1 Đánh giá hồi quy UC-03 và so sánh cấu hình truy xuất
│   ├── 7.5 Token, chi phí và độ trễ
│   ├── 7.6 Phân tích lỗi
│   │   ├── 7.6.1 Các case truy xuất thất bại của UC-03
│   │   ├── 7.6.2 Cảnh báo sai của nhóm reviewer
│   │   └── 7.6.3 So sánh khi có và không có nhóm reviewer
│   └── 7.7 Kiểm thử phần mềm
│       ├── 7.7.1 Kiểm thử backend
│       ├── 7.7.2 Kiểm thử ứng dụng di động
│       └── 7.7.3 Pipeline CI
├── Chương 8. Triển khai và demo
│   ├── 8.1 Môi trường và cài đặt
│   ├── 8.2 Triển khai hệ thống
│   ├── 8.3 Kết quả giao diện
│   └── 8.4 Video demo và trace mẫu
├── Kết luận
│   ├── Kết quả đạt được
│   ├── Giới hạn của giải pháp
│   └── Hướng phát triển
└── Tài liệu tham khảo
```

## 2. Phân công

| STT | Section và file LaTeX | Người viết |
| :-: | --- | --- |
| 1 | Lời cảm ơn: `sections/front/thanks.tex` | Chưa phân công |
| 2 | Danh sách từ viết tắt: `sections/front/abbreviations.tex` | Chưa phân công |
| 3 | Tóm tắt đồ án: `sections/front/summary.tex` | Chưa phân công |
| 4 | Mở đầu: `sections/chapters/00-introduction.tex` | Minh |
| 5 | Chương 1. Tổng quan đề tài: `sections/chapters/01-overview.tex` | Minh |
| 6 | Chương 2. Cơ sở lý thuyết và công nghệ sử dụng: `sections/chapters/02-background.tex` | An |
| 7 | Chương 3. Phân tích yêu cầu: `sections/chapters/03-requirements.tex` | Thái |
| 8 | Chương 4. Thiết kế hệ thống: `sections/chapters/04-system-design.tex` | Nhân |
| 9 | 5.1 UC-01: Thu thập nhu cầu thành hồ sơ chuyến đi: `sections/chapters/05-use-cases/uc01-trip-profile.tex` | Thái |
| 10 | 5.2 UC-02: Lập lịch trình nhiều ngày có kiểm tra ràng buộc: `sections/chapters/05-use-cases/uc02-itinerary.tex` | Minh |
| 11 | 5.3 UC-03: Thuyết minh song ngữ có trích dẫn: `sections/chapters/05-use-cases/uc03-narration.tex` | Nhân |
| 12 | 5.4 UC-04: Điều chỉnh lịch trình khi có sự cố: `sections/chapters/05-use-cases/uc04-incident.tex` | An |
| 13 | 5.5 UC-06: Planner và nhóm ba agent review: `sections/chapters/05-use-cases/uc06-review.tex` | Khánh |
| 14 | 5.6 UC-07: Ghi nhớ sở thích qua nhiều chuyến đi: `sections/chapters/05-use-cases/uc07-memory.tex` | Khánh |
| 15 | 5.7 Các năng lực ứng dụng bổ trợ: `sections/chapters/05-use-cases/supporting-features.tex` | Chưa phân công |
| 16 | Chương 6. Dữ liệu, quyền riêng tư và an toàn: `sections/chapters/06-data-privacy-safety.tex` | Khánh |
| 17 | Chương 7. Kiểm thử và đánh giá: `sections/chapters/07-evaluation.tex` | An |
| 18 | Chương 8. Triển khai và demo: `sections/chapters/08-deployment-demo.tex` | Minh |
| 19 | Kết luận: `sections/chapters/09-conclusion.tex` | Thái |
