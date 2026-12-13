---
name: Lang Thang
description: Trợ lý du lịch có kiểm chứng cho Đà Lạt và Nha Trang — sáng, thoáng, đáng tin.
colors:
  sky-ground: "#F8FAFC"
  card: "#FFFFFF"
  mist: "#F1F5F9"
  mist-track: "#E2E8F0"
  ink: "#0F172A"
  ink-soft: "#1E293B"
  slate: "#475569"
  slate-muted: "#64748B"
  slate-faint: "#94A3B8"
  roam-blue: "#2563EB"
  roam-blue-bright: "#3B82F6"
  roam-blue-light: "#60A5FA"
  roam-blue-deep: "#1D4ED8"
  roam-blue-wash: "#EFF6FF"
  roam-blue-tint: "#DBEAFE"
  lagoon: "#0284C7"
  lagoon-wash: "#E0F2FE"
  lagoon-ink: "#0369A1"
  verified-green: "#15803D"
  verified-wash: "#DCFCE7"
  caution-amber: "#B45309"
  caution-wash: "#FEF3C7"
  alert-red: "#B91C1C"
  alert-wash: "#FEE2E2"
  alert-bright: "#EF4444"
  photo-scrim: "rgba(15,23,42,0.72)"
  glass-fill: "rgba(255,255,255,0.15)"
  glass-edge: "rgba(255,255,255,0.20)"
typography:
  splash:
    fontFamily: "BeVietnamPro_800ExtraBold"
    fontSize: "44px"
    fontWeight: 800
    lineHeight: "48px"
    letterSpacing: "-1.2px"
  hero:
    fontFamily: "BeVietnamPro_800ExtraBold"
    fontSize: "36px"
    fontWeight: 800
    lineHeight: "44px"
    letterSpacing: "-0.9px"
  display:
    fontFamily: "BeVietnamPro_800ExtraBold"
    fontSize: "30px"
    fontWeight: 800
    lineHeight: "38px"
    letterSpacing: "-0.75px"
  headline:
    fontFamily: "BeVietnamPro_700Bold"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: "32px"
    letterSpacing: "-0.4px"
  title:
    fontFamily: "BeVietnamPro_700Bold"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: "28px"
  subtitle:
    fontFamily: "BeVietnamPro_700Bold"
    fontSize: "16px"
    fontWeight: 700
    lineHeight: "24px"
  body:
    fontFamily: "BeVietnamPro_400Regular"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: "22px"
  body-strong:
    fontFamily: "BeVietnamPro_600SemiBold"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: "22px"
  reading:
    fontFamily: "BeVietnamPro_400Regular"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: "30px"
  meta:
    fontFamily: "BeVietnamPro_500Medium"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: "18px"
  supporting:
    fontFamily: "BeVietnamPro_500Medium"
    fontSize: "14px"
    fontWeight: 500
    lineHeight: "20px"
  caption:
    fontFamily: "BeVietnamPro_500Medium"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: "16px"
  overline:
    fontFamily: "BeVietnamPro_700Bold"
    fontSize: "11px"
    fontWeight: 700
    lineHeight: "16px"
    letterSpacing: "0.8px"
  button:
    fontFamily: "BeVietnamPro_700Bold"
    fontSize: "16px"
    fontWeight: 700
    lineHeight: "24px"
  mono:
    fontFamily: "JetBrainsMono_500Medium"
    fontSize: "11px"
    fontWeight: 500
    lineHeight: "16px"
rounded:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "20px"
  xl: "24px"
  sheet: "32px"
  hero: "40px"
  pill: "9999px"
spacing:
  xxs: "2px"
  xs: "4px"
  sm: "8px"
  ms: "12px"
  md: "16px"
  ml: "20px"
  lg: "24px"
  xl: "32px"
  xxl: "40px"
