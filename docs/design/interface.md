# Đặc tả trải nghiệm và màn hình

> Ứng dụng chạy tốt trên điện thoại bằng React Native với TypeScript. Hành vi dưới đây áp dụng cho màn hình mobile native.

## Nguyên tắc giao diện

- Người dùng luôn thấy agent đang làm bước nào: hỏi thông tin, lấy nguồn, kiểm lịch trình, review, chờ xác nhận hay gặp lỗi.
- Dữ kiện có nguồn có thể mở xem nguồn và thời điểm kiểm. Giá/giờ thiếu phải hiện nhãn “chưa xác minh”, không hiển thị thành 0.
- Bản đồ có POI, thứ tự ngày, tuyến và thời gian/quãng đường di chuyển từ backend. Thiếu Google key thì dùng Leaflet + OpenStreetMap với attribution có link; có key thì dùng Google Maps JS. Giữ chọn POI, zoom, căn giữa, toàn màn hình và ảnh vệ tinh; lớp giao thông trực tiếp bị vô hiệu hóa khi dùng OSM. Khi tải tile lỗi, hiện thông báo kiểm tra Internet/DNS và nút thử lại, vẫn giữ POI/tuyến hiện có; cảnh báo tự tắt khi các tile lỗi đã tải lại thành công hoặc rời vùng nhìn. Native WebView nạp HTML với `baseUrl` lấy từ cấu hình API của app (ADR `docs/adr/20261113-planning-map-weather-progress.md`).
- Vị trí mặc định tắt. Nút bật giải thích việc dùng vị trí trong phiên và hiển thị trạng thái quyền; từ chối vẫn dùng được lịch trình và thuyết minh chọn POI thủ công.
- Nội dung và các nút quan trọng dùng được bằng tiếng Việt/Anh, cỡ chữ dễ đọc, thao tác chạm rõ và có trạng thái tải/lỗi/trống.

## Trạng thái UI dùng chung

Ngày CalendarView/nhập tay được kiểm hợp lệ, đổi từ `DD/MM/YYYY` thành ISO `YYYY-MM-DD` trong `profile_input` khi tạo trip bằng wizard. API cũng giữ tương thích với cặp `start_date`/`end_date` ở cấp request. Backend dùng ngày đã chọn sau validation thay vì yêu cầu model đọc lại; câu trả lời bổ sung chỉ gửi `request_text`, không gửi kèm cặp ngày cũ từ form.

Bottom navigation chuyển giữa năm tab `Khám phá | Trợ lý | Cẩm nang | Kế hoạch | Hồ sơ`. Mỗi tab giữ stack riêng trong phiên ứng dụng; đổi tab không push màn hình vào stack của tab đang mở và không reset dữ liệu nhập. `Cẩm nang` là tab trung tâm, tải catalog Đà Lạt/Nha Trang sau đăng nhập và không yêu cầu trip. Tab Kế hoạch mở lại đúng bước đang làm; Back (kể cả Android Back) lùi trong stack tạo trip hoặc từ Trip Assistant về itinerary, không đi qua lịch sử đổi tab. Bắt đầu trip mới tạo lại riêng stack Kế hoạch với Chọn điểm đến → Thiết lập cơ bản; các bước tiếp theo được push theo luồng. Trang chọn điểm đến ở gốc stack không hiển thị nút Back. Đăng xuất hủy các stack cùng dữ liệu phiên. Mở một trip từ tab khác (Home) dựng lại stack Kế hoạch thành Danh sách kế hoạch → Lịch trình, nên Back ở màn lịch trình luôn về danh sách kế hoạch; sửa hồ sơ trip là nút riêng `Sửa hồ sơ` trên header, không phải Back. Trip chưa có lịch trình hiện trạng thái `Tiếp tục lập kế hoạch` thay vì ngõ cụt. Popup chi tiết địa điểm trong lịch trình có nút `Xem trong Cẩm nang`, dựng stack Cẩm nang thành Danh sách → Chi tiết (tra `poi_id` sang `doc_id`; địa điểm chưa có bài thì hiện thông tin cơ bản từ catalog). Màn lịch trình có ba lối tắt: Hỏi trợ lý, Báo sự cố (`IncidentReport`), Tiến trình xử lý (`TraceSummary`); Hồ sơ mở `MemoryList`, `PrivacyCenter`, `TraceSummary`. Các màn chưa có API (sự cố, bộ nhớ, quyền riêng tư, trace) và các khối API lỗi do không kết nối được (hội thoại, cẩm nang, kết quả kiểm tra, cảnh báo, trang chủ) hiển thị dữ liệu minh hoạ kèm nhãn `Demo` và nút thử lại; không bao giờ hiển thị dữ liệu minh hoạ không có nhãn. UI không hiển thị chuỗi kỹ thuật của backend (message của validator/reviewer/alert, mã lỗi, id): luật được ánh xạ sang câu tiếng Việt có icon, gộp theo loại.

