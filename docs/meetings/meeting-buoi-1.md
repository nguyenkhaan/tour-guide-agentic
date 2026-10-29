# Buổi họp 1 — Nắm dự án và chốt hướng triển khai

> Đánh dấu các ô `[ ]` khi đã thảo luận. Điền câu trả lời ngay sau **Kết luận:**. Nếu chưa quyết định được, ghi “Chưa chốt”, người tìm hiểu tiếp và hạn trả lời. Các liên kết dẫn đến tài liệu cần đọc hoặc sửa sau buổi họp.

## 1. Trình bày để cả nhóm hiểu cùng một dự án

- [X] **Vấn đề cần giải quyết:** Du khách cần một lịch trình phù hợp, có thể đổi khi trời mưa hoặc đến trễ, và được nghe giới thiệu về địa điểm. Hệ thống phải nói rõ thông tin lấy từ đâu và hỏi người dùng trước khi đặt chỗ. Xem [ý tưởng sản phẩm](../product/concept.md).
- [X] **Những gì nhóm sẽ làm:** Kiến trúc cho phép mở rộng địa điểm; lần triển khai đầu hỗ trợ Đà Lạt và Nha Trang, chuyến đi 1–5 ngày cho 1–6 người, bằng tiếng Việt hoặc tiếng Anh. Sáu chức năng chính (UC-01, 02, 03, 04, 06, 07) nằm trong [danh sách UC](../use-cases/README.md). Chức năng đặt chỗ chỉ dùng dịch vụ giả lập và vẫn cần người dùng xác nhận; xem [phạm vi dự án](../product/spec.md).
- [X] **Cho cả nhóm đi qua một ví dụ:** Du khách nói nhu cầu → agent lập lịch → validator kiểm giờ, đường đi và ngân sách → các reviewer góp ý → du khách xem lịch trên bản đồ → khi gặp sự cố, chọn phương án mới. Xem [luồng sử dụng](../product/spec.md#3-luồng-người-dùng-tối-thiểu) và [các màn hình](../design/interface.md).
- [X] **Cách chứng minh hệ thống làm đúng:** Mỗi UC cần eval cases và trace. Mỗi địa điểm phải có ít nhất 30 POI, 60 tài liệu tiếng Việt/Anh và 5 khu vực hạn chế hoặc nguy hiểm có nguồn; toàn dự án có 2 agent skills dùng lại được và 1 tool gọi qua HTTP thật. Xem [yêu cầu dữ liệu](../design/data-and-sources.md), [eval](../quality/evaluation.md) và [trace](../quality/observability.md).
- [X] **Giới hạn trong hai tháng:** Chỉ triển khai hai manifest ban đầu, không thêm địa điểm khác, chức năng mở rộng hoặc thanh toán thật. Cả nhóm thống nhất ưu tiên hệ thống chạy được, an toàn và có kết quả kiểm thử rõ ràng. Xem [phạm vi](../product/spec.md#2-phạm-vi-và-ranh-giới).

## 2. Chọn công nghệ cần dùng

- [X] **Ứng dụng cho du khách:** Chọn PWA (web dùng tốt trên điện thoại), React Native hoặc cách khác. Phương án chọn phải có bản đồ, xin quyền vị trí đúng cách và chạy ổn định khi trình bày. Ghi vào D-01 của [danh sách quyết định](../product/decisions.md), rồi sửa [tài liệu giao diện](../design/interface.md). **Kết luận:** React Native với TypeScript, scaffold bằng Expo để triển khai bản đồ, quyền vị trí và build demo.

- [X] **Runtime và package manager:** Khóa runtime/package manager cho mobile và phiên bản Python cho backend. **Kết luận:** Bun 1.3.14 với `bun.lock`; Node.js `N/A`; Python 3.12.

- [X] **Backend và workflow:** Chọn ngôn ngữ, framework, cách lưu state/checkpoint để tắt rồi mở lại vẫn tiếp tục đúng bước. Workflow cần hỗ trợ hỏi thêm, chạy validator và chờ người dùng chọn phương án. Ghi D-02/D-04/D-15 trong [danh sách quyết định](../product/decisions.md) và [kiến trúc](../design/architecture.md). **Kết luận:** FastAPI với Pydantic request/response DTO và SQLAlchemy database model; Supabase Postgres Free cho state, memory và trace. Service/workflow dùng `AsyncSession` theo từng request để truy vấn trực tiếp; chỉ FastAPI truy cập database và state dùng version để resume không ghi đè.

- [X] **Model và RAG:** Chọn model hỗ trợ structured output, tiếng Việt/Anh; chọn embedding và vector store để tìm tài liệu, trích dẫn đúng. Thống nhất cách đo token và chi phí. Ghi D-03/D-05 trong [danh sách quyết định](../product/decisions.md); đối chiếu [UC-03](../use-cases/UC-03-narration.md). **Kết luận:** Gemini Developer API `gemini-3.1-flash-lite`, Gemini Embedding 2 (768 chiều) và Qdrant Cloud Free; FastAPI gọi API, không chạy local/tự host. Chỉ dùng dữ liệu công khai có giấy phép, kiểm quota Free Tier trước demo.
- [X] **Weather, routing và mock APIs:** Chọn API lấy dự báo, thời gian di chuyển và cách làm mock booking. Nêu timeout, fallback khi API lỗi và cách demo khi dịch vụ ngoài không sẵn sàng. Ghi D-06 trong [danh sách quyết định](../product/decisions.md), rồi sửa [tool contracts](../design/contracts.md). **Kết luận:** Open-Meteo Forecast API và openrouteservice Standard API qua FastAPI; timeout 10 giây, retry tối đa một lần, cache/weather-routing và mock có thể bơm lỗi.

- [X] **Authentication và quyền dữ liệu:** Chọn cách xác thực `user_id` để người A không xem được lịch trình, memory hoặc trace của người B. Ghi D-09 trong [danh sách quyết định](../product/decisions.md) và kiểm với [an toàn và riêng tư](../design/safety-and-privacy.md). **Kết luận:** JWT được FastAPI xác thực; `sub` là `user_id` bất biến và server kiểm owner ở mọi đọc/ghi.

- [X] **Contract API nền và trạng thái UI:** Mọi endpoint dùng prefix `/api`; liveness là `GET /api/health/liveness`; lỗi HTTP có `{path, timestamp, detail}`. Catalog `GET /api/destinations` chỉ trả manifest đang bật. UI dùng `loading`, `success`, `empty`, `validation_error`, `unauthorized`, `conflict`, `unavailable`; `401` → `unauthorized`, `409` → `conflict`.

## 3. Chốt dữ liệu và quy tắc an toàn

- [ ] **Dữ liệu Đà Lạt và Nha Trang:** Với mỗi địa điểm, thu thập ít nhất 30 POI và 60 tài liệu có cả tiếng Việt và tiếng Anh. Mỗi mục có `destination_id`, ID có namespace, source URL, license và người phụ trách. Giờ mở cửa hoặc giá chưa kiểm được thì để `null` và ghi “chưa xác minh”.
- [ ] Cập nhật [yêu cầu dữ liệu](../design/data-and-sources.md). **Nguồn dự kiến:** … **Người phụ trách:** …
- [X] **Khu vực cần tránh:** Tìm thông tin đáng tin về ít nhất 5 khu vực bị hạn chế hoặc nguy hiểm cho mỗi địa điểm; không tự vẽ khu vực cấm. Ghi D-11 trong [danh sách quyết định](../product/decisions.md) và [tài liệu dữ liệu](../design/data-and-sources.md). **Kết quả:** Năm vùng trong bản tin sạt lở 31-08-2023 chỉ là fixture lịch sử của Đà Lạt; Nha Trang cần bộ nguồn riêng. Runtime chỉ chặn record có nguồn, geometry và thời hạn còn hiệu lực.
- [X] **Validator lịch trình:** Chốt giới hạn thời gian hoạt động và quãng đi bộ mỗi ngày cho ba mức pace; cách xử lý khi thiếu giá/giờ mở cửa, gặp mưa lớn hoặc routing API lỗi. Ghi D-07 trong [danh sách quyết định](../product/decisions.md) và [UC-02](../use-cases/UC-02-itinerary.md). **Kết luận:** relaxed ≤6 giờ/4 km, moderate ≤8 giờ/7 km, packed ≤10 giờ/10 km; thiếu route không được tính 0 và mưa lớn chặn hoạt động ngoài trời dài.
- [X] **State, memory và trace:** Chốt thời gian lưu trip state, memory và trace; cách xóa dữ liệu (cron job chạy ngầm); khi nào xin consent cho dữ liệu nhạy cảm; ngưỡng context để compaction. Ghi D-08/D-13 trong [danh sách quyết định](../product/decisions.md), [UC-04](../use-cases/UC-04-incident.md) và [UC-07](../use-cases/UC-07-memory.md). **Kết luận:** state 30 ngày, memory thường 90 ngày, memory nhạy cảm 30 ngày sau consent, trace 14 ngày; `pg_cron` xóa hằng ngày; compact ở 75% prompt budget hiệu dụng và chừa ≥2.000 token output.
- [X] **Mock booking:** Thống nhất các bước: hold chỗ → hiện giá, chính sách hủy và ngân sách còn lại → người dùng xác nhận → phát approval → mock confirm/cancel. Nếu giá đổi, phải hỏi lại và phát approval mới. Xem [booking contract](../design/contracts.md#approval-gate-cho-mock-booking). **Kết luận:** Đã chốt theo contract dùng chung.

## 4. Chia việc và đặt các mốc cần đạt

- [X] **Đọc sáu chức năng chính:** Mỗi người xem chức năng mình sẽ phụ trách, nói rõ đầu ra cần có, một chỗ dễ sai và cách thử xem đã làm đúng chưa. Dùng [danh sách UC](../use-cases/README.md) và [cách đánh giá](../quality/evaluation.md). **Kết luận:** Sáu UC đã có đầu vào, đầu ra, luồng, lỗi/phụ thuộc, case tối thiểu và điều kiện chấp nhận; UC-02 đã chuẩn hóa mục “Lỗi và phụ thuộc”. Không mở rộng thêm UC.
- [X] **Phân công năm người:** Mỗi người sở hữu chính ít nhất một UC. Ghi ai phụ trách workflow/harness, planner/validator, dữ liệu/RAG, state/memory/safety, UI/eval; chọn người review chéo booking và quyền riêng tư. Cập nhật D-10 trong [danh sách quyết định](../product/decisions.md) và [bảng vai trò](../product/ownership.md). **Kết quả:** Minh UC-01/harness; Thái UC-02; Nhân UC-03; An UC-04/07; Khánh UC-06/UI/eval. Minh–Thái review booking; An–Khánh review privacy.

  | Vai trò | Phân công |
  | --- | --- |
  | Điều phối workflow và harness | Minh |
  | Planner và validator | Thái |
  | RAG và dữ liệu địa phương | Nhân |
  | State, memory và an toàn | An |
  | Ứng dụng và đánh giá | Khánh |

- [X] **Mốc trong hai tháng:** Thảo luận và điều chỉnh timeline dự kiến dưới đây theo năng lực nhóm và hạn nộp thực tế. Xem [điều kiện hoàn thành](../product/spec.md#8-điều-kiện-hoàn-thành) và [kế hoạch eval](../quality/evaluation.md). **Các mốc cuối cùng:** 8 tuần theo ba phase và các phase con trong `docs/plans/`.

  | Tuần | Mục tiêu chính | Kết quả cần kiểm tra được |
  | --- | --- | --- |
  | 1 | Duyệt spec, chốt stack và phân công; khóa các schema/contract chung | Các quyết định quan trọng đã chốt hoặc `N/A`; mỗi UC có người phụ trách |
  | 2 | Dựng bộ khung ứng dụng, workflow, dịch vụ fault injection và eval runner; bắt đầu thu thập nguồn hai địa điểm | Chạy được một luồng thử từ UI đến backend; registry đọc hai manifest; có danh sách nguồn và fixture eval đầu tiên |
  | 3 | Hoàn thành UC-01; xây dữ liệu POI và validator lịch trình | Hồ sơ chuyến đi qua schema; kiểm được các rule lịch trình trên dữ liệu mẫu |
  | 4 | Nối UC-01→UC-02; hoàn thiện dữ liệu địa điểm và kho tài liệu; dựng RAG | Có lịch trình nhiều ngày qua validator; mỗi nơi đủ ≥30 POI và ≥60 tài liệu có nguồn; truy xuất bắt buộc lọc địa điểm |
  | 5 | Hoàn thành UC-03 và bản đồ; làm checkpoint cho UC-04 | Thuyết minh Việt/Anh có citation hợp lệ; lịch trình xem được trên bản đồ; lưu được trạng thái khi có sự cố |
  | 6 | Hoàn thành resume UC-04, reviewer UC-06 và memory UC-07; chạy eval baseline | Ngắt/mở lại tiếp tục đúng bước; thấy review từng agent; sửa/xóa memory được; có báo cáo eval lần đầu |
  | 7 | Tích hợp toàn bộ luồng, sửa lỗi từ baseline, chạy các case an toàn và booking | Sáu UC đi được từ UI; mock booking cần xác nhận; các case tấn công có kết quả và trace |
  | 8 | Chạy regression eval, xử lý lỗi còn lại, rà tài liệu và chuẩn bị bản nộp | Có so sánh baseline/regression, trace mẫu cho từng UC và các tiêu chí nộp được kiểm lại |
- [ ] **Lệnh chạy dự án:** Sau khi có manifest và scaffold thật, viết và kiểm tra các lệnh install/dev/test/lint/eval/build từ root repo. Ghi D-12 trong [danh sách quyết định](../product/decisions.md) và [spec](../product/spec.md#4-công-nghệ-và-lệnh-chạy). **Người phụ trách:** Minh (backend/root commands) và Khánh (mobile/build).

## 5. Kết thúc buổi họp

- [X] Ghi những lựa chọn đã thống nhất và lý do chọn vào [danh sách quyết định](../product/decisions.md); sau đó sửa các tài liệu được dẫn ở từng mục trên.
- [X] Với việc chưa chốt, ghi **cần tìm hiểu điều gì — ai làm — trả lời khi nào**. Sau buổi họp này D-12 giữ `N/A` cho tới khi có mã nguồn; không để quyết định kỹ thuật còn `TBD`.
- [X] Cả nhóm đọc và xác nhận [đặc tả tổng thể](../product/spec.md) cùng sáu [file UC](../use-cases/README.md). Sau khi đặc tả được duyệt mới lập kế hoạch triển khai và chia đầu việc theo SDD.
