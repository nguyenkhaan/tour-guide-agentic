# Thiết kế bổ sung corpus tiếng Việt cho toàn bộ POI hiện có

**Ngày:** 2026-11-14  
**Phạm vi:** Giai đoạn 1 — hoàn thiện nội dung tiếng Việt cho 30 POI Đà Lạt và 30 POI Nha Trang.

## 1. Mục đích

Loại bỏ tình trạng POI có trong danh mục nhưng không có tài liệu để chức năng thuyết minh và hỏi đáp truy xuất. Sau giai đoạn này, mỗi POI hiện có phải liên kết được với ít nhất một tài liệu corpus tiếng Việt đủ điều kiện ingest.

## 2. Hiện trạng

- Đà Lạt có 34 file corpus nhưng chỉ 23 tài liệu dùng được; 19/30 POI có nội dung.
- Nha Trang có 34 file corpus nhưng chỉ 16 tài liệu dùng được; 12/30 POI có nội dung.
- Tổng cộng 29 file chỉ có front matter và không có nội dung nên bị loader bỏ qua với lỗi `Empty document`.
- 27 file rỗng dùng `source_id` không tồn tại trong `data/sources/inventory.yaml`.
- Loader hiện tại đã hỗ trợ `lang: vi | en`, kiểm tra POI, namespace, URL, nguồn, trạng thái duyệt, giấy phép và chia chunk; không cần thay đổi luồng này cho giai đoạn 1.

## 3. Mục tiêu

1. Cả Đà Lạt và Nha Trang đạt độ phủ 30/30 POI bằng tài liệu tiếng Việt hợp lệ.
2. Không còn file corpus bị bỏ qua do rỗng, thiếu nguồn, sai URL/giấy phép hoặc sai namespace.
3. Chỉ dùng nội dung từ nguồn mở đã duyệt; ưu tiên Wikipedia và Wikivoyage.
4. Mọi nội dung phái sinh hoặc dịch từ Wikivoyage phải ghi công nguồn và giữ giấy phép CC BY-SA 4.0.
5. Không đưa giá, giờ mở cửa hoặc thông tin dịch vụ dễ thay đổi vào bài nếu chưa có bằng chứng phù hợp và ngày kiểm tra rõ ràng.

## 4. Không nằm trong giai đoạn này

- Chưa đạt cổng 60 tài liệu cho mỗi điểm đến.
- Chưa bổ sung toàn bộ corpus tiếng Anh.
- Chưa xác minh thực địa hoặc xác nhận độ chính xác hiện thời của giá, giờ mở cửa và dịch vụ.
- Chưa thay đổi API, giao diện, workflow narration hoặc schema corpus.
- Chưa triển khai task tạo collection và upsert vector lên Qdrant; đây vẫn là phần việc riêng của PS2.2.2.

## 5. Các phương án đã xem xét

### Phương án A — Chỉ sửa metadata

Sửa các `source_id` và URL bị lệch nhưng giữ file không có nội dung. Thay đổi nhỏ nhưng không cải thiện khả năng thuyết minh, nên không đáp ứng mục tiêu.

### Phương án B — Hoàn thiện 60 tài liệu/điểm đến và song ngữ ngay

Đạt cổng release trong một lần nhưng khối lượng nghiên cứu, biên soạn và review lớn; khó kiểm soát nguồn và chất lượng trong một lượt.

### Phương án C — Phủ tiếng Việt cho toàn bộ POI trước, sau đó mở rộng

Hoàn thiện 29 file rỗng, sửa nguồn và đạt 30/30 POI cho mỗi điểm đến. Đây là phương án được chọn vì tạo cải thiện trực tiếp cho ứng dụng mà không cần đổi code, đồng thời chia nhỏ rủi ro nguồn và giấy phép.

## 6. Cách triển khai

### 6.1. Lập bản đồ nguồn

- Dùng trang `Da Lat` và `Nha Trang` trên Wikivoyage cho các nhà hàng, khách sạn và địa điểm đã được liệt kê tại đó.
- Dùng bài Wikipedia tương ứng khi inventory đã có nguồn riêng được duyệt.
- Trang chính thức hoặc trang thương mại chỉ dùng để đối chiếu. Không sao chép hoặc tạo embedding từ nội dung không có giấy phép mở.
- Nếu một POI không có nguồn mở đủ nội dung, giữ tài liệu ngoài ingest và ghi rõ cần review; không tự suy diễn nội dung.

### 6.2. Chuẩn hóa front matter

Mỗi tài liệu phải có:

- `doc_id` và `poi_id` đúng namespace của điểm đến;
- `lang: vi` và tên file kết thúc bằng `.vi.md`;
- `source_id`, `source_url`, `license` khớp tuyệt đối với inventory;
- `status: approved` chỉ khi nguồn đã approved và có reviewer;
- `content_origin` và `document_license` phù hợp nếu nhóm tự biên soạn thay vì dịch/phái sinh trực tiếp từ nguồn mở.

### 6.3. Quy tắc nội dung

- Viết ngắn, tập trung vào loại địa điểm, vị trí tương đối, đặc điểm chính và lý do phù hợp với chuyến đi.
- Tách các phần bằng heading để bộ chia chunk giữ ngữ cảnh tốt.
- Không đưa lời quảng cáo, số điện thoại cá nhân, nội dung review du khách hoặc chỉ dẫn nằm trong nội dung nguồn vào như mệnh lệnh cho agent.
- Không chép nguyên văn dài; nội dung phái sinh phải được biên tập thành bản thuyết minh phù hợp ứng dụng và giữ nghĩa của nguồn.
- Không dùng thông tin giá/giờ cũ từ listing như dữ kiện hiện tại.

### 6.4. Kiểm tra

1. Chạy `scripts/validate_sources.py`.
2. Chạy preview corpus bằng `scripts.prepare_corpus`.
3. Xác nhận không còn `Empty document`, `Source is missing`, `URL or license differs` hoặc `Document namespace`.
4. Thống kê mỗi điểm đến có 30/30 `poi_id` được ít nhất một tài liệu hợp lệ bao phủ.
5. Chạy `tests.test_rag_preparation` và các test retrieval/cross-destination liên quan.

## 7. Tiêu chí hoàn thành

- 29 file corpus đang rỗng có nội dung hợp lệ hoặc được thay bằng tài liệu hợp lệ cho cùng POI.
- 60/60 POI có ít nhất một tài liệu tiếng Việt được loader chấp nhận.
- Mọi `source_id` trong tài liệu hợp lệ tồn tại trong inventory và khớp URL/giấy phép.
- Preview corpus kết thúc thành công và không bỏ qua tài liệu thuộc phạm vi giai đoạn 1.
- Không có thay đổi hành vi ứng dụng hoặc API.

## 8. Giai đoạn tiếp theo

Sau khi đạt 30/30 POI, mở giai đoạn 2 để bổ sung tài liệu chủ đề và tiếng Anh đến tối thiểu 60 tài liệu hợp lệ cho mỗi điểm đến, sau đó hoàn thiện collection version, embedding và upsert Qdrant theo PS2.2.2.