components:
  button-primary:
    backgroundColor: "{colors.roam-blue}"
    textColor: "{colors.card}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    padding: "16px 24px"
    height: "56px"
  button-primary-pressed:
    backgroundColor: "{colors.roam-blue-deep}"
  button-primary-disabled:
    backgroundColor: "{colors.mist-track}"
    textColor: "{colors.slate}"
  button-tonal:
    backgroundColor: "{colors.roam-blue-wash}"
    textColor: "{colors.roam-blue}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    padding: "14px 20px"
    height: "52px"
  button-outline:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink-soft}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    padding: "14px 20px"
    height: "52px"
  button-danger:
    backgroundColor: "{colors.alert-red}"
    textColor: "{colors.card}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    height: "56px"
  icon-button:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink-soft}"
    rounded: "{rounded.pill}"
    size: "48px"
  fab:
    backgroundColor: "{colors.roam-blue}"
    textColor: "{colors.card}"
    rounded: "{rounded.pill}"
    size: "64px"
  search-field:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.pill}"
    padding: "0 20px"
    height: "52px"
  text-field:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "14px 16px"
    height: "52px"
  chip:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink-soft}"
    typography: "{typography.supporting}"
    rounded: "{rounded.pill}"
    padding: "10px 16px"
    height: "40px"
  chip-selected:
    backgroundColor: "{colors.roam-blue}"
    textColor: "{colors.card}"
  status-pill:
    backgroundColor: "{colors.roam-blue}"
    textColor: "{colors.card}"
    typography: "{typography.overline}"
    rounded: "{rounded.pill}"
    padding: "6px 14px"
  segmented-track:
    backgroundColor: "{colors.mist-track}"
    rounded: "{rounded.md}"
    padding: "6px"
  segmented-active:
    backgroundColor: "{colors.roam-blue}"
    textColor: "{colors.card}"
    typography: "{typography.subtitle}"
    rounded: "{rounded.sm}"
  card:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.xl}"
    padding: "16px"
  card-section:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.sheet}"
    padding: "20px"
  hero-card:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.card}"
    rounded: "{rounded.hero}"
    padding: "28px"
  option-row:
    backgroundColor: "{colors.sky-ground}"
    textColor: "{colors.ink-soft}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.md}"
    padding: "16px"
    height: "56px"
  option-row-selected:
    backgroundColor: "{colors.lagoon-wash}"
    textColor: "{colors.lagoon-ink}"
  info-tile:
    backgroundColor: "{colors.sky-ground}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "14px"
  icon-tile:
    backgroundColor: "{colors.roam-blue-wash}"
    textColor: "{colors.roam-blue}"
    rounded: "{rounded.sm}"
    size: "44px"
  list-row:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink-soft}"
    typography: "{typography.subtitle}"
    rounded: "{rounded.lg}"
    padding: "14px 16px"
    height: "64px"
  bottom-nav:
    backgroundColor: "{colors.card}"
    textColor: "{colors.slate-muted}"
    typography: "{typography.caption}"
    rounded: "{rounded.hero}"
    height: "72px"
  bottom-nav-active:
    textColor: "{colors.roam-blue}"
  bottom-sheet:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.sheet}"
    padding: "24px"
  badge-verified:
    backgroundColor: "{colors.verified-wash}"
    textColor: "{colors.verified-green}"
    typography: "{typography.overline}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  badge-unverified:
    backgroundColor: "{colors.caution-wash}"
    textColor: "{colors.caution-amber}"
    typography: "{typography.overline}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  badge-alert:
    backgroundColor: "{colors.alert-wash}"
    textColor: "{colors.alert-red}"
    typography: "{typography.overline}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
---

<!-- Mockup duyệt: docs/design/ui-redesign/index.html. TARGET SYSTEM: viết trước khi triển khai, trích từ kit Figma "travel applications (Community)" (file vww1NXIL6Hyj45fZtM8viP, Page 1) và điều chỉnh theo PRODUCT.md. Token ở frontmatter là đích để thay `apps/mobile/src/theme/tokens.ts`. Sau khi redesign xong, chạy /impeccable document để đối chiếu với code đã ship và sinh .impeccable/design.json. -->

# Design System: Lang Thang

## Overview

**Creative North Star: "Bầu trời sau cơn mưa"**

Hình ảnh gốc là bầu trời cao nguyên vừa tạnh mưa: nền xám xanh rất nhạt, các khối trắng nổi nhẹ như mây, và một màu xanh dương sáng duy nhất dẫn đường. Hệ thống mượn trọn ngôn ngữ thị giác của kit Roamster: nền `sky-ground`, card trắng bo lớn, bóng đổ ánh xanh, ảnh lớn có lớp phủ tối ở đáy, chip dạng viên thuốc, thanh điều hướng nổi bo tròn và nút hành động trung tâm hình tròn. Nghiệp vụ, nội dung và giọng điệu thì bỏ hết. Kit nói như influencer; Lang Thang nói như một hướng dẫn viên cẩn thận.

