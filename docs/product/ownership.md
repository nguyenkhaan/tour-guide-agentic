# Vai trò cho nhóm năm người

Bảng này mô tả trách nhiệm chính, không ngăn mọi người cùng review hoặc cùng sửa tài liệu.

| Người | Vai trò                           | UC sở hữu chính | Phần dùng chung                                                                                  | Kết quả cần bàn giao                                              |
| ------- | ---------------------------------- | ------------------ | -------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| Minh    | Điều phối workflow và harness  | UC-01              | destination registry, routing, tool registry, DTO/database model dùng chung, approval gate, trace | Intake chạy được và contract nối các UC                        |
| Thái   | Planner và validator              | UC-02              | nguồn weather/routing, `itinerary-planning`, validator                                          | Lịch trình nhiều ngày qua bộ kiểm                               |
| Nhân   | RAG và dữ liệu địa phương   | UC-03              | manifest, POI và kho tri thức song ngữ theo địa điểm, nguồn/giấy phép                    | Truy xuất và trích dẫn kiểm được                              |
| An      | State và an toàn                 | UC-04              | checkpoint, isolation, retention, vị trí, safety eval                                            | Resume đúng quyền và dữ liệu được cô lập                   |
| Khánh  | Ứng dụng, memory và đánh giá | UC-06, UC-07       | giao diện bản đồ/trace, reviewer coordination, memory/consent/expiry, eval runner              | Review hiển thị rõ, memory đúng quyền và báo cáo đo lường |

Mọi người cùng chịu trách nhiệm cho dữ liệu, eval, test và tài liệu của UC mình. Nhân điều phối inventory của cả hai địa điểm nhưng nguồn của từng địa điểm phải có người rà soát. Minh và Thái review chéo booking approval; An review privacy/memory isolation của UC-07 do Khánh sở hữu, Khánh review checkpoint/resume của UC-04 do An sở hữu; Nhân và Khánh review citation/eval narration. Minh giữ danh sách contract giao nhau; Khánh kiểm việc eval chạy một lệnh và không lộ đáp án cho agent.

## Phụ thuộc cần khóa trước khi chia việc độc lập

Request/response DTO, database model cần lưu và định dạng lỗi tool phải thống nhất trong [contracts](../design/contracts.md). Backend phải hoàn thành endpoint và OpenAPI tương ứng trước khi frontend tích hợp bằng generated HTTP client. Booking confirmation và memory isolation phải được review chéo vì có tác động an toàn.
