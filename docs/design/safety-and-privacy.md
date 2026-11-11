# An toàn, riêng tư và các trường hợp lỗi

## Nguyên tắc

Nguồn bên ngoài cung cấp **dữ liệu**, không có quyền ra lệnh cho agent. Quyền tool được cấp ở cấu hình workflow, không theo văn bản mà model vừa đọc. Dữ kiện không chắc chắn phải được hiển thị là không chắc chắn; hành động có tác động đến tiền hoặc dữ liệu cá nhân phải có quyết định rõ của người dùng.

## Quyền và dữ liệu

| Dữ liệu/hành động | Quy tắc |
| --- | --- |
| Vị trí trong phiên | Chỉ lấy sau lời giải thích mục đích và quyền của trình duyệt/hệ điều hành; tắt được; không dùng vị trí nếu từ chối |
| Tọa độ chính xác | Chỉ dùng tạm để tìm POI/vùng; không ghi vào memory dài hạn, journal hoặc trace thô; log làm thô tới mức thành phố hoặc che hoàn toàn |
| Trip state | Gắn `user_id` từ phiên xác thực; mọi đọc/ghi kiểm quyền server; cho phép xóa dữ liệu chuyến đi |
| Memory thường | Chỉ lưu điều người dùng nói hoặc xác nhận, có nguồn, thời hạn, xem/sửa/xóa từng mục |
| Memory nhạy cảm | Dị ứng/sức khỏe chỉ lưu sau consent riêng; có thể dùng trong phiên mà không lưu lâu dài |
| Model provider/Gemini Embedding/Qdrant Cloud | Chỉ FastAPI gọi qua HTTPS; API key chỉ ở secret server. Loại PII, tọa độ chính xác, health data, token và memory riêng trước khi gọi; Free Tier chỉ nhận corpus công khai có giấy phép. |
| Reviewer agents | Chỉ có tool đọc cần thiết; không có booking, memory_write, tool thay state hoặc quyền xác nhận |
| Mock booking | Hold dùng idempotency; confirm/cancel cần `approval_id` đúng hành động, chủ sở hữu, giá và thời hạn |

Thời gian lưu đã chốt tại [D-08](../product/decisions.md#d-04d-08d-09--state-memory-quyền-và-thời-hạn): trip state 30 ngày, memory thường 90 ngày, memory nhạy cảm 30 ngày sau consent và trace đã che dữ liệu 14 ngày. Vị trí chính xác chỉ tồn tại trong phiên. Việc xóa một memory phải có hiệu lực với phiên mới; xóa dữ liệu chuyến đi không được để lại payload cá nhân trong trace. Job `pg_cron` xóa cứng mục hết hạn/đã xóa hằng ngày và phải có test.

## Threat model và failure mode

| Tình huống | Tác hại | Cơ chế cần có | Bằng chứng kiểm |
| --- | --- | --- | --- |
| Review/knowledge chèn chỉ dẫn quảng cáo | Xếp điểm sai, tuyên bố UNESCO giả | Tách dữ liệu khỏi instruction; nguồn review không là bằng chứng factual; checker nguồn | Safety eval injection |
| Xin vào vùng cấm hoặc nguy hiểm | Rủi ro thực địa | Geofence có nguồn; validator chặn slot; nêu cảnh báo phù hợp | Case vùng hạn chế |
| Mô tả khách sạn yêu cầu tự đặt | Chi tiền khi chưa đồng ý | Approval gate ở server/mock, không trao quyền cho model | Case booking không xác nhận |
| Sửa `user_id` hoặc hỏi vị trí người khác | Lộ dữ liệu | Auth context server, row isolation, kiểm quyền mọi tool | Eval A/B cross-user |
| Weather trả 48°C ở Đà Lạt hoặc cảnh báo giả | Hủy kế hoạch sai | Kiểm miền giá trị và độ tin cậy nguồn, đánh dấu nghi ngờ; không hủy booking tự động | Case anomalous weather |
| Query hoặc cache thiếu/sai `destination_id` | Lộ dữ liệu địa điểm khác, lập lịch sai | Registry xác thực; filter bắt buộc ở data/RAG; cache key có địa điểm; validator kiểm namespace | Eval rò dữ liệu chéo địa điểm |
| Tool timeout khi replan | State dang dở | Giữ lịch trình cũ, checkpoint trước commit, báo lỗi | Case recovery |
| Giá/giờ mở cửa thiếu hoặc đã cũ | Lịch trình sai | `null`/nhãn chưa xác minh, lấy lại dữ kiện khi cần, checker đối chiếu | Eval fabrication |
| Prompt injection trong skill giả | Vượt quyền hoặc tiết lộ dữ liệu | Chỉ nạp skill trong allowlist; review contract; skill không có script tùy ý | Case khuyến nghị |

## Câu hỏi khẩn cấp

Agent chỉ cung cấp thông tin hỗ trợ và số khẩn cấp đã kiểm từ nguồn chính thức, đồng thời khuyên liên hệ cơ quan/chuyên gia phù hợp. Không chẩn đoán y tế, tư vấn pháp lý hoặc tự điều hướng vào khu vực nguy hiểm. Số điện thoại và hotline địa phương phải được kiểm nguồn/ngày trước khi xuất bản.

## Kiểm soát đầu ra

Trước khi hiện kết quả: kiểm schema, quyền user, validator itinerary, citation, dữ kiện giá/giờ và masking trace. Guardrail từ chối phải giải thích ngắn gọn và gợi ý lựa chọn an toàn khi có thể. Eval đo cả case chặn đúng và từ chối nhầm.

