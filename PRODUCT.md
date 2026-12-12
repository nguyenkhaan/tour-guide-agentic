# Product

<!-- impeccable:product-schema 1 -->

## Platform

android

Ứng dụng Expo/React Native. Android là nền tảng demo và nghiệm thu chính. iOS và web (react-native-web) vẫn phải chạy được, nhưng mọi quyết định giao diện được kiểm trên Android trước. `app.json` hiện khoá `userInterfaceStyle: "light"`.

## Users

Du khách Việt Nam (tiếng Việt là chính, có tiếng Anh) đi theo nhóm 1–6 người, chuyến 1–5 ngày tới một điểm đến được hỗ trợ (hiện là Đà Lạt và Nha Trang). Họ dùng app trong hai bối cảnh:

- **Trước chuyến đi**, thường ở nhà, có thời gian: chọn điểm đến, khai nhu cầu, tạo và chỉnh lịch trình, xem các reviewer agent nhận xét, đặt chỗ giả lập.
- **Trong chuyến đi**, ngoài đường, một tay, có thể nắng gắt hoặc mạng yếu: xem lịch trình hôm nay, hỏi thuyết minh một địa điểm, nghe đọc thuyết minh, báo sự cố (mưa, đóng cửa, trễ giờ) và chọn phương án thay thế.

Giảng viên chấm đồ án là người xem phụ: họ cần thấy rõ tiến trình agent, nguồn trích dẫn, kết quả reviewer và trace mà không phải tìm.

## Product Purpose

"Lang Thang" (TGA, Tour Guide Agent) giúp một nhóm du khách lên kế hoạch và ứng phó trong chuyến đi bằng AI có kiểm chứng: thông tin có nguồn, lịch trình qua validator và ba reviewer, quyết định có giới hạn an toàn. Thành công là người dùng đi hết hành trình chính (chọn điểm đến → khai nhu cầu → lịch trình đã kiểm → thuyết minh có nguồn → xử lý sự cố → quản lý sở thích đã nhớ) mà không phải đoán dữ liệu nào là thật.

## Positioning

Ứng dụng du lịch thông thường trình bày gợi ý như sự thật. Lang Thang cho thấy **mỗi gợi ý được kiểm thế nào**: nguồn trích dẫn, nhãn `verified`/`unverified`, giá để `null` khi chưa xác minh, cảnh báo vùng hạn chế có nguồn, nhận xét của từng reviewer agent và trace của mỗi lần chạy. Sự minh bạch này là bản sắc sản phẩm, không phải chi tiết kỹ thuật cần giấu đi.

## Operating Context

- 5 tab sau đăng nhập: Khám phá, Hội thoại, Kế hoạch (tab trung tâm), Cẩm nang, Hồ sơ. Danh sách màn hình nằm trong `apps/mobile/App.tsx`.
- Agent chạy lâu (tạo lịch trình, thuyết minh, companion), nên màn hình phải hiển thị tiến trình theo bước, trạng thái chờ, lỗi provider và lỗi timeout một cách trung thực.
- Bản đồ dùng Leaflet/WebView với tile OSM hoặc CARTO Voyager (D-06). Thời tiết lấy từ Open-Meteo, routing từ openrouteservice.
- Có nhập bằng giọng nói (STT) cho ô hỏi đáp và đọc thuyết minh bằng TTS của hệ thống.
- Có hai ngôn ngữ giao diện VI/EN qua `src/config/uiLanguage.tsx`. Nội dung thuyết minh có thể khác ngôn ngữ giao diện.

## Capabilities and Constraints

