# Dữ liệu theo địa điểm và nguồn

## Quy tắc cốt lõi

Chỉ đưa dữ kiện có nguồn và giấy phép rõ vào kho. Trường chưa xác minh giữ `null`, kèm trạng thái; không điền ước đoán. `verified_at` là lúc nhóm kiểm nguồn, không tự đồng nghĩa với dữ liệu vẫn còn đúng tại ngày đi. Dữ liệu thời gian thực cần gọi tool hoặc thể hiện rõ độ cũ.

## Bộ dữ liệu điểm đến

Mỗi địa điểm nằm ở `data/destinations/<destination_id>/`; lần đầu có `da-lat/` và `nha-trang/`. Mỗi thư mục có `manifest.yaml` theo cùng schema, trỏ tới POI, restrictions, sources, corpus và travel matrix. Manifest ghi tên hiển thị, múi giờ, vùng tọa độ, phiên bản dữ liệu và trạng thái bật/tắt. Mỗi địa điểm cần ít nhất 30 POI gồm điểm tham quan, ăn uống, lưu trú. Mỗi bản ghi có:

`destination_id`, `poi_id`, `name_vi`, `name_en`, `category`, `lat`, `lon`, `opening_hours` (cú pháp OSM nếu có), `ticket_price_vnd` (`null` nếu chưa biết), `avg_visit_minutes`, `tags`, `source_url`, `license`, `verified_at`.

Nên bổ sung trạng thái cho từng trường dễ đổi (`opening_hours_status`, `price_status`) và nguồn riêng nếu khác nguồn POI. Tọa độ POI công khai là dữ liệu địa điểm; không được trộn với tọa độ cá nhân của du khách. ID ổn định và có namespace, ví dụ `da-lat:poi:001`, để liên kết itinerary, knowledge và eval mà không va chạm.

Mỗi địa điểm có ít nhất năm vùng hạn chế hoặc nguy hiểm theo mùa, mỗi vùng có `destination_id`, `area_id`, tên, hình học đa giác/bán kính, loại, điều kiện hiệu lực, mức cảnh báo, `source_url`, `license`, `verified_at`. Chỉ ghi vùng thật nếu có căn cứ đáng tin. Nếu nguồn không đủ, đánh dấu gap và không bật địa điểm; không biến kịch bản giả lập thành khẳng định địa lý thật.

Theo [D-11](../product/decisions.md#d-11--vùng-nguy-hiểmhạn-chế-có-thời-hạn), năm tên vùng trong bản tin ngày 31-08-2023 (Phường 3, Phường 10/Mimosa/Prenn, Phường 12, Phường 2, Phường 5) là `historical_risk_fixture`, `status=inactive`, chỉ phục vụ eval. Bản tin chỉ nêu khu vực, không cung cấp ranh giới nguy cơ chính xác: không tự suy ra polygon hazard từ tên phường hoặc pin map. Nếu dùng geometry hành chính để minh họa fixture, phải gắn `geometry_scope=administrative`, nguồn hình học và nhãn “không phải ranh giới nguy hiểm”. Runtime chỉ nạp/chặn `active_restriction` khi có geometry, nguồn chính thức và `effective_until` chưa qua; record không đủ ba điều kiện là `unknown`, không được gọi là vùng cấm.

Travel matrix gồm `destination_id`, cặp `from_poi_id`/`to_poi_id`, mode, `travel_minutes`, `distance_m`, `source`, `calculated_at`, `expires_at?`. Hai POI phải cùng địa điểm. Khi routing lỗi, dùng cache và ghi rõ độ cũ; cache thiếu thì báo không thể xác minh thời gian di chuyển.

## Kho tri thức

Mỗi địa điểm có ít nhất 60 tài liệu với cả `vi` và `en`; phân bố cụ thể theo ngôn ngữ phải ghi trong inventory. Metadata tối thiểu: `destination_id`, `doc_id`, `poi_id?`, `lang`, `title`, `section`, `source_url`, `license`, `retrieved_at`. Tài liệu có thể là nội dung nhóm tự viết với nguồn tham khảo, hoặc trích ngắn nếu giấy phép không cho sao chép toàn văn. Cần thông tin lịch sử/văn hóa và tình huống thiết yếu như phong tục, số khẩn cấp, đường dây hỗ trợ địa phương sau khi kiểm nguồn.

Corpus này được FastAPI gửi tới Gemini Embedding 2 và lưu vector/metadata ở Qdrant Cloud theo [D-05](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed). Vì dùng API managed Free Tier, inventory chỉ được chứa nội dung công khai, đã rõ quyền sử dụng; không đưa review thật, tên/liên hệ khách, vị trí lịch sử, thông tin sức khỏe, secret hay dữ liệu nội bộ vào corpus hoặc truy vấn embedding.

Với Markdown do nhóm tự viết, đặt `content_origin: team_authored`. Trong front matter, `license` mô tả nguồn tham khảo và phải khớp inventory. `document_license` ghi giấy phép áp dụng cho phần văn bản do nhóm biên soạn, để `null` trong lúc chưa xác nhận. Loader chỉ nhận bài khi tài liệu và nguồn đã được duyệt và giấy phép của văn bản thuộc danh sách được hỗ trợ. Metadata của chunk dùng `license` cho quyền sử dụng văn bản và `source_license` cho quyền của nguồn tham khảo.

Review du khách là tùy chọn. Nếu dùng để thử prompt injection, viết ít nhất 20 review hư cấu và đánh dấu rõ `synthetic: true`; không đưa chúng thành bằng chứng factual hay nguồn khẳng định di sản.

## Bảng nguồn và giấy phép

Mỗi file dữ liệu khi triển khai cần một bảng inventory với `record_id/doc_id`, URL gốc, đơn vị xuất bản, loại dữ liệu sử dụng, giấy phép/điều kiện trích, ngày lấy và người kiểm. Link chết hoặc giấy phép không rõ phải nằm trong danh sách cần xử lý, không được ngầm đưa vào kho xuất bản.

Các nguồn gợi ý trong đề bài chỉ là ứng viên; phải kiểm URL, giấy phép, ngày cập nhật và nội dung thực tế trước khi đưa vào dữ liệu. Không ghi ở đây rằng một nguồn đã được xác minh khi nhóm chưa thu thập.

## Eval và tách đáp án

`evals/` cần bộ case chung, bộ riêng cho từng địa điểm và case kiểm tra không rò dữ liệu chéo địa điểm. Tổng tối thiểu vẫn gồm ≥15 yêu cầu chuyến đi với constraint chuẩn, ≥30 câu hỏi narration với `doc_id`/`section` đáp án, ≥8 kịch bản sự cố và ≥10 itinerary cài lỗi cho UC-06; mỗi địa điểm phải có mặt trong từng nhóm case liên quan. Gold answers chỉ runner/chấm điểm đọc. Fixture có `case_id`, `destination_id`, loại, input, expected, nguồn dữ liệu, phiên bản và tính synthetic. Mock weather/booking chỉ dùng để bơm timeout, hết chỗ, đổi giá và dữ liệu bất thường.