Mọi màn hình gọi API dùng cùng tập trạng thái: `loading`, `success`, `empty`, `validation_error`, `unauthorized`, `conflict`, `unavailable`. Mobile map `422` thành `validation_error`, `401` thành `unauthorized`, `409` thành `conflict`, và `503`/timeout/mất kết nối thành `unavailable`. Nội dung lỗi lấy từ `detail` trong error envelope dùng chung; không tự phân tích chuỗi lỗi riêng cho từng màn hình.

## Màn hình tối thiểu

| Màn hình | Hành động chính | Trạng thái đặc biệt |
| --- | --- | --- |
| Chọn địa điểm | Xem danh sách từ API catalog và chọn Đà Lạt hoặc Nha Trang | Registry lỗi; địa điểm tạm tắt hoặc chưa được hỗ trợ |
| Tạo hồ sơ chuyến đi | Wizard TRIP-01/02 kèm chữ tự do tùy chọn; TRIP-03 hiển thị câu hỏi bổ sung thật (tối đa 3 câu/lượt), rồi các thẻ POI thật khi profile đã đủ dữ kiện; TRIP-04 xem `TripProfile` do server trả (D-21) | Thiếu/mâu thuẫn; điểm đến ngoài phạm vi |
| Lịch trình và bản đồ | Xem từng ngày/slot, nguồn, chi phí, vi phạm còn lại, tiến trình validator | Weather/routing lỗi; giờ/giá chưa xác minh |
| Review của nhóm agent | Xem verdict và findings của local, budget, safety theo slot | High finding chưa giải quyết; vòng review đã hết |
| Cẩm nang | Duyệt/search/filter POI và chủ đề, xem corpus/source/image, chọn ngôn ngữ và narration | Catalog lỗi; thiếu ngôn ngữ; không có ảnh; provider lỗi |
| Thuyết minh | Chọn POI hoặc dùng vị trí khi đã cho phép, chọn ngắn/chi tiết, xem citation | Không có thông tin; nguồn lỗi; TTS tùy chọn |
| Xử lý sự cố | Báo sự cố, xem 1–3 phương án và ảnh hưởng, chọn một phương án | Chờ chọn sau resume; lỗi tool giữ lịch cũ |
| Booking giả lập | Xem giá/chính sách/ngân sách, hold, xác nhận hoặc hủy | Giá đổi; approval hết hạn; giao dịch giả lập |
| Sở thích và riêng tư | Xem/sửa/xóa từng memory, quản lý vị trí, xóa trip data | Mục nhạy cảm cần consent riêng; mục hết hạn |
| Tiến trình và eval | Xem run_id, node, tool, review, trạng thái eval tổng hợp | Trace che dữ liệu; không lộ gold answers |

Luồng mobile UC-01 nối catalog ở HOME-02, gửi field có cấu trúc của TRIP-01/02 qua `profile_input` và phần nhập tự do qua `request_text`, hỏi lại tại TRIP-03 và hiển thị profile backend ở TRIP-04. Bản nháp chỉ giữ trong bộ nhớ của phiên ứng dụng. Khi có trẻ em, form yêu cầu nhập tuổi từng trẻ; không tự điền tuổi, ngân sách hoặc giá trị còn thiếu. TRIP-03 tải POI thật qua API gợi ý khi profile đã sẵn sàng, hiển thị thẻ chọn có tên/lý do/nguồn, loading, retry, empty, unsupported, tạm tắt và conflict. Gợi ý được cache trong bộ nhớ theo trip/version; lựa chọn và câu trả lời được giữ khi request lỗi. `needs_clarification` do ràng buộc chưa hỗ trợ chỉ có message: không tự tạo câu hỏi giả, cho chỉnh sửa hoặc xem profile mà không chọn POI. Người dùng có thể tiếp tục TRIP-04 không chọn gợi ý. Khi profile đã sẵn sàng và lưu lựa chọn/mong muốn thành công thì tự chuyển TRIP-04, không tải lại gợi ý trong nền sau PATCH. Nếu profile vẫn thiếu dữ kiện thì tiếp tục hỏi; nếu vừa trở nên sẵn sàng sau câu trả lời thì hiển thị gợi ý lần đầu. Effect bị React StrictMode cleanup trước khi gửi phải bỏ qua request; retry chỉ gửi thêm khi người dùng chủ động thử lại. Không lưu thêm key vào database. PLAN-05 đã gọi planner API thật từ UC-02 và chuyển tới `ItineraryResult` khi thành công; có xử lý lỗi/hủy và giữ kết quả khi người dùng quay lại hồ sơ. Conflict chặn ghi đè; API đọc trip hiện chỉ có metadata nên chưa tải lại được toàn bộ profile. Lỗi/timeout có retry nhưng tạo mới chưa có bảo đảm idempotency từ server, không tự động retry POST khi mất mạng. Các trạng thái node chưa có progress API, UI chỉ hiển thị đang xử lý/thời gian chờ.