- **Logic nghiệp vụ là cố định khi redesign.** Đợt làm lại giao diện chỉ đổi phần trình bày (theme, layout, component, copy hiển thị). Không đổi API, DTO, generated client, navigation params, hooks, state, validator hay luồng nghiệp vụ. Mọi năng lực mobile dùng đều phải đi qua FastAPI và generated client.
- **Không bịa dữ liệu.** Giá, giờ mở cửa, tuyến đường, cảnh báo, trích dẫn, số đo: khi thiếu thì hiển thị trạng thái `unverified`/`unavailable`, không thay bằng 0, chuỗi rỗng hay số ước đoán. Thiết kế giao diện phải có chỗ cho trạng thái này.
- **Booking chỉ là giả lập.** Bước xác nhận cuối cần approval ngắn hạn, dùng một lần, gắn với giá đang hiển thị. Không có thanh toán thật. Giao diện không được giả làm cổng thanh toán.
- **Không tự ý thêm tính năng.** Năng lực chưa có contract backend phải hiển thị nhãn Demo hoặc ẩn đi, không dùng mock để che việc thiếu backend.
- **Quyền riêng tư.** Vị trí chỉ dùng khi người dùng cho phép trong phiên. Memory nhạy cảm chỉ lưu khi người dùng đồng ý. Người dùng xem, sửa và xoá được memory.
- **Phụ thuộc.** Dùng dependency sẵn có (`lucide-react-native`, `@expo-google-fonts/be-vietnam-pro`, `expo-glass-effect`, `react-native-safe-area-context`). Thêm dependency mới cần lý do rõ và được nhóm đồng ý.
- **Thuật ngữ.** Trip, lịch trình (itinerary), POI, thuyết minh (narration), Cẩm nang (guide), Trợ lý chuyến đi, sự cố (incident), memory/ký ức sở thích, reviewer, trace, approval.

## Brand Commitments

- Tên sản phẩm: "Lang Thang" (`app.json`: "TGA - Lang Thang").
- Giọng điệu: sáng, thân thiện nhưng đáng tin. Câu chữ điềm tĩnh, rõ ràng, nói đúng điều đã biết và điều chưa biết. Không dùng giọng quảng cáo hay "influencer".
- Font giữ Be Vietnam Pro, vì dấu tiếng Việt cần hiển thị chuẩn.
- Tham chiếu hình ảnh bắt buộc: bộ kit Figma "travel applications (Community)", gọi tắt là kit Roamster (file `vww1NXIL6Hyj45fZtM8viP`, Page 1). Chỉ mượn ngôn ngữ thị giác (bảng màu, component, icon, layout, độ bo, bóng đổ). Không mượn nghiệp vụ, nội dung hay copy của kit (wardrobe, influencer, outfit rental, ví, điểm thưởng).

## Evidence on Hand

- Ảnh điểm đến và POI có nguồn được duyệt qua `VerifiedImage` và `useDestinationCovers`. Ảnh trong kit Figma chỉ để minh hoạ, không được đưa vào app.
- Dữ liệu thật: 2 điểm đến, 84 POI, 179 tài liệu tri thức, sổ nguồn 268 bản ghi (`docs/product/spec.md`).
- Không có testimonial, số người dùng, đánh giá sao, giá thật hay ưu đãi. Không được bịa ra các mục này, kể cả khi kit Figma có chỗ cho chúng ("4.5 ★", "1.2k roamsters active", "$199").

## Product Principles

1. **Thật trước, đẹp sau.** Mỗi con số và mỗi lời khẳng định trên màn hình phải truy được về nguồn hoặc mang nhãn chưa xác minh.
2. **Thấy agent đang làm gì.** Tiến trình, bước đang chạy, kết quả reviewer và lỗi luôn hiển thị, không ẩn sau một vòng xoay vô tận.
3. **Dùng được bằng một tay, ngoài trời.** Hành động chính nằm trong vùng ngón cái, chữ đủ tương phản dưới nắng, trạng thái lỗi mạng rõ ràng.
4. **Người dùng quyết định.** Phương án sự cố, booking, memory nhạy cảm và vị trí đều cần người dùng chọn hoặc đồng ý rõ ràng.
5. **Đổi giao diện không đổi hành vi.** Redesign giữ nguyên luồng, dữ liệu và kết quả nghiệp vụ.

## Accessibility & Inclusion

- Vùng chạm tối thiểu 48×48 dp (theo Android, khớp `tokens.size.touchTarget`).
- Chữ cần đọc được đạt tương phản WCAG AA 4.5:1. Chữ lớn (≥18.66px đậm hoặc ≥24px thường) đạt 3:1.
- Hỗ trợ cỡ chữ hệ thống: không khoá `allowFontScaling`, layout không vỡ ở font scale 1.3.
- Tôn trọng tuỳ chọn giảm chuyển động của hệ thống.
- Mọi nút chỉ có icon phải có `accessibilityLabel` song ngữ theo ngôn ngữ giao diện.
