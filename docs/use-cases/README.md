# Sáu use case được chọn

| UC | K chính | Tài liệu | Đầu ra quyết định |
| --- | --- | --- | --- |
| 01 — Thu thập nhu cầu | K1, K5 | [UC-01](UC-01-trip-profile.md) | `TripProfile` và nhánh tiếp theo |
| 02 — Lập lịch có kiểm tra | K1, K2, K7 | [UC-02](UC-02-itinerary.md) | `Itinerary` + kết quả validator |
| 03 — Thuyết minh có nguồn | K3 | [UC-03](UC-03-narration.md) | Câu trả lời có citation hoặc báo thiếu |
| 04 — Điều chỉnh và resume | K4, K5 | [UC-04](UC-04-incident.md) | Phương án người dùng chọn + checkpoint |
| 06 — Nhiều agent review | K6, K7 | [UC-06](UC-06-review.md) | `ReviewReport` từng reviewer |
| 07 — Sở thích qua chuyến đi | K4, K8 | [UC-07](UC-07-memory.md) | Memory đúng quyền và còn hạn |

K1–K8 được phủ bởi tập sáu UC theo bảng của đề bài. Booking vẫn là năng lực chung theo [contract](../design/contracts.md); các case an toàn booking nằm trong [eval](../quality/evaluation.md). Mỗi UC phải có ít nhất số case riêng như đề bài và một trace thành công trong thư mục trace mẫu sau triển khai.

