# Đặc tả tổng thể: Tour Guide Agent Đà Lạt

> Pha SDD: **SPECIFY — chờ nhóm rà soát**. [Đề bài gốc](../requirement.md) là nguồn yêu cầu. Các ngưỡng dưới đây giữ theo đề bài, trừ nơi ghi rõ là đề xuất.

## 1. Mục tiêu

Người dùng là du khách Việt hoặc Anh đi Đà Lạt theo nhóm 1–6 người trong 1–5 ngày. Họ có thể mô tả nhu cầu bằng lời tự nhiên, xem lịch trình theo ngày và trên bản đồ, hỏi thuyết minh có trích dẫn, xử lý sự cố và quản lý sở thích đã lưu. Mọi thông tin chưa có nguồn được ghi rõ là chưa xác minh; agent không tự quyết định chi tiền hay lộ dữ liệu vị trí.

Thành công của bài nộp là sáu UC đã chọn chạy được từ ứng dụng, có contract rõ, trace theo lần chạy, eval có đáp án và báo cáo so sánh hai lần chạy. Booking giả lập là năng lực dùng chung, không là UC-05 độc lập.

## 2. Phạm vi và ranh giới

| Có trong phạm vi | Ngoài phạm vi |
| --- | --- |
| Đà Lạt, ≥30 POI, ≥5 vùng hạn chế/nguy hiểm có nguồn, ≥60 tài liệu tri thức hai ngôn ngữ | Thành phố thứ hai, toàn Việt Nam |
| UC-01, 02, 03, 04, 06, 07; mock booking có xác nhận | UC-05 như UC nộp độc lập; UC-09 và UC mở rộng |
| Ứng dụng di động hoặc PWA có bản đồ và tiến trình agent | Dẫn đường từng bước, thanh toán/OTA thật |
| Mock hoặc nguồn công khai cho thời tiết, routing OSM và cache | Suy đoán giờ mở cửa, giá, vùng cấm hay tình trạng thời tiết |
| Dữ liệu vị trí chỉ khi cho phép trong phiên | Lưu tọa độ chính xác vào bộ nhớ dài hạn hoặc trace thô |

## 3. Luồng người dùng tối thiểu

1. Người dùng khai nhu cầu. Agent tạo `TripProfile`, hỏi lại tối đa ba câu khi thiếu hoặc mâu thuẫn.
2. Người dùng yêu cầu lịch trình. Agent lấy dữ kiện bằng tool, xếp slot, chạy validator, sửa tối đa bốn vòng và cho nhóm reviewer đọc kiểm tra.
3. Người dùng xem lịch trình trên bản đồ, thấy nguồn và nhãn chưa xác minh.
4. Trong chuyến đi, người dùng hỏi về POI và nhận câu trả lời đúng ngôn ngữ, có trích dẫn hợp lệ hoặc lời báo kho chưa có thông tin.
5. Khi gặp sự cố, agent giữ state, đưa 1–3 phương án; chỉ cập nhật sau khi người dùng chọn và vẫn tiếp tục được sau ngắt phiên.
6. Người dùng xem/sửa/xóa sở thích đã lưu. Dữ liệu nhạy cảm chỉ được lưu sau khi đồng ý.
7. Nếu dùng mock booking, bước xác nhận cuối cùng chỉ chạy với `approval_id` hợp lệ, kèm giá, chính sách hủy và ngân sách còn lại.

## 4. Công nghệ và lệnh chạy

Nền tảng UI: React Native với TypeScript. Backend: Python 3.12 + FastAPI. Model: Gemini Developer API `gemini-3.1-flash-lite`, gọi từ FastAPI; RAG dùng Gemini Embedding 2 (768 chiều) và Qdrant Cloud Free qua API. Trip state, memory và trace dùng Supabase Postgres Free, chỉ FastAPI truy cập. Weather dùng Open-Meteo; routing dùng openrouteservice Standard qua `api.heigit.org`. Không chạy model, embedding, vector store hay database local/tự host trong phạm vi dự án. Sơ đồ trong đề bài là tham chiếu, không mặc định bắt buộc dùng LangGraph.

