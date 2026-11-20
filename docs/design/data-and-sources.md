# Dữ liệu theo địa điểm, Bảng nguồn và Hướng dẫn Mở rộng Manifest

> Tài liệu này quy định cấu trúc dữ liệu điểm đến, nguyên tắc trung thực dữ liệu, bảng kiểm kê đầy đủ (POI, vùng cảnh báo ứng viên theo D-11, kho tài liệu tri thức, nguồn và giấy phép) cùng hướng dẫn từng bước để bổ sung một điểm đến mới qua `DestinationRegistry`.

---

## 1. Quy tắc Cốt lõi về Tính Trung thực Dữ liệu (Data Truthfulness)

1. **Chỉ lưu dữ kiện có nguồn và giấy phép rõ ràng:** Mọi bản ghi POI, vùng hạn chế và tài liệu tri thức phải liên kết tới `source_url` có trong sổ cái [`data/sources/inventory.yaml`](../../data/sources/inventory.yaml) và được kiểm tra tự động bằng `scripts/validate_sources.py`.
2. **Không bao giờ suy đoán dữ liệu thiếu:** Các trường dễ biến động như `ticket_price_vnd` hoặc `opening_hours` khi chưa xác minh được phải để `null` kèm trạng thái `price_status: "unverified"` hoặc `opening_hours_status: "unverified"`. Giá trị `0` chỉ dùng khi địa điểm được xác minh là miễn phí (`price_status: "verified"`).
3. **Tách biệt tọa độ công khai và vị trí cá nhân:** Tọa độ `lat`/`lon` trong `pois.yaml` và `restrictions.yaml` là tọa độ địa danh công khai; tuyệt đối không trộn lẫn với tọa độ GPS cá nhân của du khách trong phiên.
4. **Định danh gắn Namespace bắt buộc (D-14):** Mọi `poi_id`, `area_id`, `doc_id` và `chunk_id` phải mang tiền tố `<destination_id>:` (ví dụ `da-lat:poi:001`, `nha-trang:hazard:hon-mun`) để validator và bộ lọc RAG ngăn chặn triệt để rò rỉ dữ liệu chéo địa điểm.

---

## 2. Kiểm kê Vùng Nguy hiểm / Hạn chế Ứng viên (Theo Quyết định D-11)

