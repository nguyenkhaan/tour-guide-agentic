# Ý tưởng sản phẩm đã chốt

## Bài toán

Làm thế nào giúp một nhóm 1–6 du khách lên kế hoạch và ứng phó khi đi du lịch, đồng thời chứng minh được rằng thông tin, lịch trình và quyết định của AI có nguồn, có kiểm tra và có giới hạn an toàn?

## Hướng được chọn

Xây một ứng dụng dùng tốt trên điện thoại, có thể bổ sung địa điểm bằng dữ liệu và cấu hình thay vì sửa luồng nghiệp vụ. Lần triển khai đầu hỗ trợ Đà Lạt và Nha Trang. Hành trình chính đi từ chọn địa điểm → thu thập nhu cầu → lịch trình có validator → review của các agent → thuyết minh có nguồn → điều chỉnh khi có sự cố → ghi nhớ sở thích có kiểm soát. Mock booking là năng lực chung; mọi bước xác nhận cuối cùng cần `approval_id` hợp lệ.

Đây là dự án học phần của nhóm năm người trong hai tháng. Kết quả phải thuyết phục với du khách, nhưng ưu tiên kỹ thuật, trace và eval có thể chạy lại. Kiến trúc dùng một registry địa điểm và manifest dữ liệu chung; mỗi địa điểm vẫn phải qua cùng cổng chất lượng trước khi được công bố là hỗ trợ.

## Giả định cần kiểm chứng

| Giả định | Cách kiểm |
| --- | --- |
| Có thể thu thập cho mỗi địa điểm ≥30 POI và ≥60 tài liệu có nguồn, giấy phép rõ, gồm tiếng Việt và Anh | Lập inventory nguồn theo `destination_id` trước khi phát triển RAG; kiểm đếm và rà soát thủ công mẫu |
| Có thể xác minh cho mỗi địa điểm ≥5 vùng hạn chế/nguy hiểm bằng nguồn đáng tin | Rà nguồn địa phương; nếu không đủ, báo thiếu dữ liệu, không bịa vùng thật |
| Sáu UC và bộ eval đạt mức nộp trong hai tháng với năm người | Đo tiến độ bằng luồng dọc chạy được sau từng mốc; cắt các phần tùy chọn trước |
| Nguồn ngoài cho thời tiết hoặc routing hoạt động đủ ổn định | Kiểm thử timeout; dùng cache và mock weather bắt buộc khi demo lỗi |

## Phạm vi đầu tiên

- Sáu UC: 01, 02, 03, 04, 06, 07.
- Hai địa điểm ban đầu là Đà Lạt và Nha Trang; lịch trình 1–5 ngày, nhóm 1–6 người, tiếng Việt và tiếng Anh.
- Bản đồ trên ứng dụng điện thoại; nền tảng cụ thể chờ chốt.
- Dữ liệu có nguồn, mock weather/booking, một công cụ ngoài qua HTTP, eval và trace.

## Chưa làm

- Địa điểm ngoài registry đã công bố hoặc chưa đạt cổng dữ liệu và eval.
- UC-05 như một UC nộp riêng: booking vẫn có approval gate như năng lực chung.
- UC-09 và các UC mở rộng khác: chỉ xem xét sau khi sáu UC đạt điều kiện chấp nhận.
- Thanh toán và OTA thật: nằm ngoài đề bài.
- Video và kịch bản quay: không thuộc bộ tài liệu SDD kỹ thuật này.

## Các quyết định triển khai

React Native, FastAPI, Pydantic DTO, SQLAlchemy async, lớp model LangChain multi-provider, Gemini Embedding 2, Qdrant Cloud, Supabase Postgres, Open-Meteo, openrouteservice, retention, pace và phân công đã được chốt trong [danh sách quyết định](decisions.md). Lệnh install/dev/test/lint/eval/build vẫn là `N/A` đến khi có mã nguồn và manifest; không điền trước bằng phỏng đoán.