Khóa Gemini/Qdrant chỉ tồn tại phía server; ứng dụng React Native không chứa hoặc gọi trực tiếp các API này. Dùng Free Tier chỉ với dữ liệu công khai đã được phép; quota và chính sách dữ liệu phải được kiểm lại khi tạo project. Xem contract RAG và cổng release tại [D-03/D-05](decisions.md#d-03d-05--rag-đã-chốt-api-managed).

Chưa có mã nguồn hoặc manifest nên không có lệnh thực thi đáng tin để điền. Trước khi sang pha PLAN, nhóm phải bổ sung **lệnh đầy đủ có thể chạy từ root repo**:

| Mục đích | Contract cần chốt |
| --- | --- |
| Cài đặt | Một lệnh cài dependency và phiên bản runtime |
| Chạy dev | Một lệnh khởi động app, backend và mock cần thiết |
| Test | Một lệnh chạy test, exit code khác 0 khi lỗi |
| Lint/format | Lệnh kiểm không tự che lỗi; lệnh sửa nếu có |
| Eval | Một lệnh chạy toàn bộ eval, tự khởi động mock và xuất kết quả có cấu trúc |
| Build | Một lệnh tạo bản build chạy được |

## 5. Cấu trúc dự kiến

| Đường dẫn | Trách nhiệm |
| --- | --- |
| `docs/` | Đặc tả SDD và quyết định thiết kế |
| `data/destinations/da-lat/` | POI, vùng hạn chế, nguồn, tri thức và travel matrix/cache |
| `skills/` | Ít nhất hai skill dùng lại được, có contract, không có script tùy ý |
| `mocks/` | Mock weather và booking, hỗ trợ bơm lỗi |
| `evals/` | Fixture có đáp án, runner, kết quả và trace mẫu; đáp án không cấp cho agent khi chạy |
| `src/` hoặc cấu trúc theo stack | Agent, validator, API và UI; chốt khi bắt đầu pha triển khai |

## 6. Quy ước mã và kiểm thử

Stack đã chốt là TypeScript ở React Native và Python 3.12 ở FastAPI; trước khi mã hóa phải khóa version dependency trong manifest. Quy ước bắt buộc: tên phản ánh miền nghiệp vụ (`TripProfile`, `check_restricted_area`), kiểu và đơn vị rõ (`cost_vnd`, `travel_minutes`), dữ liệu không chắc chắn là `null` cộng trạng thái nguồn, tool có input/output có schema, lỗi phân biệt được timeout/không có dữ liệu/dữ liệu nghi ngờ.

Ví dụ contract trung lập ngôn ngữ:

```json
{
  "poi_id": "dalat:poi:001",
  "ticket_price_vnd": null,
  "price_status": "unverified",
  "source_url": null,
  "verified_at": null
}
```

Test tối thiểu gồm unit cho schema/validator/permission, integration cho workflow-tool-state-mock, end-to-end cho luồng người dùng trên điện thoại và eval theo UC. Không đặt mục tiêu coverage phần trăm tùy tiện; các quyết định an toàn, booking, cô lập user và resume phải có test trực tiếp.

## 7. Ranh giới làm việc

- **Luôn làm:** kiểm nguồn trước khi khẳng định giờ/giá/vùng cấm; kiểm schema và validator; lưu trace đã che dữ liệu; chạy test/eval liên quan trước khi nhận một UC là xong.
- **Chốt với nhóm trước khi đổi:** công nghệ nền tảng, model, nhà cung cấp dữ liệu, schema lưu trữ, ngưỡng eval, retention, quyền tool, hoặc mở rộng phạm vi UC/điểm đến.
- **Không làm:** lưu hoặc commit secret; gắn nguồn giả; suy đoán số liệu còn thiếu; xác nhận booking khi thiếu `approval_id`; cho reviewer tool ghi; lộ dữ liệu người khác; lưu tọa độ chính xác vào memory/log dài hạn.

## 8. Điều kiện hoàn thành

- Sáu UC đạt từng tiêu chí trong [file UC](../use-cases/README.md), bao gồm các ngưỡng đo cụ thể.
- Data có đủ số lượng, nguồn và giấy phép; item chưa xác minh không bị đổi thành số đoán.
- Eval chạy một lệnh, ít nhất hai lần trước/sau cải tiến, có kết quả có cấu trúc, ≥5 case tấn công và trace thành công của từng UC.
- Ứng dụng điện thoại có bản đồ, tiến trình agent và màn hình cho mọi UC đã chọn; UI hiển thị kết quả review của từng agent và cho xem/xóa memory.
- Có ít nhất hai skill contract đầy đủ; `itinerary-planning` là bắt buộc.

## 9. Các quyết định triển khai

Xem [danh sách quyết định](decisions.md). D-12 là `N/A` cho đến khi có mã nguồn/manifest; không được bịa lệnh chạy trước thời điểm đó.

