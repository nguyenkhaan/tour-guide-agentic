# Dữ liệu theo địa điểm, Bảng nguồn và Hướng dẫn Mở rộng Manifest

> Tài liệu này quy định cấu trúc dữ liệu điểm đến, nguyên tắc trung thực dữ liệu, bảng kiểm kê đầy đủ (POI, vùng cảnh báo ứng viên theo D-11, kho tài liệu tri thức, nguồn và giấy phép) cùng hướng dẫn từng bước để bổ sung một điểm đến mới qua `DestinationRegistry`.

---

## 1. Quy tắc Cốt lõi về Tính Trung thực Dữ liệu (Data Truthfulness)

1. **Chỉ lưu dữ kiện có nguồn:** Mọi bản ghi POI, vùng hạn chế và tài liệu tri thức phải liên kết tới `source_url` có trong sổ cái [`data/sources/inventory.yaml`](../../data/sources/inventory.yaml) và được kiểm tra tự động bằng `scripts/validate_sources.py`.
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

## 3. Kiểm kê Danh mục Địa điểm (160 POI)

Bộ dữ liệu `2026.11.20` có đúng **80 POI mỗi điểm đến**: `pois.yaml` chứa 65 POI tham quan/ẩm thực (`001`–`025`, `041`–`080`), còn `hotel-pois.yaml` chứa 15 cơ sở lưu trú (`026`–`040`). Đợt mở rộng giữ 40 POI mới mỗi nơi; các POI mới từng mang ID `031`–`040` được chuyển sang `071`–`080` để không trùng ID khách sạn. Nội dung, nguồn, giờ và giá của các POI mới được giữ nguyên.

Manifest khai báo `poi_path` và `hotel_poi_path`; `DestinationRegistry` hợp nhất hai tệp, kiểm tra namespace, ID trùng lặp và nguồn trước khi API, tool, validator, corpus loader hoặc community sử dụng. `hotel_poi_path` là tùy chọn; nếu đã khai báo thì tệp phải tồn tại trong data root. Khách sạn giữ các trường giờ nhận/trả phòng, giờ lễ tân, hạng sao và phân khúc giá của bộ dữ liệu lưu trú; dữ kiện chưa được xác minh giữ trạng thái `unverified`.

| Điểm đến | Tham quan `sightseeing` | Ăn uống/cà phê `restaurant` | Lưu trú `accommodation` | Tổng |
| --- | ---: | ---: | ---: | ---: |
| Đà Lạt | 43 | 22 | 15 | 80 |
| Nha Trang | 44 | 21 | 15 | 80 |

`category` giữ hệ phân loại hiện hành; quán cà phê dùng `restaurant` và tag `coffee`. Di tích, bảo tàng, chùa/nhà thờ, làng nghề/làng cổ, vườn hoa, cảnh quan tự nhiên, công viên, nhà hát, chợ và trung tâm mua sắm được phân biệt bằng tên và `tags`. Tên tiếng Anh mới là bản dịch do nhóm biên soạn, không được trình bày như tên thương mại do nguồn công bố.

POI mới dùng đúng 15 trường và thứ tự của bản mẫu: `poi_id`, `destination_id`, `name_vi`, `name_en`, `category`, `lat`, `lon`, `source_urls`, `opening_hours`, `opening_hours_status`, `ticket_prices`, `images`, `avg_visit_minutes`, `tags`, `verified_at`. Mỗi nguồn có đúng `source_id`, `url`, `license`; mỗi giá vé có đúng `label_vn`, `price_vnd`, `source_id`, `price_status`, `traveler_group`; mỗi ảnh có đúng `url`, `is_primary`, `source_id`. Không thêm trường ghi chú hoặc điều kiện ngoài bộ mẫu.

Thông tin thiếu dùng `null`, không dùng mảng rỗng hoặc số 0 để thay dữ liệu chưa biết. Giá miễn phí trong một ô mặc định không đủ chứng minh mọi dịch vụ đều miễn phí, đặc biệt khi bản hồ sơ mới ghi “Đang cập nhật” hoặc phần mô tả có giá khác. Khoảng giá và ghi chú điều kiện được giữ trong corpus và bằng chứng nguồn, không thêm trường vào POI. `ticket_prices` chỉ chứa giá cố định có phạm vi rõ; vé có điều kiện chưa biểu diễn được bằng bộ trường mẫu giữ `traveler_group: null`. `avg_visit_minutes` mới, khi có, là thời lượng gợi ý của hồ sơ nguồn, không phải phép đo thực địa.

Pin công khai được lưu nguyên số từ nguồn đã đối chiếu. Pin của làng, đảo hoặc công viên không đại diện ranh giới hoặc bảo đảm vị trí cửa vào. Không tạo cache tuyến hoặc thời gian di chuyển bằng ước lượng từ các pin.

Nội dung thực tế trong YAML và inventory là dữ liệu gốc, không duy trì một bảng nguồn tĩnh cạnh tranh với chúng.

## 4. Kho tri thức và Sổ cái Nguồn

| Điểm đến | Markdown trước đợt bổ sung | Bài mới tiếng Việt | Bài mới tiếng Anh | Tổng Markdown |
| --- | ---: | ---: | ---: | ---: |
| Đà Lạt | 60 | 40 | 40 | 140 |
| Nha Trang | 61 | 40 | 40 | 141 |

Toàn bộ 121 tài liệu Markdown cũ và hai tệp giữ thư mục corpus được giữ nguyên. Với 40 bài Việt–Anh của 20 POI đổi ID, chỉ cập nhật `poi_id` trong front matter; giữ nguyên `doc_id`, nội dung và nguồn. Không chỉnh sửa các bài tổng hợp/hỗ trợ du lịch đã có. Mỗi POI mới có hai bài cùng slug, hậu tố `.vi.md`/`.en.md`, `doc_id` và `poi_id` gắn đúng namespace. Bài mới có mở đầu, đề mục riêng, thông tin tham quan và danh sách nguồn tham khảo.

Inventory có **487 nguồn**; metadata nguồn được giữ theo từng bản ghi, không đổi ID nguồn khi đổi ID POI. Nguồn mới ghi `collector: nhanhoaitran`, `reviewer: cloudian`, `status: approved`, ngày đối chiếu `2026-11-20`. Những nguồn cũ được tái sử dụng giữ nguyên metadata. URL có mã bài trong query được phân biệt; không loại query rồi coi các bài khác nhau là một nguồn.

Inventory ghi giấy phép thực tế hoặc `Unverified`; giấy phép chưa xác định trong `source_urls` của POI để `null`. Văn bản Mapcarta ghi riêng CC BY-SA 4.0 và nguồn tọa độ OpenStreetMap ODbL 1.0 trong ghi chú. Trang Lâm Đồng và Đà Lạt có nhiều hồ sơ đồng bộ, không tính chúng là hai kiểm chứng độc lập.

Corpus mới đặt `content_origin: team_authored`, `document_license: CC BY-SA 4.0`. `license`/`source_id`/`source_url` ở front matter phải khớp nguồn chính trong inventory. Loader tiếp tục yêu cầu cả tài liệu và nguồn `approved`, reviewer có mặt, namespace đúng và giấy phép văn bản thuộc allowlist. `needs_review` không được ingest. Không sửa allowlist hoặc bỏ cổng duyệt để nhận nguồn công khai.

Preview local đọc được toàn bộ 281 tài liệu, không có tài liệu bị bỏ qua. Bước này chưa tạo embedding hoặc upsert Qdrant; chưa phải bằng chứng đạt lại Recall@5 của corpus mới. Sau khi re-index cần chạy cổng UC-03 theo tài liệu RAG.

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