Theo [D-11](../product/decisions.md#d-11--vùng-nguy-hiểmhạn-chế-có-thời-hạn), mỗi điểm đến trong `data/destinations/<destination_id>/restrictions.yaml` hiện có đúng **5 bản ghi ứng viên (`area_kind: "candidate_hazard_fixture"`, `status: "unknown"`)**. Tọa độ `center` từ Wikipedia chỉ là mốc tham chiếu địa danh (`geometry_scope: "landmark_pin"`), không phải đa giác ranh giới cấm thực địa; các bài báo chỉ lưu liên kết tham khảo kèm diễn giải ngắn (`source_review_status: "needs_review"`). Runtime `check_restricted_area` chỉ chặn lịch trình khi bản ghi có `status: "active"`, hình học xác minh từ cơ quan thẩm quyền và `effective_until` còn hiệu lực.

Theo [D-11](../product/decisions.md#d-11--vùng-nguy-hiểmhạn-chế-có-thời-hạn), hai destination hiện có năm bản ghi ứng viên mỗi nơi, `area_kind=candidate_hazard_fixture`, `status=unknown`, hình học chỉ là `landmark_pin`. Không tự suy ra polygon hoặc bán kính hazard từ pin map. Runtime chỉ chặn `active_restriction` khi có hình học `hazard_boundary`, nguồn chính thức và hình học đã được review trong inventory, cùng `published_at`, `effective_from`, `effective_until` còn hiệu lực. Thiếu bằng chứng hoặc hết hạn trả `unknown`, không gọi là vùng an toàn hay vùng cấm. Schema circle/polygon và cổng duyệt chi tiết ở D-11.

Travel matrix gồm `destination_id`, cặp `from_poi_id`/`to_poi_id`, mode, `travel_minutes`, `distance_m`, `source`, `source_url`, `calculated_at`; file có `data_version` khớp manifest và `generated_at`. Hai POI phải cùng địa điểm. Matrix hiện phủ các cặp POI demo có route ORS trả thành công; cặp còn lại gọi ORS khi cần, không điền thời gian giả. Khi routing lỗi, chỉ dùng entry có `source=openrouteservice`, URL Directions đúng mode, không trùng khóa tuyến, cùng destination/data version và chưa đủ 7 ngày kể từ `calculated_at` (đúng mốc 7 ngày là hết hạn); cache thiếu thì báo không thể xác minh thời gian di chuyển. Khi làm mới bằng lệnh D-12, chỉ thay các tuyến ORS gọi thành công và giữ các tuyến cũ còn hạn cùng phiên bản; loại tuyến cũ hết hạn, không ghi đè matrix khi toàn bộ yêu cầu refresh thất bại.

| Điểm đến | `area_id` | Tên vùng / Rủi ro | Loại (`type`) | Nguồn địa danh (`location_source_url` — `approved`, `CC BY-SA 4.0`) | Nguồn phản ánh cảnh báo (`source_url` — `needs_review`, chỉ tham khảo) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `da-lat` | `da-lat:hazard:deo-prenn` | Đèo Prenn — nguy cơ sạt lở mùa mưa | `landslide_risk` | <https://vi.wikipedia.org/wiki/%C4%90%C3%A8o_Prenn> | Thời báo VTV (`vtv.vn`) — phản ánh điểm nguy cơ sạt lở mùa mưa |
| `da-lat` | `da-lat:hazard:deo-ta-nung` | Đèo Tà Nung — khu vực từng sạt lở | `landslide_risk` | <https://vi.wikipedia.org/wiki/%C4%90%C3%A8o_T%C3%A0_Nung> | VnExpress (`vnexpress.net`) — ghi nhận sạt lở và rào cảnh báo trên ĐT 725 |
| `da-lat` | `da-lat:hazard:thac-datanla` | Thác Datanla — hạn chế hoạt động nhảy thác | `activity_restriction` | <https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla> | Báo Thanh Niên (`thanhnien.vn`) — hạn chế nấc nhảy thác 11m |
| `da-lat` | `da-lat:hazard:ho-tuyen-lam` | Hồ Tuyền Lâm — nguy cơ đuối nước | `drowning_risk` | <https://vi.wikipedia.org/wiki/H%E1%BB%93_Tuy%E1%BB%81n_L%C3%A2m> | Báo CAND (`cand.vn`) — cảnh báo nguy cơ đuối nước vùng nước sâu |
| `da-lat` | `da-lat:hazard:ho-xuan-huong` | Hồ Xuân Hương — hoạt động xuồng máy trái phép | `activity_restriction` | <https://vi.wikipedia.org/wiki/H%E1%BB%93_Xu%C3%A2n_H%C6%B0%C6%A1ng_(%C4%90%C3%A0_L%E1%BA%A1t)> | Báo Đầu tư (`baodautu.vn`) — dừng dịch vụ xuồng máy trái phép |
| `nha-trang` | `nha-trang:hazard:hon-mun` | Vùng nước Hòn Mun — hạn chế lặn bảo vệ san hô | `activity_restriction` | <https://vi.wikipedia.org/wiki/H%C3%B2n_Mun> | Báo Dân trí (`dantri.com.vn`) — đề nghị tạm dừng lặn vùng san hô |
| `nha-trang` | `nha-trang:hazard:hon-chong` | Bãi biển khu vực Hòn Chồng — sóng lớn & dòng chảy | `drowning_risk` | <https://vi.wikipedia.org/wiki/H%C3%B2n_Ch%E1%BB%93ng> | Báo Khánh Hòa (`baokhanhhoa.vn`) — cảnh báo dòng RIP và sóng lớn |
| `nha-trang` | `nha-trang:hazard:deo-ru-ri` | Khu vực đường đèo Rù Rì cũ — nguy cơ sạt lở | `landslide_risk` | <https://vi.wikipedia.org/wiki/%C4%90%C3%A8o_R%C3%B9_R%C3%AC> | Báo Khánh Hòa (`baokhanhhoa.vn`) — kế hoạch di dời hộ dân ven đèo cũ |
| `nha-trang` | `nha-trang:hazard:song-cai` | Ven sông Cái Nha Trang — nguy cơ ngập lụt | `flood_risk` | <https://vi.wikipedia.org/wiki/S%C3%B4ng_C%C3%A1i_Nha_Trang> | HTV (`htv.vn`) — cảnh báo lũ trên sông Cái Nha Trang |
| `nha-trang` | `nha-trang:hazard:vinh-nha-trang` | Bãi biển Trần Phú – Phạm Văn Đồng — biển động | `rough_sea_risk` | <https://vi.wikipedia.org/wiki/V%E1%BB%8Bnh_Nha_Trang> | Báo SGGP (`sggp.org.vn`) — cảnh báo không tắm biển khi mưa bão |

---

## 3. Kiểm kê Danh mục Địa điểm (60 POIs — Đà Lạt & Nha Trang)

Mỗi điểm đến có đúng **40 POI**: `data/destinations/<destination_id>/pois.yaml` chứa 25 POI tham quan/ẩm thực (`001..025`), còn `hotel-pois.yaml` chứa 15 cơ sở lưu trú `accommodation` (`026..040`).
Manifest khai báo `poi_path` và `hotel_poi_path`; `DestinationRegistry` hợp nhất hai tệp, kiểm tra namespace, POI trùng lặp và nguồn trước khi API, tool, validator, corpus loader hoặc community sử dụng.
`hotel_poi_path` là tùy chọn để giữ tương thích với manifest chỉ có một tệp POI; nếu đã khai báo thì tệp phải tồn tại trong data root.
Khách sạn có `check_in_time`, `check_out_time`, `reception_hours`, `star_rating`, `star_rating_status` và `price_tier` (`budget`, `midrange`, `upscale`, `luxury`); POI không lưu trú giữ `check_in_time`/`check_out_time` là `null`.
Giấy phép và trạng thái duyệt phụ thuộc từng nguồn trong inventory; giá phòng, giờ và hạng sao khách sạn chưa có nguồn được duyệt giữ trạng thái `unverified`.

### 3.1. Đà Lạt (`data/destinations/da-lat/pois.yaml` + `hotel-pois.yaml` - 40 POI)

Với Markdown do nhóm tự viết, đặt `content_origin: team_authored`. Trong front matter, `license` mô tả nguồn tham khảo và phải khớp inventory. `document_license` ghi giấy phép áp dụng cho phần văn bản do nhóm biên soạn, để `null` trong lúc chưa xác nhận. Loader chỉ nhận bài khi tài liệu và nguồn đã được duyệt và giấy phép của văn bản thuộc danh sách được hỗ trợ. Metadata của chunk dùng `license` cho quyền sử dụng văn bản và `source_license` cho quyền của nguồn tham khảo.

Review du khách là tùy chọn. Nếu dùng để thử prompt injection, viết ít nhất 20 review hư cấu và đánh dấu rõ `synthetic: true`; không đưa chúng thành bằng chứng factual hay nguồn khẳng định di sản.

| `poi_id` | Tên địa điểm (`name_vi`) | Phân loại (`category`) | Giấy phép | Nguồn chính (`source_url`) |
| :--- | :--- | :--- | :--- | :--- |
| `da-lat:poi:001` .. `da-lat:poi:019` | Thác Datanla, Ga Đà Lạt, Dinh III Bảo Đại, Hồ Tuyền Lâm, Hồ Than Thở, Chùa Linh Phước, Biệt thự Hằng Nga (Crazy House), Chợ Đà Lạt, Hồ Xuân Hương, Chùa Linh Sơn, Núi Langbiang, Thung lũng Tình Yêu, Dinh I, Dinh II, Nhà thờ Con Gà, Thác Cam Ly, Thác Prenn, Thác Pongour, Làng Cù Lần | `sightseeing` | `CC BY-SA 4.0` | Wikipedia Tiếng Việt (`vi.wikipedia.org`) |
| `da-lat:poi:020` | Samten Hills Dalat | `sightseeing` | `CC BY-SA 4.0` | <https://mapcarta.com/N13601118101> |
| `da-lat:poi:021` .. `da-lat:poi:025` | Curry Chaaa, Bánh ướt lòng gà LONG, Cơm chay Thanh Đạm, Vcafe, IndiaGate | `restaurant` | `CC BY-SA 4.0` | <https://en.wikivoyage.org/wiki/Da_Lat#Eat> |
| `da-lat:poi:026` .. `da-lat:poi:040` | 15 khách sạn trong `hotel-pois.yaml`, từ `budget` đến `luxury` | `accommodation` | Theo từng nguồn trong inventory; không mặc định giấy phép mở | Booking, Trip.com và website khách sạn theo `source_urls`; dữ kiện chưa duyệt giữ `unverified` |

### 3.2. Nha Trang (`data/destinations/nha-trang/pois.yaml` + `hotel-pois.yaml` - 40 POI)

| `poi_id` | Tên địa điểm (`name_vi`) | Phân loại (`category`) | Giấy phép | Nguồn chính (`source_url`) |
| :--- | :--- | :--- | :--- | :--- |
| `nha-trang:poi:001` .. `nha-trang:poi:019` | Tháp Bà Ponagar, Viện Hải dương học, VinWonders Nha Trang, Hòn Tằm, Hòn Chồng, Đảo Khỉ (Hòn Lao), Hòn Miễu, Hòn Mun, Chùa Long Sơn, Tháp Trầm Hương, Bãi biển Trần Phú, Nhà thờ Núi, Ga Nha Trang, Bãi biển Dốc Lết, Vịnh Vân Phong, Vịnh Ninh Vân, Bãi Dài, Làng nghề Trường Sơn, KDL Con Sẻ Tre | `sightseeing` | `CC BY-SA 4.0` | Wikipedia (`vi`/`en`), Wikivoyage, Mapcarta (`N11929829169`) |
| `nha-trang:poi:020` .. `nha-trang:poi:025` | Sailing Club Nha Trang, Lạc Cảnh, Ẩm thực chay Bồ Đề Sao, Huyền Hương — Bánh Căn 37, Mì Quảng 82, Alpaca Coffee | `restaurant` | `CC BY-SA 4.0` | <https://en.wikivoyage.org/wiki/Nha_Trang#Eat> & `#Coffee_shops` |
| `nha-trang:poi:026` .. `nha-trang:poi:040` | 15 khách sạn trong `hotel-pois.yaml`, từ `budget` đến `luxury` | `accommodation` | Theo từng nguồn trong inventory; không mặc định giấy phép mở | Booking, Trip.com và website khách sạn theo `source_urls`; dữ kiện chưa duyệt giữ `unverified` |

---

## 4. Kiểm kê Kho Tri thức (Corpus) và Sổ cái Nguồn (`data/sources/inventory.yaml`)

- **Kho tài liệu thuyết minh (`corpus/`):** Mỗi điểm đến chứa các tệp Markdown có cấu trúc trong `data/destinations/da-lat/corpus/` và `data/destinations/nha-trang/corpus/` (bao gồm bài viết về từng POI, phong tục trang phục `phong-tuc-trang-phuc.vi.md`, đổi tiền `doi-tien.vi.md`, đường dây hỗ trợ du lịch `hotline-du-lich.vi.md` và số khẩn cấp `so-khan-cap.vi.md`).
- **Quy tắc Ingest lên Qdrant Cloud (D-05):** Chỉ các nguồn có trạng thái `status: "approved"` và giấy phép cho phép phái sinh/tóm tắt mới được nhúng vector qua `gemini-embedding-2` (768 chiều). Các nguồn có `status: "needs_review"` chỉ lưu URL đối chiếu trong sổ cái, tuyệt đối không sao chép nguyên văn hay nạp vào vector store.

### Bảng Tổng hợp Toàn bộ 72 Nguồn trong `data/sources/inventory.yaml` & API Thời gian thực

| `source_id` / Dịch vụ | Phạm vi (`destination_id`) | Loại dữ liệu (`data_type`) | Đơn vị xuất bản (`publisher`) | Giấy phép / Điều khoản (`license`) | Trạng thái (`status`) | URL gốc |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `src:da-lat:wiki:*` (22 nguồn địa danh & hành chính Đà Lạt) | `da-lat` | `culture_history` / `poi_info` / `hazard_restriction` | Wikipedia contributors | `CC BY-SA 4.0` | `approved` | `https://vi.wikipedia.org/wiki/...` (Thác Datanla, Ga Đà Lạt, Dinh I/II/III, Hồ Tuyền Lâm, Hồ Than Thở, Hồ Xuân Hương, Chùa Linh Phước, Chùa Linh Sơn, Crazy House, Chợ Đà Lạt, Langbiang, Thung lũng Tình Yêu, Nhà thờ Con Gà, Thác Cam Ly, Thác Prenn, Thác Pongour, Làng Cù Lần, Đèo Prenn, Đèo Tà Nung) |
| `src:da-lat:mapcarta:samten-hills` | `da-lat` | `poi_info` | Mapcarta contributors | `CC BY-SA 4.0` | `approved` | <https://mapcarta.com/N13601118101> |
| `src:da-lat:wikivoyage:eat` & `sleep` | `da-lat` | `poi_info` | Wikivoyage contributors | `CC BY-SA 4.0` | `approved` | <https://en.wikivoyage.org/wiki/Da_Lat#Eat> · `#Sleep` |
| `src:da-lat:traveloka:dia-diem-du-lich` | `da-lat` | `poi_info` | Traveloka Vietnam | `All Rights Reserved (Proprietary)` (chỉ đối chiếu giá/giờ công khai) | `approved` | <https://www.traveloka.com/vi-vn/explore/destination/dia-diem-du-lich-da-lat/107929> |
| `src:da-lat:news:canh-bao-sat-lo` | `da-lat` | `hazard_restriction` | Báo Lâm Đồng điện tử | `Public Official News` | `approved` | <https://baolamdong.vn> |
| `src:nha-trang:wiki:*` (17 nguồn địa danh Nha Trang) | `nha-trang` | `culture_history` / `poi_info` | Wikipedia contributors | `CC BY-SA 4.0` | `approved` | `https://vi.wikipedia.org/wiki/...` & `en.wikipedia.org` (Po Nagar, Viện Hải dương học, Hòn Tằm, Hòn Chồng, Hòn Miễu, Hòn Mun, Chùa Long Sơn, Tháp Trầm Hương, Nhà thờ Núi, Ga Nha Trang, Dốc Lết, Vịnh Vân Phong, Vịnh Ninh Vân, Con Sẻ Tre, Sông Cái, Vịnh Nha Trang, Đèo Rù Rì) |
| `src:nha-trang:wikivoyage:*` (5 mục) | `nha-trang` | `poi_info` | Wikivoyage contributors | `CC BY-SA 4.0` | `approved` | <https://en.wikivoyage.org/wiki/Nha_Trang> (`#Amusement_and_mud_bath_parks`, `#Further_afield`, `#Beaches`, `#Eat`, `#Coffee_shops`, `#Sleep`) |
| `src:nha-trang:mapcarta:lang-nghe-truong-son` | `nha-trang` | `poi_info` | Mapcarta contributors | `CC BY-SA 4.0` | `approved` | <https://mapcarta.com/N11929829169> |
| `src:nha-trang:osm:mountain-landmarks` | `nha-trang` | `hazard_restriction` | OpenStreetMap contributors | `ODbL 1.0` | `approved` | <https://www.openstreetmap.org/search?query=Nui+Co+Tien+Nha+Trang> |
| `src:nha-trang:vinpearl:dia-diem-du-lich` | `nha-trang` | `poi_info` | Vinpearl | `All Rights Reserved (Proprietary)` (chỉ đối chiếu dữ kiện công khai) | `approved` | <https://vinpearl.com/vi/dia-diem-du-lich-nha-trang-dep-noi-tieng> |
| `src:nha-trang:letsflytravel:chua-long-son` | `nha-trang` | `poi_info` | Let's Fly Travel | Chỉ dùng đối chiếu dữ kiện công khai | `approved` | <https://letsflytravel.vn/chua-long-son> |
| `src:nha-trang:news:canh-bao-sat-lo-vung-nui` | `nha-trang` | `hazard_restriction` | Báo Khánh Hòa điện tử | `Public Official News` | `approved` | <https://baokhanhhoa.vn> |
| `src:general:gov:emergency-hotlines` | `general` | `emergency_hotline` | Cổng TTĐT Chính phủ | `Public Domain` | `approved` | <https://chinhphu.vn/cac-so-dien-thoai-khan-cap-tai-viet-nam> |
| 10 nguồn báo chí cảnh báo ứng viên D-11 (`vtv`, `vnexpress`, `thanhnien`, `cand`, `baodautu`, `dantri`, `baokhanhhoa` x2, `htv`, `sggp`) | `da-lat` & `nha-trang` | `hazard_restriction` | Các cơ quan báo chí | Bản quyền nhà xuất bản; chỉ lưu URL tham khảo và diễn giải ngắn, không sao chép toàn văn/ảnh | `needs_review` | Xem cột URL tại Bảng Mục 2 |
| 5 nguồn thông tin chung & hỗ trợ du khách (`vietnamtourism` x2, `congan-khanhhoa`, `dalat-info`, `khanhhoa`) | `general`, `da-lat`, `nha-trang` | `poi_info`, `culture_history`, `emergency_hotline` | Vietnam Tourism, Công an Khánh Hòa, TTXTDL Lâm Đồng & Khánh Hòa | Chưa xác nhận giấy phép mở; chỉ đối chiếu dữ kiện công khai | `needs_review` | <https://vietnam.travel/>, <https://dalat-info.gov.vn/>, <https://ttdhsdl.khanhhoa.gov.vn/> |
| **Open-Meteo Forecast API** (Runtime Tool) | Mọi điểm đến | Dự báo thời tiết 24h | Open-Meteo | `CC BY 4.0` (Phi thương mại — Non-Commercial API Terms) | `approved` | <https://api.open-meteo.com/v1/forecast> |
| **openrouteservice Standard API** (Runtime Tool) | Mọi điểm đến | Thời gian & quãng đường di chuyển | HeiGIT / OpenStreetMap contributors | `CC BY 4.0` & `ODbL 1.0` (ghi công openrouteservice & OpenStreetMap) | `approved` | <https://api.heigit.org/openrouteservice/v2/directions/> |

---

## 5. Hướng dẫn Từng bước Bổ sung Điểm đến Mới (Destination Onboarding Guide)

Kiến trúc đa địa điểm cho phép mở rộng sang một thành phố mới (ví dụ `<new_id>`) **mà không cần sửa đổi bất kỳ dòng mã nào trong workflow hay công cụ** (D-14). Quy trình gồm 5 bước và 2 cổng kiểm định bắt buộc trước khi bật `enabled: true`:

### Bước 1: Khởi tạo Cấu trúc Thư mục & `manifest.yaml`
Tạo thư mục `data/destinations/<new_id>/` với tệp `manifest.yaml` (đặt `enabled: false` trong suốt quá trình chuẩn bị dữ liệu):
```yaml
destination_id: "<new_id>"
name_vi: "<Tên tiếng Việt>"
name_en: "<Tên tiếng Anh>"
enabled: false
timezone: "Asia/Ho_Chi_Minh"
bounds:
  north: 0.0
  south: 0.0
  east: 0.0
  west: 0.0
schema_version: "1.0.0"
data_version: "2026.11.01"
poi_path: "pois.yaml"
restrictions_path: "restrictions.yaml"
sources_path: "../../sources/inventory.yaml"
corpus_path: "corpus/"
travel_matrix_path: "travel_matrix.json"
```
> **Lưu ý:** `DestinationRegistry` kiểm tra nghiêm ngặt mọi đường dẫn trong manifest phải nằm bên trong thư mục `data/` (chống path traversal).

### Bước 2: Đăng ký Nguồn vào `data/sources/inventory.yaml`
- Khai báo toàn bộ nguồn sử dụng cho `<new_id>` vào `data/sources/inventory.yaml` với `source_id` có tiền tố `src:<new_id>:...`.
- Chạy trình kiểm tra tính hợp lệ của sổ cái nguồn:
  ```bash
  apps/backend/.venv/bin/python scripts/validate_sources.py
  ```

### Bước 3: Chuẩn bị Bộ Dữ liệu Đạt Cổng Sẵn sàng (Data Readiness Gate)
Trước khi bật địa điểm, thư mục `data/destinations/<new_id>/` phải thỏa mãn đầy đủ 4 tiêu chí định lượng:
1. **Tối thiểu 30 POI (`pois.yaml`):** Bao gồm đầy đủ các nhóm tham quan (`sightseeing`), ăn uống (`restaurant`) và lưu trú (`accommodation`). Mọi `poi_id` phải có tiền tố `<new_id>:poi:...`; các trường chưa xác minh phải để `null` kèm `unverified`.
2. **Tối thiểu 5 Vùng Hạn chế / Nguy hiểm có Nguồn (`restrictions.yaml`):** Mỗi bản ghi có `area_id` mang tiền tố `<new_id>:hazard:...`, liên kết rõ `location_source_url` và `source_url`. Chỉ đặt `status: "active"` khi có đa giác/bán kính chính thức và thời hạn `effective_until` còn hiệu lực.
3. **Tối thiểu 60 Tài liệu Tri thức (`corpus/`):** Gồm cả tiếng Việt (`vi`) và tiếng Anh (`en`), bao phủ lịch sử, văn hóa, ẩm thực, phong tục và số điện thoại khẩn cấp địa phương, được nhúng vào collection Qdrant Cloud kèm metadata `destination_id: "<new_id>"`.
4. **Ma trận Di chuyển (`travel_matrix.json`):** Tính toán trước các cặp `from_poi_id` / `to_poi_id` nội vùng cùng `destination_id` để làm bộ nhớ đệm dự phòng khi openrouteservice gián đoạn.

### Bước 4: Vượt qua Cổng Kiểm thử Cô lập & Đánh giá (Eval & Isolation Gate)
1. **Kiểm tra 0 Rò rỉ Dữ liệu Chéo Địa điểm (Zero Cross-Destination Leakage):**
   - Bổ sung các ca kiểm thử cô lập vào `evals/fixtures/` để xác minh khi `destination_id = "<new_id>"`, không một POI, vùng hạn chế, cache thời tiết/di chuyển hoặc đoạn trích dẫn RAG nào của `da-lat` hay `nha-trang` xuất hiện trong kết quả (và ngược lại).
2. **Đạt Ngưỡng Benchmark trên cả 6 Use Case:**
   - Thêm bộ ca kiểm thử cho `<new_id>` trong `evals/fixtures/` và đáp án trong `evals/gold/`.
   - Chạy bộ kiểm thử để xác nhận `<new_id>` đạt đầy đủ ngưỡng: UC-01 (≥90% ràng buộc cứng), UC-02 (≥85% qua validator trong ≤4 vòng), UC-03 (`Recall@5 >= 0.80`, `100%` citation hợp lệ), UC-04 (≥85% phương án sự cố hợp lệ), UC-06 (≥75% phát hiện lỗi cài sẵn), UC-07 (≥80% áp dụng đúng sở thích).

### Bước 5: Kích hoạt Điểm đến
Sau khi vượt qua toàn bộ Cổng Dữ liệu (Bước 3) và Cổng Eval (Bước 4), chuyển `enabled: true` trong `data/destinations/<new_id>/manifest.yaml` và chạy lại `./scripts/run-ci.sh` để xác nhận `GET /api/destinations` công bố điểm đến mới thành công.
