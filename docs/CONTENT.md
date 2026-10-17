# Mục lục và quy tắc đọc tài liệu

> Trạng thái: **bản đặc tả để nhóm rà soát**. Ngày cập nhật: 15/10/2026. Nguồn yêu cầu gốc là [requirement.md](requirement.md); tài liệu này không thay thế yêu cầu gốc.

## Đọc từ đâu?

| Bạn cần làm gì? | Đọc theo thứ tự |
| --- | --- |
| Hiểu mục tiêu và phạm vi | [Ý tưởng đã chốt](product/concept.md) → [Đặc tả sản phẩm](product/spec.md) |
| Xem quyết định triển khai | [Danh sách quyết định](product/decisions.md) → [Kiến trúc](design/architecture.md) |
| Thiết kế dữ liệu và nguồn | [Dữ liệu](design/data-and-sources.md) → [RAG](design/rag.md) |
| Thiết kế công cụ và booking | [Contract](design/contracts.md) → [An toàn và riêng tư](design/safety-and-privacy.md) |
| Làm giao diện | [Trải nghiệm và màn hình](design/interface.md) → UC liên quan |
| Làm một use case | [Bảng UC](use-cases/README.md) → đúng file UC → [Đánh giá](quality/evaluation.md) |
| Thiết kế trace và giám sát | [Quan sát](quality/observability.md) → [Đánh giá](quality/evaluation.md) |
| Phân công năm người | [Vai trò và phụ thuộc](product/ownership.md) |
| Đối chiếu biên bản chốt hướng triển khai | [Biên bản buổi họp 1](meetings/meeting-buoi-1.md) → [Danh sách quyết định](product/decisions.md) |

## Cấu trúc

- `requirement.md`: đề bài gốc, giữ nguyên để đối chiếu.
- `product/`: ý định, phạm vi, tiêu chí thành công, quyết định triển khai và vai trò.
- `design/`: kiến trúc, dữ liệu, contract, RAG, an toàn, giao diện.
- `use-cases/`: đặc tả sáu UC đã chọn.
- `quality/`: phương pháp eval và trace.
- `meetings/`: checklist họp, quyết định cần chốt và tài liệu phải cập nhật.

## Quy tắc cho người và AI Agent

1. Đọc `product/spec.md` trước khi sửa hành vi. Sau đó đọc đúng UC, contract và tài liệu chất lượng liên quan; không cần nạp toàn bộ thư mục vào ngữ cảnh.
2. `requirement.md` là nguồn yêu cầu; các file còn lại diễn giải thành điều kiện có thể xây và kiểm. Nếu phát hiện mâu thuẫn, ghi vào `product/decisions.md`, không tự âm thầm sửa yêu cầu gốc.
3. `TBD` chỉ dùng cho quyết định chưa được nhóm thông qua; `N/A` như D-12 không được suy diễn thành cấu hình/lệnh chạy. Không biến các nhãn này thành sự thật trong mã, giao diện, báo cáo hoặc eval.
4. Khi đổi một contract hoặc ngưỡng, sửa cả UC liên quan và `quality/evaluation.md`; cập nhật liên kết nếu đổi tên file.
5. Không ghi dữ liệu thật của du khách, khóa API, tọa độ phiên, token hay nội dung nhạy cảm vào tài liệu và fixture công khai.
6. Tài liệu hiện ở pha **SPECIFY**. Chưa có `tasks/`, `plans/` hoặc mã nguồn. Sau khi nhóm duyệt đặc tả và chốt các quyết định chặn triển khai, mới lập kế hoạch và danh sách việc.

## Ma trận nguồn sự thật

| Chủ đề | File có thẩm quyền để sửa đầu tiên |
| --- | --- |
| Phạm vi, giới hạn, tiêu chí toàn dự án | `product/spec.md` |
| Quyết định công nghệ và giả định | `product/decisions.md` |
| Luồng, schema và tiêu chí của từng UC | `use-cases/UC-*.md` |
| Định dạng dữ liệu, nguồn, giấy phép | `design/data-and-sources.md` |
| Quyền tool, API, lỗi và booking gate | `design/contracts.md` |
| Số liệu chấm và cách đo | `quality/evaluation.md` |
| Trace, che dữ liệu và tra cứu | `quality/observability.md` |