Màu xanh dương có một nhiệm vụ duy nhất: chỉ ra hành động tiếp theo và trạng thái đang chọn. Các trạng thái kiểm chứng (đã xác minh, chưa xác minh, cảnh báo) có màu ngữ nghĩa riêng và không bao giờ mượn màu xanh dương, để người dùng không nhầm "đang chọn" với "đã kiểm". Ảnh thật của điểm đến là chất liệu trang trí chính. Gradient, kính mờ và ô icon chỉ là phần phụ trợ, không được thay chỗ cho nội dung.

Đây là màn hình để thao tác (chế độ Operate). Tham vọng nằm ở sự chính xác: thứ bậc nội dung rõ, nhịp khoảng cách đều, trạng thái đầy đủ. Không dùng hiệu ứng để gây ấn tượng.

**Key Characteristics:**
- Nền `sky-ground` (#F8FAFC); card trắng bo 24px; section lớn bo 32px; hero ảnh bo 40px.
- Một accent xanh dương (`roam-blue` #2563EB) cho hành động. `lagoon` (#0284C7) chỉ dùng cho lựa chọn trong form.
- Bóng đổ ánh xanh, khuếch tán rộng, không có viền tối.
- Thanh tab nổi bo 40px cách mép 16–24px; nút "Kế hoạch" ở giữa là nút tròn xanh nổi lên.
- Ảnh điểm đến thật, có scrim tối ở đáy để chữ trắng đọc được.

## Colors

Palette tiết chế: nền slate ánh xanh, một màu xanh dương hành động, một màu xanh hồ cho lựa chọn trong form, và ba màu ngữ nghĩa cho trạng thái kiểm chứng.

### Primary
- **Roam Blue** (#2563EB): nền nút chính, chữ link, icon và nhãn tab đang chọn, viền ô đang focus. Trên nền trắng đạt 5.17:1.
- **Roam Blue Bright** (#3B82F6) và **Roam Blue Light** (#60A5FA): chỉ là hai điểm dừng của gradient trang trí (banner nổi bật, FAB, vòng avatar). Không dùng làm nền cho chữ nhỏ (#3B82F6 với chữ trắng chỉ đạt 3.68:1).
- **Roam Blue Deep** (#1D4ED8): trạng thái nhấn (pressed) của nút chính; chữ trên nền `roam-blue-tint`.
- **Blue Wash** (#EFF6FF) và **Blue Tint** (#DBEAFE): nền của ô icon, nút tonal, chip phụ, bong bóng chat của người dùng.

### Secondary
- **Lagoon** (#0284C7), **Lagoon Wash** (#E0F2FE), **Lagoon Ink** (#0369A1): trạng thái chọn trong form: option row đang chọn, radio, thanh trượt, stepper. Mượn từ màn "Tailor Your Trip" của kit. Không dùng cho nút hành động.

### Neutral
- **Sky Ground** (#F8FAFC): nền mọi màn hình.
- **Card** (#FFFFFF): card, sheet, thanh tab, ô nhập.
- **Mist** (#F1F5F9) và **Mist Track** (#E2E8F0): đường kẻ, viền 1px, rãnh segmented control và progress, skeleton.
- **Ink** (#0F172A): tiêu đề màn hình. **Ink Soft** (#1E293B): tiêu đề card, chữ thân chính.
- **Slate** (#475569): chữ phụ trên nền `mist`. **Slate Muted** (#64748B): chữ phụ, nhãn tab chưa chọn, placeholder (4.55:1 trên `sky-ground`).
- **Slate Faint** (#94A3B8): chỉ dùng cho icon trang trí, dấu chấm phân cách và viền. **Không dùng cho chữ cần đọc** (2.56:1).

### Semantic (trạng thái kiểm chứng và an toàn)
- **Verified** (#15803D trên #DCFCE7): đã xác minh, đang mở cửa, reviewer chấp thuận, booking đã xác nhận.
- **Caution** (#B45309 trên #FEF3C7): chưa xác minh, giá `null`, dữ liệu cũ, reviewer có lưu ý, thời tiết xấu.
- **Alert** (#B91C1C trên #FEE2E2, điểm nhấn #EF4444): vùng hạn chế hoặc nguy hiểm, sự cố, lỗi, hành động xoá.

### Named Rules
**The One Blue Rule.** Mỗi màn hình chỉ có một nút `roam-blue` đặc. Các hành động khác dùng tonal, outline hoặc dạng chữ.

**The Honest Color Rule.** Trạng thái kiểm chứng luôn đi kèm chữ (ví dụ "Chưa xác minh"), không bao giờ chỉ dựa vào màu. Màu xanh dương không bao giờ có nghĩa là "đã kiểm".

## Typography

**Font chữ:** Be Vietnam Pro (dự phòng: font hệ thống sans-serif) cho mọi vai trò. Kit gốc dùng Inter; Be Vietnam Pro được giữ lại vì vẽ dấu tiếng Việt chuẩn hơn, còn thang cỡ, độ đậm và letter-spacing lấy theo kit.
**Font mono:** JetBrains Mono, chỉ cho mã kỹ thuật trong trace (run id, thời lượng).

### Hierarchy
- **Splash** (800, 44/48, −1.2px, in hoa): chỉ dùng cho màn Splash của Onboarding.
- **Hero** (800, 36/44, −0.9px): một câu chào trên màn hình mở đầu hoặc tên điểm đến trên ảnh lớn.
- **Display** (800, 30/38, −0.75px): tiêu đề màn hình cấp tab (ví dụ "Chuyến đi của tôi").
- **Headline** (700, 24/32, −0.4px): tiêu đề màn hình con, tên POI trong trang chi tiết.
- **Title** (700, 20/28): tiêu đề section ("Lịch trình hôm nay", "Đã qua").
- **Subtitle** (700, 16/24): tiêu đề card, tên POI trong danh sách.
- **Body** (400, 15/22) và **Body Strong** (600, 15/22): đoạn thuyết minh, mô tả, câu trả lời của trợ lý. Mỗi dòng tối đa khoảng 65 ký tự.
- **Reading** (400, 18/30): văn bản thuyết minh ở màn đọc & nghe.
- **Meta** (500, 13/18): mô tả ngắn trong card, nội dung banner, lưu ý reviewer.
- **Supporting** (500, 14/20): dòng phụ dưới tiêu đề, chip.
- **Caption** (500, 12/16): ngày giờ, khoảng cách, nhãn tab.
- **Overline** (700, 11/16, +0.8px, IN HOA): nhãn nhóm trong card ("AI ĐI CÙNG BẠN?"), status pill. Kit dùng 10px; ở đây nâng lên 11px để dấu tiếng Việt không dính nhau.

### Named Rules
**The Scale Lock Rule.** Cỡ chữ chỉ lấy từ `tokens.type`; mỗi màn hình không tự đặt cỡ riêng. Text không khoá `allowFontScaling`.

## Layout

- **Lề màn hình:** 24px (`lg`) cho nội dung thường; 16px khi card hero cần rộng hơn. Card bên trong section dùng padding 16–20px.
- **Nhịp dọc:** 24px giữa các section; 16px giữa các card trong một list; 8–12px giữa tiêu đề và nội dung.
- **Header tab:** Display + dòng phụ bên trái; cụm icon tròn 40–48px bên phải (thông báo, avatar có vòng `roam-blue` 2px).
- **Carousel ngang:** card ảnh rộng khoảng 72% màn hình, hé card kế tiếp để báo hiệu cuộn được (màn Home của kit).
- **Vùng ngón cái:** CTA chính dính đáy, nằm trên thanh tab, có khoảng an toàn bottom inset. Khoảng trống cuối nội dung bằng chiều cao thanh tab cộng 24px.
- **Thanh tab nổi:** cách mép trái/phải 16px, cách đáy safe-area 12px, cao 72px.

## Elevation & Depth

Độ nổi được tạo bằng bóng ánh xanh khuếch tán rộng trên nền `sky-ground`, cộng viền 1px `mist` cho card trắng. Không dùng bóng xám đậm hay viền đen.

**Shadow Vocabulary** (React Native `boxShadow`; khi chạy kiến trúc cũ thì thay bằng `elevation`):
- **card-float** `0 10px 25px -5px rgba(59,130,246,0.15)`: card trong list, list row, section card.
- **hero-drop** `0 25px 50px -12px rgba(15,23,42,0.25)`: card ảnh lớn (chuyến đi đang diễn ra, card điểm đến).
- **nav-lift** `0 -10px 40px -10px rgba(15,23,42,0.10)`: thanh tab nổi.
- **cta-glow** `0 10px 20px -8px rgba(37,99,235,0.45)`: nút chính và FAB.
- **hairline** `0 1px 2px rgba(15,23,42,0.05)`: icon-button trắng.

### Named Rules
**The Sky Shadow Rule.** Bóng của phần tử trên nền sáng luôn ánh xanh (`#3B82F6` hoặc `#2563EB`). Chỉ card ảnh tối mới dùng bóng ink.

## Shapes

- Bo góc theo kích thước: chip, pill, icon-button, FAB dùng 9999px. Nút và ô nhập 16px. Info tile 20px. Card 24px. Section và sheet 32px. Card ảnh hero 40px. Thumbnail ảnh trong list 16px. Ô icon 12px.
- Ảnh luôn được cắt theo bo của khung chứa. Card ảnh có scrim từ trong suốt đến `photo-scrim` ở 50% chiều cao phía dưới.
- Lớp kính trên ảnh: nền `glass-fill`, viền 1px `glass-edge`, bo 24px; dùng `expo-glass-effect` khi có hỗ trợ, nếu không thì giữ màu trong suốt.

## Components

### Buttons
Chắc tay và rõ ràng: cao 56px, bo 16px, chữ Button 16/700, có icon mũi tên phải tuỳ chọn.
- **Primary:** nền `roam-blue`, chữ trắng, bóng `cta-glow`. Nhấn: `roam-blue-deep` và scale 0.98. Tắt: nền `mist-track`, chữ `slate` (6.9:1), không bóng. Đang tải: spinner trắng thay icon, giữ nguyên nhãn.
- **Tonal:** nền `roam-blue-wash`, chữ `roam-blue`, cao 52px. Dùng cho hành động phụ.
- **Outline:** nền trắng, viền 1px `mist-track`, chữ `ink-soft`.
- **Danger:** nền `alert-red`. Chỉ dùng trong hộp thoại xác nhận xoá.
- **Icon button:** tròn, 48px vùng chạm (khung trắng 40px hiển thị), viền 1px `mist`, bóng `hairline`.
- **FAB:** tròn 64px, gradient `roam-blue-light` → `roam-blue-bright` (icon trắng, không có chữ nên không áp quy tắc tương phản chữ), bóng `cta-glow`. Mỗi màn hình tối đa một FAB.

### Chips & Pills
- **Filter chip:** viên thuốc cao 40px, nền trắng, viền 1px `mist-track`, icon 16px kèm nhãn Supporting. Đang chọn: nền `roam-blue`, chữ trắng.
- **Status pill:** viên thuốc, Overline in hoa (ví dụ "ĐANG DIỄN RA" trên ảnh hero).
- **Verification badge:** `badge-verified`, `badge-unverified`, `badge-alert`. Luôn có icon 12px (ShieldCheck, CircleHelp, ShieldAlert) kèm chữ.

### Inputs
- **Search field:** viên thuốc trắng cao 52px, icon kính lúp `slate-muted` 20px, placeholder `slate-muted`, bóng `card-float`.
- **Text field:** bo 16px, viền 1px `mist-track`. Focus: viền 2px `roam-blue`. Lỗi: viền `alert-red` kèm dòng lỗi Caption màu `alert-red` bên dưới.
- **Option row** (chọn một trong nhiều): nền `sky-ground`, bo 16px, cao 56px, radio 20px bên phải. Đang chọn: nền `lagoon-wash`, viền 1.5px `lagoon`, chữ `lagoon-ink`, radio đặc `lagoon`.
- **Segmented control:** rãnh `mist-track` (50% alpha), padding 6px, bo 16px. Mục đang chọn: nền `roam-blue`, bo 12px, chữ trắng 16/700. Mục chưa chọn: chữ `slate-muted` 16/600.
- **Slider và stepper:** rãnh `mist-track` cao 6px, phần đã chọn và núm 20px màu `lagoon`. Nhãn hai đầu dùng Overline `slate-muted`.

### Cards
- **Section card:** trắng, bo 32px, padding 20px, bóng `card-float`. Đầu card có nhãn nhóm Overline kèm icon 14px.
- **List row card** (chuyến đi, POI, phiên hội thoại): trắng, bo 24px, padding 16px, thumbnail 72–80px bo 16px bên trái, tiêu đề Subtitle, meta Caption, chevron 16px `slate-faint` bên phải.
- **Hero photo card:** bo 40px, ảnh thật, scrim, status pill ở trên, tiêu đề Display trắng, lớp kính thông tin và CTA ở dưới. Dùng cho chuyến đi đang diễn ra và điểm đến nổi bật.
- **Info tile:** nền `sky-ground`, bo 20px, nhãn Overline cộng giá trị Subtitle. Xếp lưới 3 cột (ví dụ thời tiết, khoảng cách, giá). Giá chưa xác minh hiển thị "Chưa xác minh" màu `caution-amber`, không ghi số.
- **Stat strip:** card trắng chia 3 cột bằng vạch 1px `mist`, số Title màu `roam-blue`, nhãn Overline `slate-muted`.

### Navigation
- **Bottom nav nổi:** trắng, bo 40px, cao 72px, bóng `nav-lift`, 5 mục (Khám phá, Hội thoại, Kế hoạch, Cẩm nang, Hồ sơ). Mục thường: icon nét 23px cộng nhãn 10.5/700 in hoa (như kit Figma), màu `slate-muted`. Đang chọn: icon đặc trắng trong vòng tròn 40px `roam-blue`, nhãn `roam-blue`. "Kế hoạch" ở giữa là nút tròn 56px gradient nổi lên 20px trên mép thanh.
- **Top bar màn con:** nút back tròn (icon-button) bên trái, tiêu đề Subtitle căn giữa, hành động phụ tròn bên phải. Phải hỗ trợ cả System Back của Android.
- **Bottom sheet** (chi tiết POI trên bản đồ, tuỳ chọn): trắng, bo trên 32px, thanh kéo 40×4px `mist-track`.

### Feedback & progress
- **Agent progress:** danh sách bước theo timeline dọc: chấm 12px, đường nối 2px `mist-track`. Bước xong dùng `verified-green` kèm dấu check; bước đang chạy dùng `roam-blue` có nhịp thở; bước lỗi dùng `alert-red`.
- **Empty / error state:** ô icon 56px, Title, dòng Supporting, một nút tonal. Lỗi provider hoặc timeout nói rõ nguyên nhân, không gộp thành "đã có lỗi".
- **Snackbar** cho phản hồi tạm thời; **dialog** chỉ dùng cho quyết định phải chặn luồng (xoá memory, xác nhận booking).

## Do's and Don'ts

### Do:
- **Do** dùng nền `sky-ground` (#F8FAFC) cho mọi màn hình và card trắng bo 24px có bóng `card-float`.
- **Do** chỉ dùng một nút `roam-blue` đặc trên mỗi màn hình và đặt nó trong vùng ngón cái.
- **Do** đi kèm chữ với mọi badge kiểm chứng ("Đã xác minh", "Chưa xác minh", "Vùng hạn chế").
- **Do** dùng ảnh điểm đến và POI đã duyệt nguồn (qua `VerifiedImage`). Khi chưa có ảnh, dùng nền `mist` kèm icon, không dùng ảnh minh hoạ chung chung.
- **Do** dùng icon Material Symbols Rounded (cùng họ với kit Figma): dạng đặc cho ô icon và trạng thái đang chọn, dạng nét cho tab chưa chọn; cỡ 16/20/24; giữ từ vựng ngữ nghĩa của `src/theme/icons.ts`. Triển khai qua `@expo/vector-icons` (MaterialIcons) sau khi nhóm duyệt dependency; nếu không duyệt, giữ `lucide-react-native`.
- **Do** giữ vùng chạm ≥48dp và chữ cần đọc ≥4.5:1.

### Don't:
- **Don't** đặt chữ trắng cỡ nhỏ trên `roam-blue-bright` (#3B82F6) hoặc `roam-blue-light` (#60A5FA): không đạt tương phản.
- **Don't** dùng `slate-faint` (#94A3B8) cho chữ cần đọc.
- **Don't** mang copy, nghiệp vụ hay số liệu giả của kit vào app (sao đánh giá, "1.2k roamsters active", giá $, wardrobe, influencer, điểm thưởng).
- **Don't** dùng màu xanh dương để biểu thị "đã xác minh" hay "an toàn".
- **Don't** dùng gradient chữ (`background-clip: text`) như tiêu đề của kit: không chạy ổn trên Android và làm giảm độ đọc.
- **Don't** đặt nhiều FAB trên một màn hình hoặc dùng FAB cho hành động phụ.
- **Don't** viết in hoa cả câu dài tiếng Việt. In hoa chỉ dành cho Overline, nhãn tab và tiêu đề Onboarding ngắn (≤4 từ).
- **Don't** dùng viền màu một bên (border-left) để báo mức độ; dùng nền tint của màu ngữ nghĩa kèm icon và chữ.
