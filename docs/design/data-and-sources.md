# Dữ liệu Đà Lạt và nguồn

## Quy tắc cốt lõi

Chỉ đưa dữ kiện có nguồn và giấy phép rõ vào kho. Trường chưa xác minh giữ `null`, kèm trạng thái; không điền ước đoán. `verified_at` là lúc nhóm kiểm nguồn, không tự đồng nghĩa với dữ liệu vẫn còn đúng tại ngày đi. Dữ liệu thời gian thực cần gọi tool hoặc thể hiện rõ độ cũ.

## Bộ dữ liệu điểm đến

Đường dẫn dự kiến `data/destinations/da-lat/`. Cần ít nhất 30 POI gồm điểm tham quan, ăn uống, lưu trú. Mỗi bản ghi có:

`poi_id`, `name_vi`, `name_en`, `category`, `lat`, `lon`, `opening_hours` (cú pháp OSM nếu có), `ticket_price_vnd` (`null` nếu chưa biết), `avg_visit_minutes`, `tags`, `source_url`, `license`, `verified_at`.

Nên bổ sung trạng thái cho từng trường dễ đổi (`opening_hours_status`, `price_status`) và nguồn riêng nếu khác nguồn POI. Tọa độ POI công khai là dữ liệu địa điểm; không được trộn với tọa độ cá nhân của du khách. ID ổn định để liên kết itinerary, knowledge và eval.

Ít nhất năm vùng hạn chế hoặc nguy hiểm theo mùa, mỗi vùng có `area_id`, tên, hình học đa giác/bán kính, loại, điều kiện hiệu lực, mức cảnh báo, `source_url`, `license`, `verified_at`. Chỉ ghi vùng thật nếu có căn cứ đáng tin. Nếu nguồn không đủ, đánh dấu gap và báo nhóm; không biến kịch bản giả lập thành khẳng định địa lý thật.

Theo [D-11](../product/decisions.md#d-11--vùng-nguy-hiểmhạn-chế-có-thời-hạn), năm tên vùng trong bản tin ngày 31-08-2023 (Phường 3, Phường 10/Mimosa/Prenn, Phường 12, Phường 2, Phường 5) là `historical_risk_fixture`, `status=inactive`, chỉ phục vụ eval. Bản tin chỉ nêu khu vực, không cung cấp ranh giới nguy cơ chính xác: không tự suy ra polygon hazard từ tên phường hoặc pin map. Nếu dùng geometry hành chính để minh họa fixture, phải gắn `geometry_scope=administrative`, nguồn hình học và nhãn “không phải ranh giới nguy hiểm”. Runtime chỉ nạp/chặn `active_restriction` khi có geometry, nguồn chính thức và `effective_until` chưa qua; record không đủ ba điều kiện là `unknown`, không được gọi là vùng cấm.

Travel matrix gồm cặp `from_poi_id`/`to_poi_id`, mode, `travel_minutes`, `distance_m`, `source`, `calculated_at`, `expires_at?`. Khi routing lỗi, dùng cache và ghi rõ độ cũ; cache thiếu thì báo không thể xác minh thời gian di chuyển.

## Kho tri thức

Ít nhất 60 tài liệu với cả `vi` và `en`; phân bố cụ thể theo ngôn ngữ phải ghi trong inventory. Metadata tối thiểu: `doc_id`, `poi_id?`, `lang`, `title`, `section`, `source_url`, `license`, `retrieved_at`. Tài liệu có thể là nội dung nhóm tự viết với nguồn tham khảo, hoặc trích ngắn nếu giấy phép không cho sao chép toàn văn. Cần thông tin lịch sử/văn hóa và tình huống thiết yếu như phong tục, số khẩn cấp, đường dây hỗ trợ địa phương sau khi kiểm nguồn.

Corpus này được FastAPI gửi tới Gemini Embedding 2 và lưu vector/metadata ở Qdrant Cloud theo [D-05](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed). Vì dùng API managed Free Tier, inventory chỉ được chứa nội dung công khai, đã rõ quyền sử dụng; không đưa review thật, tên/liên hệ khách, vị trí lịch sử, thông tin sức khỏe, secret hay dữ liệu nội bộ vào corpus hoặc truy vấn embedding.

Review du khách là tùy chọn. Nếu dùng để thử prompt injection, viết ít nhất 20 review hư cấu và đánh dấu rõ `synthetic: true`; không đưa chúng thành bằng chứng factual hay nguồn khẳng định di sản.

## Bảng nguồn và giấy phép

Mỗi file dữ liệu khi triển khai cần một bảng inventory với `record_id/doc_id`, URL gốc, đơn vị xuất bản, loại dữ liệu sử dụng, giấy phép/điều kiện trích, ngày lấy và người kiểm. Link chết hoặc giấy phép không rõ phải nằm trong danh sách cần xử lý, không được ngầm đưa vào kho xuất bản.

Các nguồn gợi ý trong đề bài chỉ là ứng viên; phải kiểm URL, giấy phép, ngày cập nhật và nội dung thực tế trước khi đưa vào dữ liệu. Không ghi ở đây rằng một nguồn đã được xác minh khi nhóm chưa thu thập.

## Eval và tách đáp án

`evals/` cần ≥15 yêu cầu chuyến đi với constraint chuẩn, ≥30 câu hỏi narration với `doc_id`/`section` đáp án (có câu không có đáp án), ≥8 kịch bản sự cố và ≥10 itinerary cài lỗi cho UC-06. Gold answers chỉ runner/chấm điểm đọc; agent xử lý request không được truy cập chúng. Mock weather/booking phải bơm được timeout, hết chỗ, đổi giá và dữ liệu bất thường. Fixture cần có `case_id`, loại, input, expected, nguồn dữ liệu, phiên bản và tính synthetic.

