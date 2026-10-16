# Vai trò cho nhóm năm người

Bảng này mô tả trách nhiệm chính, không ngăn mọi người cùng review hoặc cùng sửa tài liệu.

| Người | Vai trò | UC sở hữu chính | Phần dùng chung | Kết quả cần bàn giao |
| --- | --- | --- | --- | --- |
| Minh | Điều phối workflow và harness | UC-01 | routing, tool registry, schema chung, approval gate, trace | Intake chạy được và contract nối các UC |
| Thái | Planner và validator | UC-02 | nguồn weather/routing, `itinerary-planning`, validator | Lịch trình nhiều ngày qua bộ kiểm |
| Nhân | RAG và dữ liệu địa phương | UC-03 | POI, kho tri thức song ngữ, nguồn/giấy phép | Truy xuất và trích dẫn kiểm được |
| An | State, memory và an toàn | UC-04, UC-07 | checkpoint, isolation, retention, vị trí, safety eval | Resume và memory đúng quyền |
| Khánh | Ứng dụng và đánh giá | UC-06 | giao diện bản đồ/trace, reviewer coordination, eval runner | Review hiển thị rõ và báo cáo đo lường |

Mọi người cùng chịu trách nhiệm cho dữ liệu, eval, test và tài liệu của UC mình. Minh và Thái review chéo booking approval; An và Khánh review chéo privacy/isolation; Nhân và Khánh review citation/eval narration. Minh giữ danh sách contract giao nhau; Khánh kiểm việc eval chạy một lệnh và không lộ đáp án cho agent.

## Phụ thuộc cần khóa trước khi chia việc độc lập

`TripProfile`, `Itinerary`, `ReviewReport`, `TripState`, `MemoryItem` và định dạng lỗi tool phải thống nhất trong [contracts](../design/contracts.md). Sau đó có thể làm dữ liệu/RAG, planner/validator và UI với mock song song. Booking confirmation và memory isolation phải được review chéo vì có tác động an toàn.