## Hỏi đáp địa điểm có nguồn (UC-03)

Theo D-26, tab **Trợ lý** mở thẳng ô hỏi đáp, không buộc chọn/tạo hội thoại trước. Nút **Hội thoại** mở lịch sử; **Mới** bắt đầu ngữ cảnh mới và chỉ tạo session khi gửi câu đầu. Cẩm nang, chi tiết POI và popup POI trong lịch trình/bản đồ cùng mở `NarrationConversation`, truyền POI/trip/session phù hợp. Theo D-27, nút **Hỏi AI** của lịch trình không mở màn này mà mở **Trợ lý hành trình** (mục dưới); route `TripAssistant` chỉ còn để mở lại phiên hỏi đáp cũ có gắn trip. Ô nhập cố định dưới, nội dung cuộn riêng; phạm vi hiện trong thẻ gọn có nút **Đổi**, ngôn ngữ/độ dài trong **Tùy chọn**. Mặc định theo câu hỏi Việt/Anh và ngắn. Đổi destination của phiên yêu cầu mở hội thoại mới; phiên lưu trữ chỉ đọc.

Câu hỏi tiếp nối dùng metadata/câu hỏi user trong đúng phiên để xác định chủ đề, không lấy câu trả lời cũ làm bằng chứng. So sánh tối đa ba POI, mơ hồ trả lựa chọn xác nhận. Nguồn thu gọn sau **Xem nguồn**, mở đoạn trích và URL đã kiểm; lịch trình chỉ đọc có nhãn **Lịch trình đã lưu**, không tạo URL giả. Stage lấy từ job API đang chạy, không mô phỏng. Thiếu bằng chứng, lỗi provider và lỗi generation/checker được phân biệt; lỗi mạng giữ câu hỏi và tiếp tục kiểm cùng job. Không có câu trả lời demo. Gợi ý gần tôi chỉ xin quyền sau giải thích/đồng ý và xử lý tọa độ trên thiết bị; từ chối vẫn chọn thủ công. Nút **Giới thiệu nhanh** trả văn bản ngắn; chưa có TTS. Xem [thiết kế RAG](rag.md#giao-diện-hỏi-đáp-địa-điểm).

## Trợ lý hành trình (D-27)

Nút **Hỏi AI** trên lịch trình và trên màn sửa lịch mở `TripCompanion`: một cuộc trò chuyện liên tục cho mỗi chuyến đi, chỉ đọc. Ô nhập cố định ở đáy, transcript cuộn riêng; `KeyboardAvoidingView` dùng `padding` trên cả iOS và Android nên bàn phím không che ô nhập. Khi trợ lý đang xử lý, khối trạng thái hiện tối đa 3 dòng (2 dòng khi màn hẹp hơn 360px), chữ 12px đạt WCAG AA (dòng hiện tại `mutedDark`, dòng trước `muted`, không làm mờ bằng opacity), gồm cả bước **Đang nén ngữ cảnh…**; xong thì thu thành dòng "Đã suy nghĩ n giây". Nút Gửi 44px chuyển thành nút **Dừng**; lượt bị dừng hiện "Đã dừng · Gửi lại". Rời màn hình không hủy lượt đang chạy; quay lại thì tiếp tục theo dõi. Thao tác ghi chỉ là chip điều hướng sang màn sửa lịch hoặc hỏi đáp địa điểm. Tab **Hội thoại** gắn nhãn "Trợ lý hành trình" / "Hỏi đáp địa điểm" theo `kind`. Chi tiết: [thiết kế](../superpowers/specs/2026-11-27-trip-companion-design.md#7-mobile).

## Tiêu chí hoàn thành UI

Mỗi UC đã nộp có một đường thao tác từ UI đến kết quả. Header hoặc màn hình chuyến đi luôn cho thấy địa điểm hiện tại; đổi địa điểm tạo hồ sơ chuyến đi mới thay vì trộn state cũ. Một case từ chối quyền vị trí vẫn hoàn thành được lập lịch và narration thủ công. Booking không có nút xác nhận ngầm; người dùng thấy giá và hành động trước khi approval được tạo. Màn hình reviewer cho thấy kết quả từng agent, không chỉ một nhãn tổng hợp. Khi mạng lỗi, thông báo nêu điều gì chưa xác minh và bước người dùng có thể làm tiếp.

