# Kế hoạch triển khai Redesign UI Mobile (Lang Thang)

> **Quy tắc thực thi bắt buộc:**
> - Thực hiện **tuần tự từng Task**, hoàn tất đủ tiêu chí kiểm thử + đối chiếu giao diện của bảng HTML hiện tại trước khi sang Task tiếp theo.
> - **Checklist & Commit:** Làm xong từng mục/task thì đánh dấu `[x]` trực tiếp vào file kế hoạch này và **commit ngay dưới tên git của người dùng (tuyệt đối KHÔNG thêm `Co-Authored-By` hay đồng tác giả)**.
> - **Mục tiêu tối thượng:**
>   1. **UI thay đổi 100%, khớp tuyệt đối với bộ thiết kế redesign** (`DESIGN.md`, `docs/design/ui-redesign/01-auth.html`–`09-kit.html`, `assets/ds.css`).
>   2. **Logic ứng dụng giữ nguyên 100%:** Không thay đổi API, DTO, generated client (`src/api/generated/schema.ts`), hooks, state nghiệp vụ, validator, approval gate, OCC, quyền vị trí/memory hay route/params hiện có (ngoại lệ duy nhất được duyệt: bổ sung flow Onboarding `Welcome` trong `AuthNavigator`).

---

## 1. Tài liệu nguồn & Thứ tự ưu tiên

Khi thiết kế mockup và tài liệu đặc tả/contract có điểm khác nhau, áp dụng đúng thứ tự nguồn sự thật trong `AGENTS.md`:
1. `docs/requirement.md` (chỉ đọc)
2. `docs/product/decisions.md` (D-01…D-19) & `PRODUCT.md`
3. `docs/product/spec.md`, `docs/design/contracts.md`, `docs/design/interface.md`, `apps/mobile/AGENTS.md`
4. `DESIGN.md` & bộ mockup `docs/design/ui-redesign/index.html`, `01-auth.html`–`09-kit.html`, `assets/ds.css`, `assets/board.js`

**Nền tảng nghiệm thu chính:** Android (Expo 58, React Native 0.88.1, TypeScript, Bun 1.3.14, React Navigation, Jest, Playwright Web). Vẫn smoke-test trên Web/iOS.

---

## 2. Cổng quyết định trước khi code & Đối soát mâu thuẫn Mockup vs Logic thực tế

### 2.1. Ba quyết định kỹ thuật đã chốt trước Task 1

| Mã | Vấn đề | Quyết định đã chốt | Ghi chú triển khai |
|---|---|---|---|
| **D-UI-1** | **Bộ icon Material** | **ĐÃ CHỐT (A):** Dùng `@expo/vector-icons` (`^15.1.1`, đã cài sẵn trong `apps/mobile/package.json` & `bun.lock`). | Dùng `MaterialIcons` / bộ icon tương ứng trong `src/theme/icons.ts` để khớp hình dạng kit Figma/HTML. |
| **D-UI-2** | **Onboarding (`Welcome`) & ảnh đóng gói** | **ĐÃ CHỐT:** Thêm route `Welcome` (`OB-01..04`) làm `initialRouteName` của `AuthNavigator` (không persistence, không gọi API, luôn có nút bỏ qua/đăng nhập). | Tái sử dụng đúng các ảnh từ file HTML redesign `01-auth.html` theo yêu cầu người dùng. |
| **D-UI-3** | **Gradient (FAB, banner, card danh tính)** | **ĐÃ CHỐT:** Dùng `experimental_backgroundImage` của RN 0.88 (không thêm dependency), fallback màu đặc `#2563EB`. | Verify hiển thị trên Android ở Task 1. |

### 2.2. Bảng đối soát mâu thuẫn giữa HTML Mockup và Logic/API thực tế (BẮT BUỘC GIỮ LOGIC ĐÚNG)

Mọi mục dưới đây đã được đối chiếu trực tiếp giữa HTML redesign và code `apps/mobile/src/`. Khi triển khai, **tuyệt đối không xóa logic thật hoặc bịa dữ liệu để giống ảnh tĩnh**:

| Khung | Điểm khác biệt trong HTML Mockup | Thực tế trong Code / API Contract | Cách xử lý chuẩn |
|---|---|---|---|
| **AUTH-01** | Không hiện tài khoản demo; có nút mắt xem/ẩn mật khẩu; nhãn `Email`/`Mật khẩu` hiện rõ. | `LoginView.tsx` đang hardcode `"Tài khoản Demo: ..."` (vi phạm rule secrets/credentials trong `AGENTS.md`), chưa có toggle ẩn/hiện mật khẩu. | **Xóa** dòng tài khoản demo hardcoded; thêm toggle ẩn/hiện mật khẩu (chỉ là UI state `secureTextEntry`); giữ nguyên validation & error mapping. |
| **AUTH-02** | Có nút Back tròn góc trên trái; link `"Điều khoản"` / `"Chính sách riêng tư"`. | `RegisterScreen` truyền `onBack` nhưng `AuthScreen` đang bỏ qua không truyền xuống `RegisterView`. Chưa có màn hình legal riêng. | Nối `onBack` từ `AuthScreen` → `RegisterView`; giữ `terms-checkbox` + logic chặn submit khi chưa tick. |
| **AUTH-03..05** | Step 1 không vẽ đồng hồ đếm ngược 60s; nút `"Xác minh"` bị disable cứng khi `< 6` số; Step 2 có `"Quay lại nhập mã"`. | `PasswordResetScreen` có countdown 60s (`00:XX`), cho phép bấm `"Xác minh"` để hiện lỗi `"Nhập đầy đủ 6 chữ số."`, chưa chặn Android hardware `BackHandler` giữa các bước. | Giữ countdown 60s; kiểm tra unit test trước khi disable nút `"Xác minh"`; bổ sung `BackHandler` lùi bước `2 → 1 → 0` thay vì thoát thẳng về Login. |
| **EXP-01** | Quick actions đổi `Kế hoạch` → `Báo sự cố`; thêm carousel `"Món nên thử ở Đà Lạt"`; hero có `"Ngày 2/3"` + `"Mây rải rác · Open-Meteo"`; 401 có `"Đăng nhập lại"`. | `HomeScreen` đang có `Kế hoạch`/`Cẩm nang`/`Sở thích`/`Trợ lý`; chưa có food carousel; `useTodayWeather` chỉ lấy nhiệt độ; 401 đang gọi `retry()` thay vì `logout()`. | Chỉ bật nút `Báo sự cố` khi có `priorityTrip` có itinerary (nếu chưa có thì dẫn tới `PlansList` hoặc ẩn/disable hợp lý); food carousel chỉ đọc POI nhà hàng thật từ `getDestinationPois` (giờ thiếu → `"Chưa xác minh"`); không bịa text `"Mây rải rác"`; sửa 401 gọi `logout()`. |
| **EXP-04** | Card điểm đến hiện `"27 địa điểm"`, `"15 nơi ở"`, mô tả thành phố; stepper 5 bước; có nút Back trên header. | `DestinationSummary` API **không trả** số POI/nơi ở hay mô tả; `CatalogEntry` trong `App.tsx` chưa truyền `onBack`. | **Không hardcode** số POI/nơi ở hay rẽ nhánh theo tên thành phố; chỉ hiển thị số liệu nếu tính được từ catalog đã tải, nếu không thì ẩn pill. Truyền `onBack` từ `CatalogEntry` khi `canGoBack()`. |
| **PLAN-01/02** | Header chọn nhiều không vẽ nút `"Xóa"`; chỉ hero card vẽ `more_horiz`. | `PlansListScreen` có `plans-bulk-delete-btn` trên thanh chọn nhiều và nút đổi tên inline (`plan-title-edit-btn-*`) trên mọi card. | Giữ nút `"Xóa"` trong thanh chọn nhiều và giữ chức năng đổi tên inline trên mọi card kế hoạch. |
| **PLAN-03** | Phương tiện rút còn 2 nút (`Đi bộ` / `Ô tô / xe máy`); **thiếu ô nhập tuổi trẻ em** (`Trẻ em: 1` ghi `"Dưới 12 tuổi"`). | `tripRequest.ts` có **4 phương tiện** (`motorbike`, `car`, `bus`, `walking`, cho phép bỏ chọn); `TripBasicScreen` yêu cầu nhập tuổi từng trẻ em (`0..17`, `MAX_CHILD_AGE = 17`) để mở khóa submit. | **Bắt buộc giữ đủ 4 tùy chọn phương tiện** (dạng chip/segmented 2×2) và **giữ đủ ô nhập tuổi trẻ em `0..17`** khi `children > 0`. Lịch chọn khoảng ngày phải giữ nguyên định dạng `DD/MM/YYYY` và validation 1–5 ngày. |
| **PLAN-04** | Card POI gợi ý có ảnh, giá (`10.000đ`), giờ mở cửa; hiện đồng thời câu hỏi bắt buộc và gợi ý POI. | `TripSuggestion` DTO **chỉ có `{ poi_id, name, reason, source_url }`**. `useTripSuggestions` chỉ fetch khi `route === "plan"` (sau khi xong câu hỏi bắt buộc). | **Giữ nguyên `reason` và link `source_url`**; chỉ hiện ảnh/giá/giờ nếu join từ `getDestinationPois` (thiếu → `"Chưa xác minh"`). Giữ nguyên gating `ready && !dirty`. |
| **PLAN-06/07** | **CẢNH BÁO COPY SAI:** Banner PLAN-06 ghi *"Bạn có thể rời màn hình; kế hoạch vẫn tiếp tục chạy."* Thiếu `generating-round-badge` và đồng hồ đếm thời gian chờ. | `PlanGeneratingScreen.tsx` gọi `abandonRun()` (`cancelItineraryRun`) ngay khi unmount/rời màn hình! | **Sửa copy banner trung thực** (cảnh báo rời màn hình sẽ hủy quá trình tạo, không được nói dối là chạy ngầm). Giữ `generating-round-badge`, `generating-waiting-message` và elapsed timer; giữ timeline khi vào trạng thái lỗi (PLAN-07). |
| **ITI-01/01b/02** | Tên ngày dạng thơ (`"Thác, dinh thự..."`), text reviewer viết tự do, không vẽ Cost chip, thiếu 3 quick actions (`Hỏi đáp có nguồn`, `Sửa hồ sơ`, `Tối ưu lại lịch`) & `Xóa kế hoạch`, vẽ `"Mưa 14:00–17:00"` / `"Bây giờ"`. | Backend không có theme ngày hay khung giờ mưa theo giờ; `ReviewSummary`/`ViolationBanner` bắt buộc map qua `violationCopy.ts` (không render raw untrusted text); có 6 quick actions + nút Xóa + Cost chip. | Dùng `longDateLabel(date)`; giữ nguyên copy từ `violationCopy.ts`; giữ đủ 6 quick actions + `Xóa kế hoạch` (menu overflow hoặc action row) + Cost chip + `WeatherAndToolBanner` + `TripAlertRow`. |
| **ITI-03** | Có pill `"Đang mở"` realtime; thiếu `"Chỉ đường"`, `"Định vị trên bản đồ"`, `"Xem trong Cẩm nang"`, `"Kiểm tra giới hạn 50m"`, thông tin lưu trú/giờ lễ. | Không có tính toán mở cửa realtime; `PoiDetailSheet` sở hữu toàn bộ action & extended facts (D-23/D-24). | **Không bịa `"Đang mở"`**; giữ nguyên toàn bộ action, `onCheckNearbyRestrictions(poi, 50)`, attribution và các testID `poi-*`. |
| **ITI-05/06** | Thêm segmented switch `Điểm dừng / Toàn bộ lịch trình`; bỏ `add_slot`, bỏ `Nhịp độ` (`pace`), `Di chuyển` (`travel`) và toàn bộ mục `Chỗ nghỉ (tùy chọn)`. | `ItineraryEditScreen` hỗ trợ `slot` / `add_slot` / `replan`, 4 `REPLAN_SECTIONS` đều bỏ chọn được, cộng `lodgingMode` / `accommodationPoiId` / `arrivalFirst` và trip-only memory. | Có thể cho chuyển tab `Điểm dừng / Toàn bộ lịch trình` (giữ `initialMode`), nhưng **bắt buộc giữ đủ `add_slot`, 4 `REPLAN_SECTIONS` bỏ chọn được, mục Chỗ nghỉ và trip-only memory**. |
| **BK-01..03** | Card chỗ nghỉ có ảnh/loại phòng/ngày; nút `"Đồng ý giá và đặt chỗ"` trực tiếp không vẽ dialog. | `MockBookingOption` & `BookingRecord` không có ảnh/loại phòng; `BookingScreen` bắt buộc qua `ConfirmDialog` trước khi gọi `approve` + `confirm`/`cancel`. | Dùng icon tile thay ảnh giả; **bắt buộc giữ `ConfirmDialog`**, countdown live, idempotency retry và `money(null) → "Chưa xác minh"`. |
| **INC-01..04** | Tách bước 1 & 2 thành 2 màn (stepper 4 bước); gộp bước 3 & 4; bỏ `"Tiếp tục sau"` & nút `"Hủy"` khi đang tìm; `"Vấn đề khác"` ghi `"Mô tả bằng lời của bạn"`. | `IncidentReportScreen` dùng 3-step display (`Step 1..5`), có `resumeIncident`, `incident-cancel`, `"Tiếp tục sau"`, bước 4 xác nhận riêng, `cost_delta_vnd` / `requires_booking_change` / `validation.is_valid` gates; không có ô text tự do cho `"other"`. | Giữ nguyên mọi gate, `"Tiếp tục sau"`, `incident-cancel`, `resumeIncident` và không thêm ô text không có trong API `ReportIncidentRequest`. |
| **NAR-02/03** | NAR-02 dùng tiêu đề `"Bạn đang ở đây phải không?"` cho bước xin quyền (thực tế là bước kết quả); NAR-03 không vẽ trạng thái `"Tạo thuyết minh"` thủ công và modal giọng đọc. | `NarrationChatScreen` có 3 bước vị trí (`consent` → `locating` → `results`); `NarrationReaderScreen` không tự gọi API tốn tiền khi mở màn, có modal chọn giọng/tốc độ và guard lệch ngôn ngữ. | Giữ đủ 3 bước vị trí (on-device Haversine, không gửi/lưu tọa độ); giữ nút `"Tạo thuyết minh"` thủ công, `NarrationPlayer` voice/speed modal và guard lệch ngôn ngữ. |
| **PRO-01..04** | PRO-01 rút `DemoSurfaceCatalog` thành 1 dòng; chuyển ngôn ngữ inline; PRO-03 vẽ checkbox đổi scope giả; PRO-04 bỏ `savedCount`. | `ProfileScreen` có Personal Info modal (`preferences_json`, ngân sách nguyên ≥0) và `DemoSurfaceCatalog` (`testID="demo-surface-catalog"`); `ConfirmMemoryProposal` không có field đổi scope (chỉ có action `trip_only` riêng + 2-step sensitive consent + conflict replacement); `PrivacyCenterScreen` hiện `savedCount`. | Giữ Personal Info modal & `DemoSurfaceCatalog`; ngôn ngữ inline vẫn gọi `api.updateProfile({ locale })` có trạng thái loading/lỗi; PRO-03 giữ đủ 2-step consent, conflict picker và nút `trip_only`; PRO-04 giữ `savedCount` + xác minh sau xóa. |

---

## 3. Quy trình nghiệm thu & Kiểm chứng chuẩn cho mỗi Task

### 3.1. Lệnh kiểm chứng chung (chạy từ `apps/mobile/`)
- Unit/component test theo vùng: `bun run test -- <test-file>`
- Cổng bắt buộc sau **mỗi Task**:
  1. `bun run lint`
  2. `bun run typecheck`
  3. `bun run api:check-generated`
  4. `bun run test`
- E2E Playwright (ở các Task có spec tương ứng): `bun run test:e2e -- e2e/<spec>.spec.ts`
- Từ root trước khi hoàn tất toàn bộ: `./scripts/check-secrets.sh`

### 3.2. Quy trình đối chiếu thị giác 1:1 (HTML chuẩn vs Android)
1. **Ảnh chuẩn HTML:** Mở từng bảng `.html`, đảm bảo font `Be Vietnam Pro` + `Material Symbols Rounded` đã tải xong, chụp đúng khung `.phone` (390×844px, scale 1x, không gồm `.notes`).
2. **Ảnh Android:** Emulator/thiết bị Android tương đương 390×844 dp, font scale 1.0, ngôn ngữ VI, light mode. Dùng dữ liệu fixture/synthetic hợp lệ (không chụp token, PII, tọa độ thật).
3. **So sánh trực tiếp:** Kiểm tra từng yếu tố: nền `#F8FAFC`, bo góc, bóng ánh xanh, thứ bậc chữ, icon, khoảng cách, safe area, clipping, trạng thái loading/empty/error. Sửa mọi sai lệch nhìn thấy trước khi đánh dấu `[x]`.
4. **Kiểm tra khả năng tiếp cận (Accessibility):** Vùng chạm ≥48dp, tương phản ≥4.5:1, font scale 1.3 không vỡ layout, VI/EN, bàn phím không che CTA, Android hardware Back.

### 3.3. Quy trình Commit từng bước
- Kiểm tra `git config user.name` và `git config user.email` trước khi commit đầu tiên (dùng đúng tên của người dùng).
- **KHÔNG** thêm `Co-Authored-By`, không `git commit --amend` lên commit cũ của nhánh.
- Mỗi Task hoàn tất: tick `[x]` các mục đã xong trong file plan này, stage đúng các file của Task + file plan, rồi commit với message rõ ràng (ví dụ: `feat(mobile): redesign shared design system kit and floating tabs`).

---

## 4. Lộ trình tổng thể (11 Tasks tuần tự)

| Task | Bảng HTML | Phạm vi chính | Phụ thuộc |
|---|---|---|---|
| **Task 0** | Pre-flight | Baseline CI/test, kiểm tra git user, chốt `D-UI-1..3` | — |
| **Task 1** | `09-kit.html` | `src/theme/*`, `src/components/*`, `BottomNavigator`, `IndependentTabs`, `ST-01..02` | Task 0 |
| **Task 2** | `01-auth.html` | Onboarding `OB-01..04` + Auth `AUTH-01..05` | Task 1 |
| **Task 3** | `02-explore.html` | `HomeScreen` (`EXP-01..03`) + `CreateTripScreen`/`TripCatalogScreen` (`EXP-04`) | Task 1 |
| **Task 4** | `04-itinerary.html` | `ItineraryResult` (`ITI-01..02`), `PoiDetailSheet` (`ITI-03`), `TripMapScreen` (`ITI-04`), `ItineraryEdit` (`ITI-05..06`) | Task 1 |
| **Task 5** | `03-plan.html` | `PlansList` (`PLAN-01..02`), `TripBasic` (`PLAN-03`), `TripSuggestions` (`PLAN-04`), `TripProfileSummary` (`PLAN-05`), `PlanGenerating` (`PLAN-06..07`) | Tasks 1, 4 |
| **Task 6** | `05-on-trip.html` | `BookingScreen` (`BK-01..03`), `IncidentReportScreen` (`INC-01..04`), `TripCompanionScreen` (`CMP-01`), `TraceSummaryScreen` (`TRC-01`) | Tasks 1, 4 |
| **Task 7** | `06-guide.html` | `GuideList`/`GuideDetail` (`GD-01..02`), `NarrationChat` (`NAR-01..02`), `NarrationReader`/`NarrationPlayer` (`NAR-03`) | Task 1 |
| **Task 8** | `07-sessions.html` | `AgentSessionsScreen` (`SES-01..02`), `AgentSessionDetailScreen`, `TripAssistantScreen` | Tasks 1, 6, 7 |
| **Task 9** | `08-profile.html` | `ProfileScreen` (`PRO-01`), `MemoryListScreen` (`PRO-02`), `MemorySuggestionDialog` (`PRO-03`), `PrivacyCenterScreen` (`PRO-04`), `DemoSurfaceCatalog` | Tasks 1, 7 |
| **Task 10** | Toàn app | `StatusScreen`, `App.tsx`, kiểm kê 100% route/state, E2E toàn luồng, đối chiếu Android & cập nhật `docs/design/interface.md` | Tasks 1–9 |

---

## Task 0: Tiền kiểm & Chốt quyết định nền tảng

**Mục tiêu:** Ghi nhận baseline sạch trước khi chạm vào `apps/mobile/`, không ghi đè `DESIGN.md`, `PRODUCT.md`, `docs/design/ui-redesign/`.

- [x] Kiểm tra `git status --short` và `git config user.name` / `user.email` để đảm bảo commit đúng tên người dùng (không coauthor). *(Đã xác nhận: `cloudian <nguyenkhaan2006@gmail.com>`; `@expo/vector-icons@^15.1.1` đã cài sẵn trong `apps/mobile/package.json` & `bun.lock`.)*
- [x] Chạy baseline từ `apps/mobile/`: `bun run lint`, `bun run typecheck`, `bun run api:check-generated`, `bun run test`; ghi lại mọi lỗi baseline có sẵn (nếu có). *(Baseline sạch 100%: lint 0 warning, typecheck pass, API contract up to date, Jest 76/76 suites · 732/732 tests passed.)*
- [x] Chốt rõ 3 quyết định `D-UI-1` (bộ icon), `D-UI-2` (Onboarding + tái sử dụng ảnh từ HTML redesign), `D-UI-3` (gradient RN 0.88) với người dùng trước khi bắt đầu Task 1.

---

## Task 1: `09-kit.html` — Design Tokens, Shared Components, Floating BottomNav & Global States (`ST-01`, `ST-02`)

**Files:**
- Modify: `apps/mobile/src/theme/tokens.ts`, `apps/mobile/src/theme/theme.ts`, `apps/mobile/src/theme/icons.ts`
- Modify: `apps/mobile/src/components/{AppScreen,AppButton,SurfaceCard,ScreenHeader,SectionHeader,Badge,IconBadge,PillOption,SegmentedControl,FormControls,ListItem,ActionTile,StatusRow,StepProgressBar,AsyncState,EmptyState,BottomNavigator,DemoBanner,FrostedSurface,MonoLabel}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/navigation/IndependentTabs.{tsx,styles.ts}`
- Tests: `tests/themeTokens.test.ts`, `tests/designSystem.test.tsx`, `tests/IndependentTabs.test.tsx`, `tests/sharedStatusComponents.test.tsx`, `tests/AppScreen.test.tsx`, `tests/footerNavigation.test.ts`

**Chi tiết thiết kế & logic cần khớp:**
- **Tokens (`DESIGN.md` & `assets/ds.css`):**
  - Màu nền `sky-ground: #F8FAFC`, `card: #FFFFFF`, `mist: #F1F5F9`, `mist-track: #E2E8F0`, `ink: #0F172A`, `ink-soft: #1E293B`, `slate: #475569`, `slate-muted: #64748B`, `slate-faint: #94A3B8` (chỉ cho icon/viền, không cho chữ cần đọc).
  - Primary `roam-blue: #2563EB`, `roam-blue-deep: #1D4ED8`, `roam-blue-bright: #3B82F6`, `roam-blue-light: #60A5FA`, `roam-blue-wash: #EFF6FF`, `roam-blue-tint: #DBEAFE`.
  - Form selection `lagoon: #0284C7`, `lagoon-wash: #E0F2FE`, `lagoon-ink: #0369A1`.
  - Semantic: Verified (`#15803D` / `#DCFCE7`), Caution (`#B45309` / `#FEF3C7`), Alert (`#B91C1C` / `#FEE2E2`, `#EF4444`).
  - Giữ alias legacy trong `tokens.color` ánh xạ sạch sang palette mới để không làm vỡ consumer ở các Task sau trước khi từng màn được redesign.
  - Thang chữ Be Vietnam Pro (`splash 44/48`, `hero 36/44`, `display 30/38`, `headline 24/32`, `title 20/28`, `subtitle 16/24`, `body 15/22`, `reading 18/30`, `supporting 14/20`, `meta 13/18`, `caption 12/16`, `overline 11/16 +0.8px`, `mono 11/16`), không khóa `allowFontScaling`.
  - Bo góc (`xs: 8`, `sm: 12`, `md: 16`, `lg: 20`, `xl: 24`, `sheet: 32`, `hero: 40`, `pill: 9999`) và bóng ánh xanh (`card-float`, `hero-drop`, `nav-lift`, `cta-glow`, `hairline`).
- **BottomNavigator (`board.js` + `09-kit.html`):**
  - Thanh nổi bo 40px, cách mép trái/phải 16px, cao 72px, nền trắng, viền `1px #F1F5F9`, bóng `nav-lift`.
  - 5 mục (`explore`, `sessions`, `plan` ở giữa, `guide`, `profile`): mục thường đang chọn có vòng tròn 40px `#2563EB` + icon trắng đặc + nhãn in hoa `#2563EB`; chưa chọn icon nét 23px + nhãn `#64748B`.
  - Nút giữa `plan` là vòng tròn 56px nổi lên trên mép thanh, viền trắng 4px, gradient `#60A5FA → #3B82F6` (hoặc `#2563EB` khi đang chọn), icon `add` khi chưa chọn / `map` khi đang chọn.
  - Giữ nguyên `testID="bottom-tab-${tab.id}"`, `accessibilityRole="tab"`, `accessibilityState={{ selected }}`, nhãn VI/EN, và 5 stack độc lập trong `IndependentTabs`.
- **Shared Components & Global States (`ST-01`, `ST-02`):**
  - Buttons: Primary 56px (`#2563EB`, `cta-glow`, pressed `#1D4ED8` scale 0.98, disabled `#E2E8F0`/`#475569`), Tonal 52px (`#EFF6FF`/`#2563EB`), Outline 52px, Danger 56px (`#B91C1C`), Text 48px, Icon button 48px hit / 40px visual.
  - Inputs: Search pill 52px, TextField 52px bo 16px (focus viền 2px `#2563EB`, error viền `#B91C1C` + dòng lỗi đỏ), Option row (`lagoon` khi chọn), Segmented control, Slider/Stepper.
  - Badges/Pills: Luôn kèm icon + chữ (`Có nguồn`, `Chưa xác minh`, `Vùng hạn chế`, `Demo`), không dùng border-left để báo mức độ.
  - `ST-01`: Skeleton khớp hình khối card; EmptyState card trắng bo 24px + icon tile 56px + 1 CTA khôi phục.
  - `ST-02`: 4 banner trạng thái chuẩn (`bad` mạng/5xx, `warn` 401 hết phiên, `info` 409 OCC, `mist` dịch vụ ngoài Open-Meteo/ORS) + Snackbar nền `#0F172A`.

**Checklist:**
- [x] Áp dụng quyết định `D-UI-1` cho `src/theme/icons.ts` (giữ nguyên toàn bộ từ vựng ngữ nghĩa `featureIcons`, `poiCategoryMeta`, `ruleIcons`, `statusIcons`).
- [x] Cập nhật `src/theme/tokens.ts` và `src/theme/theme.ts` theo bảng màu, chữ, bo góc, bóng đổ mới của `DESIGN.md`.
- [x] Cập nhật toàn bộ shared components trong `src/components/` khớp `09-kit.html` (giữ nguyên props, `testID`, `accessibilityLabel` và hành vi).
- [x] Redesign `BottomNavigator` + `IndependentTabs` khớp thanh tab nổi 40px và nút giữa nổi; giữ 5 stack độc lập + Android Back.
- [x] Cập nhật `AsyncState`, `EmptyState`, `StatusRow` khớp `ST-01` & `ST-02`.
- [x] Cập nhật/bổ sung unit tests (`themeTokens`, `designSystem`, `IndependentTabs`, `sharedStatusComponents`, `AppScreen`) và chạy toàn bộ cổng kiểm tra (`lint`, `typecheck`, `api:check-generated`, `test`: 76/76 suites · 733/733 tests passed).
- [ ] Smoke-test toàn app (5 tab, auth, itinerary, chat, profile) trên Android để đảm bảo đổi token không gây vỡ/mất chữ trên các màn chưa redesign; so ảnh `09-kit.html` (`ST-01`, `ST-02`). *(Sẽ kiểm tra tổng thể trên thiết bị/emulator Android.)*
- [x] Tick `[x]` Task 1 và commit dưới tên người dùng (không coauthor).

---

## Task 2: `01-auth.html` — Onboarding (`OB-01..04`) & Tài khoản (`AUTH-01..05`)

**Files:**
- Create: `apps/mobile/src/features/auth/screens/OnboardingScreen.tsx`, `OnboardingScreen.styles.ts`
- Create/Prepare: `apps/mobile/assets/onboarding/` (ảnh đã kiểm duyệt license cho `OB-02..04` theo `D-UI-2`)
- Modify: `apps/mobile/src/features/auth/AuthNavigator.tsx`
- Modify: `apps/mobile/src/features/auth/screens/{AuthScreen,LoginScreen,LoginView,RegisterScreen,RegisterView,PasswordResetScreen}.{tsx,styles.ts}`
- Tests: `tests/AuthContext.test.tsx`, `tests/OnboardingScreen.test.tsx` (mới), `tests/AuthScreen.test.tsx` (mới/mở rộng), `tests/PasswordResetScreen.test.tsx` (mới/mở rộng)

**Chi tiết thiết kế & logic cần giữ:**
- **`OB-01..04` (`Welcome` route mới trong `AuthNavigator`):**
  - Không gọi API, không lưu persistence; luôn cho bỏ qua/vào thẳng Login.
  - `OB-01` (Splash): Ảnh full-bleed `xuan-huong-reset.jpg` + scrim, biểu trưng kính tròn `compass`, `"Đà Lạt · Nha Trang"`, `"ĐI ĐÂU CŨNG / CÓ NGƯỜI DẪN"`, `"LANG THANG"`, 4 dot, CTA `"Bắt đầu"` → `OB-02`, link `"Đã có tài khoản? Đăng nhập"` → `Login`.
  - `OB-02` & `OB-03`: Pager vuốt ngang mượt giữa 4 trang (giữ đồng bộ dot indicator); nút `"Bỏ qua"` góc trên phải → nhảy tới `OB-04`; thẻ ảnh bo 32px + pill địa điểm + 2 feature card; nút `"Tiếp tục"` sang trang kế.
  - `OB-04`: Không có `"Bỏ qua"`; 1 feature card `"Bạn quyết định"`; CTA chính `"Tạo tài khoản"` → `Register`, nút outline `"Tôi đã có tài khoản"` → `Login`.
- **`AUTH-01` & `AUTH-01b` (`LoginScreen` / `LoginView` / `AuthScreen`):**
  - Ảnh hero trên (`langbiang-login.jpg`, pill `"Langbiang · Đà Lạt"`, lockup `"Lang Thang"`), bottom white sheet bo trên 32px.
  - **Xóa** dòng tài khoản demo hardcoded trong `LoginView.tsx`.
  - Thêm nút mắt bật/tắt `secureTextEntry` trên ô mật khẩu; giữ nhãn rõ `Email`, `Mật khẩu`, `testID="email-input"`, `testID="password-input"`.
  - Giữ toàn bộ validation email/password (`>= 8` ký tự), banner `registerSuccess` / `passwordResetSuccess`, banner lỗi đủ các `ApiErrorKind`, trạng thái loading nút `"Đang đăng nhập…"`, điều hướng `PasswordReset` & `Register`.
- **`AUTH-02` (`RegisterScreen` / `RegisterView`):**
  - Ảnh hero 220px (`tuyen-lam-register.jpg`), nút Back kính tròn góc trên trái (**nối `onBack` qua `AuthScreen` → `RegisterView`**).
  - 4 trường (`display-name-input`, `email-input`, `password-input` có nút mắt + helper `"Ít nhất 8 ký tự"`, `confirm-password-input`), `terms-checkbox` chặn submit khi chưa tick, giữ `navigation.reset` về `Login({ registerSuccess: true })` và xử lý 409 conflict.
- **`AUTH-03`, `AUTH-04`, `AUTH-05` (`PasswordResetScreen`):**
  - Đồng bộ cả 3 bước trên nền sáng `sky-ground` với topbar `"Khôi phục tài khoản"` + stepper 3 đoạn (`Email`, `Mã xác minh`, `Mật khẩu mới`) + dock dính đáy.
  - Bước 1 (`AUTH-03`): icon tile `mail`, input Email, nút `"Gửi mã xác minh"` + `"Quay lại đăng nhập"`.
  - Bước 2 (`AUTH-04`): 6 ô OTP (giữ hidden `TextInput` `one-time-code` để hỗ trợ paste/autofill, lọc số), giữ **đồng hồ đếm ngược 60s** cho `"Gửi lại mã"`, link `"Thay đổi email"`, banner lỗi hết hạn/sai mã.
  - Bước 3 (`AUTH-05`): `Mật khẩu mới` (có nút mắt, 8–256 ký tự) + `Xác nhận mật khẩu`, banner mist nhắc phiên xác minh có thời hạn, nút `"Đổi mật khẩu"` + `"Quay lại nhập mã"`.
  - Bổ sung `BackHandler` cho Android để lùi bước `2 → 1 → 0` trước khi thoát về `Login`. Giữ token chỉ trong state RAM, reset về `Login({ passwordResetSuccess: true })` khi thành công.

**Checklist:**
- [x] Chuẩn bị asset ảnh cho `OB-01..04` (tái sử dụng `xuan-huong-reset.jpg` và đúng các URL ảnh trong `01-auth.html` theo `D-UI-2`).
- [x] Dựng `OnboardingScreen` (`OB-01..04`) và thêm route `Welcome` vào `AuthNavigator.tsx`.
- [x] Redesign `LoginView`, `RegisterView`, `AuthScreen` khớp `AUTH-01`, `AUTH-01b`, `AUTH-02`; xóa credential demo hardcoded; nối `onBack` cho `RegisterView`; giữ toggle hiện/ẩn mật khẩu.
- [x] Redesign `PasswordResetScreen` khớp `AUTH-03..05`; giữ countdown 60s, paste OTP 6 số, xử lý hết hạn `resetToken`, bổ sung `BackHandler`.
- [x] Viết/cập nhật tests cho onboarding, login, register, password reset (validation, 401/409/network, OTP resend/expiry, Back); chạy cổng kiểm tra chung (`lint`, `typecheck`, `api:check-generated`, `test`: 3/3 suites · 22/22 tests passed).
- [ ] Đối chiếu ảnh 9 khung `OB-01..04`, `AUTH-01..05` trên Android (kể cả bàn phím & font scale 1.3). *(Sẽ kiểm tra trực tiếp trên thiết bị/emulator Android.)*
- [x] Tick `[x]` Task 2 và commit dưới tên người dùng (không coauthor).

---

## Task 3: `02-explore.html` — Khám phá (`EXP-01..04`)

**Files:**
- Modify: `apps/mobile/src/features/trip/screens/{HomeScreen,CreateTripScreen,TripCatalogScreen}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/components/trip/DestinationCard.{tsx,styles.ts}`, `apps/mobile/App.tsx` (`CatalogEntry` truyền `onBack`)
- Tests: `tests/HomeScreen.test.tsx`, `tests/CreateTripScreen.test.tsx`, `tests/TripWizardFlow.test.tsx`

**Chi tiết thiết kế & logic cần giữ:**
- **`EXP-01`, `EXP-02`, `EXP-03` (`HomeScreen`):**
  - Header chào cá nhân hóa (`"Chào <tên>,"` + `"Hôm nay mình đi đâu?"` hoặc `"Bắt đầu chuyến đầu tiên nhé."`) + nút avatar tròn góc trên phải dẫn sang `ProfileTab`.
  - Thanh tìm kiếm viên thuốc (`home-quick-assistant`) có icon mic, chạm mở `NarrationChat`.
  - **Thứ tự ưu tiên trip (`selectPriorityTrip`) giữ nguyên:** `in_progress` > `planned` > `draft`; `otherTrips` tối đa 2 chuyến còn lại.
  - `EXP-01` (có chuyến đi): Hero photo card 400px bo 40px với pill trạng thái, ngày đi, tiêu đề chuyến, thời tiết thật từ `useTodayWeather` (ẩn hoặc hiện không có dữ liệu nếu `null`, không bịa `"Mây rải rác"`), khối kính `"Điểm tiếp theo"` tính từ `itinerary.days` & `completed_slot_ids` (ẩn nếu trip là draft chưa có lịch), CTA chính `"Xem lịch trình hôm nay"`.
  - Hàng 4 nút nhanh: `Cẩm nang`, `Hỏi địa điểm`, `Sở thích`, `Báo sự cố` (khi có active trip có itinerary; nếu chưa có thì điều hướng phù hợp/giữ `home-quick-*` testID).
  - Carousel `"Điểm đến"` có filter chips + thẻ `dest-card` 260×330 bo 32px dùng `VerifiedImage` (`useDestinationCovers`); không bịa tagline/thời tiết nếu không có dữ liệu.
  - Section `"Món nên thử"` (khi có điểm đến): chỉ lấy từ POI loại `restaurant`/`cafe` đã tải qua `getDestinationPois`; giờ mở cửa `null` → `"Chưa xác minh"`; chạm mở `GuideDetail` hoặc `NarrationChat`.
  - Section `"Chuyến đi của tôi"` (list row có thumbnail, pill trạng thái, ngày/số điểm dừng).
  - `EXP-02` (chưa có chuyến đi): Banner xanh dương gradient `"Để AI lên lịch trình cho bạn"` + nút `"Lên kế hoạch"` (`home-start-trip`), carousel điểm đến, empty card `"Chưa có chuyến đi đang hoạt động"`.
  - `EXP-03` (loading/error/401/demo): Skeleton khớp bố cục; banner lỗi đỏ `"Thử kết nối lại"`; banner 401 vàng `"Đăng nhập lại"` gọi **`logout()`**; giữ nhánh `state === "demo"` (`DemoBanner` + `HOME_DEMO_DESTINATIONS`, `testID="home-demo-destinations"`).
  - Giữ đầy đủ song ngữ `VI/EN`, focus refresh (`1000ms` gap) và toàn bộ `testID="home-*"`.
- **`EXP-04` (`CreateTripScreen` + `TripCatalogScreen`):**
  - Topbar có nút Back tròn (**nối `onBack` từ `CatalogEntry` trong `App.tsx`**) + `"Tạo chuyến đi"`.
  - Stepper đồng bộ với luồng lập kế hoạch, tiêu đề `"Bạn muốn đi đâu?"`, thanh tìm kiếm `"Tìm kiếm điểm đến…"`.
  - Card điểm đến ảnh 240px bo 32px có viền xanh + dấu check góc trên phải khi chọn. **Không hardcode** `"27 địa điểm"` / `"15 nơi ở"` hay mô tả tĩnh theo tên thành phố (chỉ hiện số đếm thật nếu lấy từ API, nếu không thì bỏ qua pill).
  - Dock dính đáy trên BottomNav: nút chính `"Tiếp tục với <tên điểm đến>"` (disabled khi chưa chọn). Giữ `resetForDestination` + `startTripFlow`, các trạng thái loading/unavailable/empty/search-empty và dòng ghi chú autosave.

**Checklist:**
- [x] Xác minh toàn bộ tests cho `HomeScreen` (thứ tự ưu tiên trip, thiếu thời tiết không bịa số, 401 gọi `logout()`, demo fallback, VI/EN) và `CreateTripScreen` (back, filter, không bịa số POI).
- [x] Nối `onBack` cho `CatalogEntry` trong `apps/mobile/App.tsx`.
- [x] Redesign `HomeScreen` khớp `EXP-01`, `EXP-02`, `EXP-03`.
- [x] Redesign `CreateTripScreen`, `TripCatalogScreen`, `DestinationCard` khớp `EXP-04`.
- [x] Chạy cổng kiểm tra chung (`lint`, `typecheck`, `api:check-generated`, `test`: 2/2 suites · 10/10 tests passed).
- [x] Tick `[x]` Task 3 và commit dưới tên người dùng (không coauthor).

---

## Task 4: `04-itinerary.html` — Lịch trình, 3 Reviewer, Chi tiết POI, Bản đồ & Chỉnh sửa (`ITI-01..06`)

*(Ưu tiên làm trước `03-plan` vì chứa logic phức tạp & rủi ro cao nhất: OCC version, 3 reviewer + high-finding ack, restriction blocking, Leaflet/OSM routing, 3 chế độ edit/replan.)*

**Files:**
- Modify: `apps/mobile/src/features/trip/screens/{ItineraryResultScreen,ItineraryEditScreen}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/trip/components/{TimelineSlotCard,TransitPill,ReviewSummary,ViolationBanner,WeatherAndToolBanner,TripAlertRow,PoiDetailSheet,TripMapScreen,TripMapView,AreaPoiCatalogModal}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/trip/components/{mapHtmlBuilder,osmMapHtmlBuilder}.ts` (cập nhật màu pin/tuyến sang `#2563EB` khớp thiết kế, giữ nguyên logic hình học & attribution)
- Tests: `tests/ItineraryResultScreen.test.tsx`, `tests/ItineraryEditScreen.test.tsx`, `tests/ItineraryNavigationFixes.test.tsx`, `tests/TripMapView.test.tsx`, `tests/MapLeafletRouting.test.tsx`, `tests/plannerUxV2.editAndReplan.red.test.tsx` + E2E `e2e/lodging-replan.spec.ts`, `e2e/plan-title-edit.spec.ts`

**Chi tiết thiết kế & logic cần giữ:**
- **`ITI-01` & `ITI-02` (`ItineraryResultScreen` + `TimelineSlotCard` + `TransitPill`):**
  - Header 3 cột: nút Back (`itinerary-back-to-plans`), tiêu đề chuyến có nút sửa tên inline (`itinerary-title-edit-btn`, OCC `updateTripTitle`), nút chat góc phải (`trip-assistant-entry`).
  - Draft (`ITI-01`): banner info `"Kế hoạch nháp · chưa lưu"`, dock dính đáy có CTA chính `"Xem lưu ý & lưu lịch trình"` (`open-save-itinerary`). Giữ `blockedByRestriction` / `waitingForRestrictionFix` (`ViolationBanner` + `StatusRow` chặn lưu).
  - Active/Saved (`ITI-02`): dải chip hành động ngang (giữ đủ 6 hành động: `Trợ lý`, `Đặt chỗ`, `Báo sự cố`, `Tiến trình`, `Hỏi đáp có nguồn`, `Sửa hồ sơ`, `Tối ưu lại lịch` + nút `Xóa kế hoạch` trong menu/cuối trang; giữ nguyên mọi `testID` `edit-trip-profile-btn`, `replan-itinerary-entry`, `delete-plan-button`).
  - Day tabs ngang bo 20px (`day-tab-${n}`, xanh `#2563EB` khi chọn) + tab `Bản đồ` (`open-trip-map`).
  - Day header: dùng `longDateLabel(date)`, 3 chip dữ liệu thật (Thời tiết Open-Meteo, Tuyến/khoảng cách xác minh, **Chi phí** hoặc `"chưa đủ dữ liệu"`). Giữ `WeatherAndToolBanner`, `TripAlertRow` (có nút `"Đã xem"`), thông báo stale summary.
  - Timeline: chấm trạng thái (đã đi xanh lá / thường / cảnh báo đỏ — không dùng border-left), thẻ trắng bo 24px ảnh bên phải 104px, badge `Có nguồn` / `Giá chưa xác minh` / `Lưu ý an toàn` / lodging role badge; giữ `slot-complete-btn-${id}` (OCC `updateCompletedSlots`), `slot-card-detail-press-${id}`, long-press sửa slot (khóa khi đã hoàn tất), và `TransitPill` (`Khoảng cách chưa xác minh` khi `null`).
  - Nút nổi `.edit-fab` (`Chỉnh sửa`, `edit-plan-header-btn`) và `jumpToSlot` đo layout cuộn tới đúng slot.
- **`ITI-01b` (Modal Lưu lịch trình & 3 Reviewer — `save-itinerary-screen`):**
  - Lưới 2×2 reviewer (`An toàn`, `Địa phương`, `Ngân sách`, `Tổng thời gian`), xử lý đủ trạng thái `missing_reviewers` / đang tải / lỗi.
  - Thẻ findings dùng nền tint semantic (`bad`/`warn`), nội dung **bắt buộc map qua `violationCopy.ts`** (không render raw untrusted text), có link `"Xem điểm dừng"` gọi `jumpToSlot`.
  - Ô xác nhận `acknowledge-review-findings` khi có high findings; khóa nút `confirm-itinerary-button` cho tới khi đủ điều kiện (`!saveBlocked`), xử lý 409 OCC (`reload-itinerary-before-confirm`), lỗi thiếu chi tiết high finding (`reload-review-before-confirm`, `replan-before-confirm`), và điều hướng về `Explore` sau khi lưu thành công.
- **`ITI-03` (`PoiDetailSheet`):**
  - Bottom sheet bo trên 32px có grabber, ảnh hero 250px bo tròn + badge xác minh, 3 info tiles (giờ mở, giá vé, thời lượng/khung giờ), bảng giá phân bậc (`ticket_prices`, thiếu → `"Chưa xác minh"`), khối nguồn tham khảo có `source_url` / `license` / `verified_at`.
  - **Không bịa `"Đang mở"` realtime.**
  - Giữ toàn bộ extended facts (D-23/D-24: check-in/out, giờ lễ, `operating_rule_note`, `access_status`) và đủ nút hành động: `Thuyết minh` (`poi-narrate-btn`), `Hỏi đáp` (`poi-ask-btn`), `Chỉ đường` (`poi-open-google-maps-btn`), `Định vị trên bản đồ`, `Xem trong Cẩm nang` (`poi-open-guide-btn`), `Kiểm tra giới hạn 50m` (`poi-check-nearby-restrictions-btn`), và nối thêm nút `Sửa` nếu mở từ slot.
- **`ITI-04` (`TripMapScreen` + `TripMapCanvas` + `mapHtmlBuilder`/`osmMapHtmlBuilder`):**
  - Bố cục bản đồ 58% trên + bottom sheet 42% dưới bo 32px; top bar nổi (nút back `trip-map-close`, pill `"Ngày XX | <Điểm đến>"`, nút đổi lớp `map-layer-picker-btn`); giữ attribution OSM/CARTO hiển thị rõ ràng.
  - Cập nhật màu pin đánh số & đường tuyến trong `mapHtmlBuilder.ts` và `osmMapHtmlBuilder.ts` sang xanh dương `#2563EB` / hoàn thành xanh lá / cảnh báo đỏ, **giữ nguyên điều kiện chỉ vẽ tuyến đường bộ khi `!seg.isUnverified && seg.hasRoadGeometry`**, vẽ vòng tròn/vùng `restrictedAreas`, và bridge `focusPin`/`PIN_SELECTED`.
  - Sheet danh sách đánh số `01, 02...`, giữ `trip-map-stop-restriction-${slotId}`, `unverifiedStops` footer, chạm chọn pin, nhấn giữ/nút điều hướng mở `PoiDetailSheet`, link `"Tối ưu tuyến"` mở `ItineraryEdit(replan)`.
- **`ITI-05` & `ITI-06` (`ItineraryEditScreen` + `AreaPoiCatalogModal`):**
  - Segmented control đầu màn hình chuyển đổi giữa `"Điểm dừng"` và `"Toàn bộ lịch trình"` (vẫn tôn trọng `initialMode` kể cả `add_slot`).
  - `ITI-05` (Sửa/Thêm điểm dừng): dải chọn ngày (`edit-day-chip-*`), chip chọn slot (`edit-slot-picker-*`), thẻ chọn địa điểm mở `AreaPoiCatalogModal` (`area-poi-catalog-screen`), ô giờ bắt đầu/kết thúc (`HH:MM`), ô ghi chú đếm `N/300`, banner `itinerary-edit-findings`, nút đỏ `"Xóa điểm dừng này"` (`remove-slot-button`), dock `"Lưu thay đổi"` (`apply-itinerary-edit`). Giữ khóa chỉnh sửa slot đã hoàn tất và xử lý 409 OCC (`reload-itinerary-after-conflict`).
  - `ITI-06` (Tối ưu AI): Chip tối ưu nhanh, **giữ đủ 4 `REPLAN_SECTIONS`** (`Thời tiết`, `Không gian`, `Nhịp độ`, `Di chuyển` — đều cho phép bỏ chọn), chip chọn ngày (`replan-target-day-*`), **giữ đầy đủ mục `Chỗ nghỉ (tùy chọn)`** (`replan-lodging-mode-*`, `replan-select-accommodation-btn`, `replan-lodging-arrival-first-chip`), ô ghi chú riêng, thông báo trip-only memory, banner bảo vệ điểm đã đi & đặt chỗ, nút `"Thực hiện tối ưu"` (`replan-itinerary-button`).

**Checklist:**
- [x] Xác minh toàn bộ tests cho OCC stale version, high-finding ack, restriction chặn lưu, POI giá/giờ `null` & check 50m, map attribution & tuyến unverified, edit validation (`HH:MM`, >300 ký tự, slot đã hoàn tất) và replan lodging.
- [x] Redesign `ItineraryResultScreen`, `TimelineSlotCard`, `ReviewSummary` khớp `ITI-01`, `ITI-01b`, `ITI-02` (tab ngày bo 20px xanh dương, bỏ border-left, banner nháp xanh wash, nút Chỉnh sửa ink pill, lưới reviewer 2×2 bo 24px).
- [x] Rà soát `PoiDetailSheet` khớp `ITI-03` theo hệ token mới (giữ đủ extended facts & actions).
- [x] Redesign `TripMapScreen`, `mapHtmlBuilder.ts`, `osmMapHtmlBuilder.ts` khớp `ITI-04` (bảng màu Roam Blue `#2563EB` cho pin/tuyến đường, giữ attribution & chỉ vẽ tuyến xác minh).
- [x] Redesign `ItineraryEditScreen` khớp `ITI-05`, `ITI-06` (bổ sung segmented control `Điểm dừng` / `Toàn bộ lịch trình`, giữ đủ `add_slot`, 4 `REPLAN_SECTIONS`, lưu trú và OCC).
- [x] Chạy tests liên quan và cổng kiểm tra chung (`lint`, `typecheck`, `api:check-generated`, `test`: **6/6 suites · 122/122 tests passed**).
- [x] Tick `[x]` Task 4 và commit dưới tên người dùng (không coauthor).

---

## Task 5: `03-plan.html` — Danh sách kế hoạch, Thiết lập, AI làm rõ, Xem lại & Đang tạo (`PLAN-01..07`)

**Files:**
- Modify: `apps/mobile/src/features/trip/screens/{PlansListScreen,TripBasicScreen,TripPreferencesScreen,TripSuggestionsScreen,TripProfileSummaryScreen,PlanGeneratingScreen}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/trip/components/{PlanBoardCard,TripSuggestionCard,TripPlanningMemoryPanel,TripRequestState}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/components/trip/{StopStrip,CalendarView,TravelerCounter}.{tsx,styles.ts}`
- Tests: `tests/PlansListNavigationP2.test.tsx`, `tests/CreateTripScreen.test.tsx`, `tests/TravelerCounter.test.tsx`, `tests/StopStrip.test.tsx`, `tests/PlanGenerating.test.tsx`, `tests/plannerUxV2.setupAndList.red.test.tsx`, `tests/plannerUxV2.generatingAndMap.red.test.tsx` + E2E `e2e/planner-ux-v2.spec.ts`

**Chi tiết thiết kế & logic cần giữ:**
- **`PLAN-01` & `PLAN-02` (`PlansListScreen` + `PlanBoardCard` + `StopStrip`):**
  - Header `"Kế hoạch"`, số chuyến + thứ tự sắp xếp, nút sort (`plans-sort-toggle`), filter chip điểm đến (`plans-filter-*`), featured hero card 300px cho chuyến đang đi, list row card trắng bo 24px có `StopStrip`, nút FAB `+` (`plans-create-btn`).
  - Giữ nút đổi tên inline (`plan-title-edit-btn-*`) trên mọi card, pagination `onEndReached` + `plans-load-more-retry`, responsive 2 cột trên tablet (`>= 600px`), song ngữ VI/EN.
  - Chế độ chọn nhiều (`PLAN-02`): thanh chọn trên cùng có `close`, `"Đã chọn N"`, `"Chọn tất cả"` (`plans-select-all-btn`) và **nút `"Xóa"` (`plans-bulk-delete-btn`)** mở bottom sheet xác nhận xóa (`plans-list-delete-modal`); giữ xử lý partial failure và đồng bộ `TripDraftContext`.
- **`PLAN-03` (`TripBasicScreen` + `CalendarView` + `TravelerCounter`):**
  - Topbar có pill `"Chuyến: <điểm đến>"` (`trip-change-destination-btn`), stepper, 5 section cards bo 32px (`Thời gian chuyến đi`, `Ai đi cùng bạn?`, `Nhịp độ & sở thích`, `Ngân sách & di chuyển`, `Lưu trú & ghi chú`).
  - Lịch chọn khoảng ngày (`CalendarView`) giữ đồng bộ hoàn toàn với định dạng `DD/MM/YYYY`, `minDate = today`, validation 1–5 ngày.
  - **BẮT BUỘC GIỮ:**
    - Ô nhập tuổi từng trẻ em (`0..17`, `MAX_CHILD_AGE = 17`) hiện ngay dưới stepper `Trẻ em` khi `children > 0` (chặn submit khi thiếu tuổi).
    - **Đủ 4 tùy chọn phương tiện** (`Xe máy`, `Xe ô tô / Taxi`, `Xe khách`, `Đi bộ` — đều bỏ chọn được).
    - Thêm/xóa chủ đề sở thích riêng (chạm chip `+ Thêm chủ đề riêng` mở ô nhập).
    - Nút cập nhật thông tin mặc định (`update-profile-defaults-btn`) và `MemorySuggestionDialog` sau `createTripProfile`.
- **`PLAN-04` (`TripSuggestionsScreen` + `TripSuggestionCard`):**
  - Stepper, thẻ câu hỏi làm rõ (`q-card`, tối đa 3 câu) với chip gợi ý + ô tự nhập (`clarification-custom-option-*`, `clarification-custom-input-*`), validation bắt buộc & `min_value..max_value` (vd `30..250 cm`).
  - Card POI gợi ý: **giữ `suggestion.reason` và link `suggestion.source_url`**; chỉ hiện ảnh/giá/giờ nếu join từ `getDestinationPois` (thiếu → `"Chưa xác minh"`). Giữ gating `useTripSuggestions` chỉ tải khi `ready && !dirty`.
  - Giữ xử lý conflict (khóa submit/retry), trip-only memory renewal warning, `MemorySuggestionDialog`, và điều hướng `TripProfileSummary` / `TripBasic` / `CreateTrip`.
- **`PLAN-05` (`TripProfileSummaryScreen` + `TripPlanningMemoryPanel`):**
  - Ảnh cover điểm đến 150px bo tròn (`useDestinationCovers` + `VerifiedImage`), banner sẵn sàng màu xanh lá, thẻ tóm tắt đầy đủ mọi field có dữ liệu (không bỏ sót các dòng conditional như trẻ em, lưu trú, giới hạn đi bộ, ngôn ngữ).
  - `TripPlanningMemoryPanel`: giữ cả 2 mode `choices` (`planning-memory-choices`, tôn trọng `canTogglePlanningMemory` read-only cho `trip_preference`/`trip_override`) và `applied` (`planning-memory-applied` khi xem sau khi đã tạo lịch).
  - Giữ `cannotPlan` guard, version mismatch conflict, banner ràng buộc chưa xác minh, và các nút điều kiện (`Tạo lịch trình với AI`, `Xem lịch trình`, `Trả lời câu hỏi của AI`, `Chỉnh sửa thông tin`).
- **`PLAN-06` & `PLAN-07` (`PlanGeneratingScreen`):**
  - Quả cầu xanh phát sáng (`gen-orb`), timeline 5 bước dọc đúng `testID="generating-step-*"` (`gather_facts`, `draft_itinerary`, `enrich_slots`, `validate_draft`, `review_draft`).
  - **Giữ `generating-round-badge`**, `generating-waiting-message` và đồng hồ đếm thời gian chờ.
  - **Sửa copy banner thông tin cho trung thực** (không ghi *"Bạn có thể rời màn hình; kế hoạch vẫn tiếp tục chạy"* vì `abandonRun()` hủy run khi rời màn hình).
  - `PLAN-07` (Lỗi): giữ timeline hiển thị tới bước lỗi (`fail` đỏ) + hiển thị đủ 6 nhánh lỗi thực tế (409 run in progress, 409 memory changed, trip-only expired, 409 profile/itinerary conflict, unauthorized/unavailable/validation) và nút khôi phục tương ứng.

**Checklist:**
- [x] Xác minh toàn bộ tests cho bulk delete, child ages `0..17` + 4 transport modes, `TripSuggestion`, `PlanGenerating` cancel/error branches & round badge.
- [x] Redesign `PlansListScreen`, `PlanBoardCard` khớp `PLAN-01`, `PLAN-02`.
- [x] Redesign `TripBasicScreen` khớp `PLAN-03` (giữ đủ 4 phương tiện & tuổi trẻ em).
- [x] Redesign `TripSuggestionsScreen` khớp `PLAN-04`.
- [x] Redesign `TripProfileSummaryScreen` khớp `PLAN-05`.
- [x] Redesign `PlanGeneratingScreen` khớp `PLAN-06`, `PLAN-07` (giữ round badge & 6 nhánh lỗi, không bịa copy chạy ngầm).
- [x] Chạy tests liên quan và cổng kiểm tra chung (`lint`, `typecheck`, `api:check-generated`, `test`: **6/6 suites · 42/42 tests passed**).
- [x] Tick `[x]` Task 5 và commit dưới tên người dùng (không coauthor).

---

## Task 6: `05-on-trip.html` — Đặt chỗ giả lập, Báo sự cố, Trợ lý hành trình & Trace (`BK-01..03`, `INC-01..04`, `CMP-01`, `TRC-01`)

**Files:**
- Modify: `apps/mobile/src/features/booking/BookingScreen.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/incident/screens/IncidentReportScreen.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/trip_companion/{screens/TripCompanionScreen,components/ThinkingSteps,components/CompanionComposer,components/CompanionMessage}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/trace/screens/{TraceSummaryScreen,TraceRunSummary}.{tsx,styles.ts}`
- Tests: `tests/BookingScreen.test.tsx`, `tests/IncidentReportScreen.test.tsx`, `tests/TripCompanionScreen.test.tsx`, `tests/useCompanionRun.test.tsx`, `tests/TraceSummaryScreen.test.tsx` + E2E `e2e/trip-companion.spec.ts`, `e2e/trace-summary.spec.ts`

**Chi tiết thiết kế & logic cần giữ:**
- **`BK-01`, `BK-02`, `BK-03` (`BookingScreen`):**
  - Pill vàng `"Chỉ giả lập, không thanh toán thật"` luôn rõ ràng; 2 stat tiles (`Tổng chi dự kiến`, `Ngân sách còn lại`); `money(null) → "Chưa xác minh"`.
  - `BK-01`: thẻ lựa chọn chỗ nghỉ (dùng icon tile vì `MockBookingOption` không có ảnh/loại phòng), nút giữ chỗ có idempotency key chống bấm đúp.
  - `BK-02`: countdown live (`08:41`), bảng giá & chính sách hủy, banner đổi giá (`price_changed !== "none"`) và vượt ngân sách (`over_budget`), **giữ `ConfirmDialog` xác nhận lần 2** trước `approve` + `confirm`, giữ retry cùng `idempotency_key` khi mất mạng.
  - `BK-03`: thẻ xác nhận thành công, lịch sử đặt chỗ (`testID="booking-record"`), nút `"Hủy đặt chỗ giả lập"` đi qua `ConfirmDialog` + `approve(cancel)` + `cancel`.
- **`INC-01..04` (`IncidentReportScreen`):**
  - Stepper rõ ràng, lưới 5 loại sự cố (`incident-type-*`, giữ `"Vấn đề khác"` không bịa ô text tự do), chọn ngày (`incident-day-*`) + chọn slot (`incident-slot-*`, khóa slot đã hoàn tất), banner bảo vệ hoạt động đã xong & đặt chỗ đã xác nhận.
  - Giữ trạng thái đang tìm phương án có đồng hồ đếm & nút `"Hủy"` (`incident-cancel` abort request).
  - `INC-03`: thẻ phương án (`incident-option-*`) hiển thị diff thêm/bớt, cảnh báo thời tiết, `cost_delta_vnd` (hoặc `"Chưa xác minh"`), khóa chọn nếu `requires_booking_change` hoặc `!validation.is_valid`; giữ `"Tiếp tục sau"` (`resumeIncident` khi quay lại), bước xác nhận rõ ràng (`incident-next-confirm` → `incident-confirm`), xử lý 409 OCC & `incident-replan-entry`.
  - `INC-04` (`incident-done`): thẻ hoàn tất xanh lá, danh sách 3 bước đã hoàn tất, nút `"Xem lịch trình"` + `"Tối ưu lại lịch trình"`.
- **`CMP-01` (`TripCompanionScreen` + `ThinkingSteps` + `CompanionComposer` + `CompanionMessage`):**
  - Topbar có nút lịch mở `ItineraryResult`; thẻ hero 120px bo 32px `"Điểm tiếp theo"` có ảnh thật (`loadDestinationCatalog`) + nút điều hướng.
  - Transcript đảo ngược (`companion-transcript`) có avatar trợ lý (`smart_toy`), thẻ tiến trình thật `ThinkingSteps` (xanh lá xong / xanh dương đang chạy), nút hành động an toàn (`open_itinerary_day`, `open_slot`), modal `Sources` lọc URL `http/https`, nút `"Gửi lại"` cho lượt bị dừng/lỗi.
  - Composer (`companion-composer`): chip gợi ý nhanh, nút micro STT (`VoiceInputButton`, không tự gửi), nút Gửi (`companion-send`) đổi thành Dừng (`companion-stop`) khi đang chạy. Giữ trọn vẹn polling/backoff/pause-on-background của `useCompanionRun`.
- **`TRC-01` (`TraceSummaryScreen` + `TraceRunSummary`):**
  - Thẻ chọn chuyến đi (nút `"Đổi"` khi mở từ Profile), filter chips theo run/nhóm, card mỗi run có `run_id` font mono + badge trạng thái + 3 info tiles (số bước, thời lượng thật, chi phí hoặc `"Chưa xác minh"`) + timeline dọc (không dùng border-left).
  - Banner mist `"Chỉ hiển thị bản tóm tắt đã che dữ liệu riêng tư."`, thông báo `summary.truncated`, phân trang `"Tải thêm tiến trình"`, và hỗ trợ cả `TraceRunSummary` khi truyền `runId`.

**Checklist:**
- [x] Mở rộng tests cho booking (giá `null`, giá đổi 409, retry idempotency, cancel approval), incident (resume pending, cancel abort, booking/validation gates, OCC), companion (stop/retry/sources/actions), trace (empty/pagination/redaction/truncated).
- [x] Redesign `BookingScreen` khớp `BK-01`, `BK-02`, `BK-03`.
- [x] Redesign `IncidentReportScreen` khớp `INC-01..04`.
- [x] Redesign `TripCompanionScreen` và toàn bộ components trong `src/features/trip_companion/` khớp `CMP-01`.
- [x] Redesign `TraceSummaryScreen` và `TraceRunSummary` khớp `TRC-01`.
- [x] Chạy tests liên quan (`BookingScreen`, `IncidentReportScreen`, `TripCompanionScreen`, `TripCompanionComponents`, `useCompanionRun`, `TraceSummaryScreen` — 6/6 suites, 66/66 tests), `typecheck`, `lint`, `api:check-generated`.
- [x] Tick `[x]` Task 6 và commit dưới tên người dùng (không coauthor).
- [x] Review lại Task 6 so với `05-on-trip.html`: bỏ ảnh khách sạn/điểm đến giả (BK icon tile, CMP dùng `VerifiedImage` fallback theo category), bỏ đoán tên chỗ nghỉ theo giá, CTA dính đáy bằng `ActionDock` (`.dock` / `.dock.white`) cho BK-01..03 và INC-01..04, topbar căn giữa + stepper full-width cho INC, card phương án INC-03 dạng danh sách thay đổi (bỏ/thêm/dời), INC-04 `"Xem lịch trình"` + nút chữ `"Tối ưu lại lịch trình"`, avatar `smart_toy` cho tin nhắn trợ lý, TRC-01 dạng card theo run (run id mono, badge, 3 info tiles, timeline) với thẻ chuyến đi có `"Đổi"` và banner che dữ liệu ở cuối.

---

## Task 7: `06-guide.html` — Cẩm nang, Hỏi đáp, Quyền vị trí & Thuyết minh (`GD-01..02`, `NAR-01..03`)

**Files:**
- Modify: `apps/mobile/src/features/guide/screens/{GuideListScreen,GuideDetailScreen,NarrationChatScreen,NarrationReaderScreen}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/guide/components/{GuideLanguageSwitch,NarrationPlayer,NarrationSources,ChatPlanProgressBanner,PlanMemoryRow}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/trip/components/PoiDetailContent.{tsx,styles.ts}`
- Tests: `tests/GuideListScreen.test.tsx`, `tests/GuideDetailScreen.test.tsx`, `tests/PoiDetailContent.test.tsx`, `tests/NarrationReaderScreen.test.tsx`, `tests/NarrationChatPlanning.test.tsx`, `tests/ChatPlanBoundaries.test.tsx`, `tests/ChatPlanClarification153.test.tsx`, `tests/ChatPlanLocalization155.test.tsx`, `tests/ChatPlanBackgroundJobs.test.tsx`, `tests/PlanMemoryRow.test.tsx`, `tests/VoiceInput.test.tsx` + E2E `e2e/narration-chat.spec.ts`, `e2e/narration-reader.spec.ts`, `e2e/chat-plan-creation.spec.ts`

**Chi tiết thiết kế & logic cần giữ:**
- **`GD-01` (`GuideListScreen` + `GuideLanguageSwitch`):**
  - Header `"Cẩm nang"` + segmented `VI/EN` (`guide-language-toggle`), search pill có nút xóa `X` + toggle lọc loại (`tune`), chip điểm đến & danh mục, card xanh gradient `"Hỏi đáp địa điểm"` (`auto_awesome`), lưới 2 cột `FlatList` (`guide-flat-list`) ảnh 210px bo 24px có caption box trắng dưới đáy.
  - Giữ fallback chain (`ready` → `basic` → `demo` → `RetryState`), cảnh báo `partial`, tìm kiếm không dấu, empty state có nút `"Xoá bộ lọc"` và toàn bộ `testID="guide-*"`.
- **`GD-02` (`GuideDetailScreen` + `PoiDetailContent`):**
  - Ảnh hero full-bleed 340px + nút Back kính trái + `GuideLanguageSwitch` (`guide-detail-language`) kính phải + FAB Play xanh 64px (`guide-play-button`) nổi đè mép dưới phải.
  - Tiêu đề, mô tả, 3 `FactBadge` trung thực (`poi-fact-hours`, `poi-fact-price`, `poi-fact-duration` — thiếu → `"chưa xác minh"`) + badge `"Có nguồn"`, ảnh credit (`Ảnh: © ...`), các mục nội dung collapsible (`Xem thêm`/`Thu gọn`), thẻ tối `"Thuyết minh"` (`guide-narrate-button`), hàng `"Đặt câu hỏi về địa điểm"`, danh sách `"Nguồn tham khảo"` mở link + hiện license.
- **`NAR-01` & `NAR-02` (`NarrationChatScreen` + `NarrationSources` + `ChatPlanProgressBanner` + `PlanMemoryRow`):**
  - Topbar (`narration-more`), thẻ ngữ cảnh địa điểm ghim trên đầu (ảnh 48px + nút `"Đổi"` mở scope sheet).
  - Transcript (`narration-transcript`): bong bóng người dùng xanh `#2563EB`, bong bóng trợ lý trắng có avatar `smart_toy`, inline citation pills `[1]`, chip nguồn mở modal `NarrationSources`, trạng thái 10 bước polling thật (`stageLabels`), phân biệt rõ lỗi thiếu bằng chứng / provider / timeout / clarification.
  - Giữ toàn bộ tính năng nâng cao: `chatIntent` (`auto` vs `knowledge`), `plan_proposal` approve/cancel (`chat-plan-approve-*`), `PlanBoardCard`, `useChatPlanJobs` + `ChatPlanProgressBanner` (`chat-plan-bg-*`), `PlanMemoryRow` (`plan-memory-row`) & `MemorySuggestionDialog`, archived banner + khôi phục, STT draft-only (`VoiceInputButton`, không tự gửi).
  - `NAR-02` (Bottom sheet vị trí 3 bước): giữ đủ `consent` → `locating` → `results` (tối đa 5 POI gần nhất tính Haversine on-device, cảnh báo `> 50 km`, không lưu/gửi tọa độ); từ chối chuyển mượt sang chọn thủ công trong scope sheet.
- **`NAR-03` (`NarrationReaderScreen` + `NarrationPlayer`):**
  - Topbar, segmented `"Ngắn"` / `"Chi tiết"`, đổi ngôn ngữ `Tiếng Việt` / `English`, badge `"Có trích dẫn nguồn"`, chữ đọc `reading` 18/30px có citation pill, section `"Nguồn"`, nút `"Hỏi thêm về <POI>"`.
  - **Giữ nút `"Tạo thuyết minh"` thủ công** (không tự gọi API trả phí khi mở màn), guard lệch ngôn ngữ và trạng thái `"Chưa đủ bằng chứng"`.
  - Floating dark player (`#0F172A`, bo 32px): nút Play/Pause xanh 52px, tiến trình thật (từ `onBoundary`/chunk completion, không bịa giây giả), nút `"Nghe lại"`, pill tốc độ (`1.0×`) + mở modal chọn giọng/tốc độ lọc đúng ngôn ngữ.

**Checklist:**
- [ ] (Mới thêm test hồi quy cho NarrationChat và cập nhật test theo UI mới; chưa mở rộng cho GuideList/GuideDetail/NarrationReader) Mở rộng tests cho `GuideList` (partial error, fallback `basic`/`demo`), `GuideDetail` (null hours/price, corpus collapse), `NarrationChat` (từ chối vị trí, STT draft-only, citation, chat-plan jobs, memory row), `NarrationReader` (manual generate, lệch ngôn ngữ, thiếu giọng TTS).
- [x] Redesign `GuideListScreen`, `GuideLanguageSwitch`, `GuideDetailScreen`, `PoiDetailContent` khớp `GD-01`, `GD-02`.
- [x] Redesign `NarrationChatScreen`, `NarrationSources`, `ChatPlanProgressBanner`, `PlanMemoryRow` và 3 sheets (`scope`, `location`, `settings`) khớp `NAR-01`, `NAR-02`.
- [x] Redesign `NarrationReaderScreen` và `NarrationPlayer` khớp `NAR-03`.
- [ ] (Đã chạy unit tests liên quan + lint/typecheck/`api:check-generated`/secret scan; **chưa** chạy E2E và chưa so ảnh Android) Chạy tests liên quan, `bun run test:e2e -- e2e/narration-chat.spec.ts`, `bun run test:e2e -- e2e/narration-reader.spec.ts`, `bun run test:e2e -- e2e/chat-plan-creation.spec.ts`, cổng kiểm tra chung và so ảnh `GD-01..02`, `NAR-01..03` trên Android.
- [x] Tick `[x]` Task 7 và commit dưới tên người dùng (không coauthor).
- [x] Sửa giật màn Hỏi đáp khi câu trả lời về: giữ bong bóng câu hỏi tới khi lịch sử đã lưu thay thế (trước đây xoá sớm rồi chờ tải lịch sử → co rồi giãn), chỉ `scrollToEnd` khi nội dung thật sự tăng, bỏ `removeClippedSubviews`, không đổi state `plan_progress` khi polling không có gì mới; có test hồi quy.

---

## Task 8: `07-sessions.html` — Danh sách hội thoại (`SES-01`, `SES-02`) & Màn chi tiết

**Files:**
- Modify: `apps/mobile/src/features/conversation/screens/{AgentSessionsScreen,AgentSessionDetailScreen,TripAssistantScreen}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/conversation/components/ChatParts.{tsx,styles.ts}` (nếu dùng)
- Tests: `tests/ConversationScreens.test.tsx`, `tests/TripAssistantScreen.test.tsx`

**Chi tiết thiết kế & logic cần giữ:**
- **`SES-01` & `SES-02` (`AgentSessionsScreen`):**
  - Header `"Hội thoại"`, sửa lỗi chính tả subtitle `"…cùng chuyến đi"` (hiện đang thiếu chữ `i`), segmented `"Đang hoạt động"` / `"Đã lưu trữ"`.
  - Card phiên trắng bo 24px: icon tile 48px theo loại (`smart_toy` xanh dương cho `trip_companion`, `menu_book` lagoon cho hỏi đáp địa điểm, `forum` cho cuộc trò chuyện chung), mốc thời gian tương đối, tóm tắt 1 dòng, badge điểm đến (không bịa tên chuyến nếu API không trả `trip_title`).
  - Nút extended FAB `"Hội thoại mới"` (giữ `testID="sessions-create"`).
  - Floating dark undo snackbar khi lưu trữ (`"Đã lưu trữ hội thoại"` + `"Hoàn tác"`).
  - Tab `"Đã lưu trữ"` (`SES-02`): banner hướng dẫn nhấn giữ để khôi phục, card làm mờ (`opacity: 0.75`), bottom sheet xác nhận `"Khôi phục hội thoại?"` (giữ xử lý 409 conflict cho `trip_companion` và chặn mở `trip_companion` đã lưu trữ).
  - Giữ pagination cursor + cycle detection, focus refresh (`1000ms`), demo fallback (`DemoBanner`), routing theo `kind`, và song ngữ VI/EN.
- **`AgentSessionDetailScreen` & `TripAssistantScreen`:**
  - Rà soát sau khi Task 7 hoàn tất (cả hai đều bọc `NarrationConversation`), đảm bảo header, back, history/new hoạt động đồng nhất theo bộ kit mới.

**Checklist:**
- [x] Mở rộng tests cho `AgentSessionsScreen` (routing theo kind, archived `trip_companion` read-only, archive + undo, restore confirmation + 409 conflict, pagination).
- [x] Redesign `AgentSessionsScreen` khớp `SES-01`, `SES-02` (sửa typo subtitle, thêm restore confirmation sheet & floating undo snackbar, giữ `testID="sessions-create"`).
- [x] Kiểm tra hiển thị `AgentSessionDetailScreen` và `TripAssistantScreen` theo kit mới.
- [ ] (Đã chạy tests liên quan + lint/typecheck/`api:check-generated`; **chưa** so ảnh Android) Chạy tests liên quan, cổng kiểm tra chung và so ảnh `SES-01`, `SES-02` trên Android.
- [x] Tick `[x]` Task 8 và commit dưới tên người dùng (không coauthor).
- Ghi chú: hai màn chi tiết đều bọc `NarrationConversation` (đã theo kit ở Task 7); xoá `AgentSessionDetailScreen.styles.ts` và `TripAssistantScreen.styles.ts` vì không còn được dùng. Tab "Đang hoạt động" vẫn giữ dòng gợi ý nhỏ "Nhấn giữ … để lưu trữ" vì app dùng nhấn giữ thay cho thao tác vuốt trong mockup. Snackbar "Hoàn tác" tự ẩn sau 8 giây. Bổ sung ngoài mockup (theo yêu cầu người dùng): nhấn giữ hội thoại đang hoạt động mở sheet "Đổi tên" / "Lưu trữ"; đổi tên qua `updateAgentSession({ title })` (≤255 ký tự, không rỗng, server tự che dữ liệu nhạy cảm).

---

## Task 9: `08-profile.html` — Hồ sơ, Sở thích đã nhớ, Đề xuất lưu & Quyền riêng tư (`PRO-01..04`)

**Files:**
- Modify: `apps/mobile/src/features/profile/screens/{ProfileScreen,MemoryListScreen,PrivacyCenterScreen}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/profile/components/{MemorySuggestionDialog,CreateMemoryForm,MemoryValueEditor,SettingsRow,ConfirmDialog}.{tsx,styles.ts}`
- Modify: `apps/mobile/src/features/demo/components/DemoSurfaceCatalog.{tsx,styles.ts}`
- Tests: `tests/ProfileScreen.test.tsx`, `tests/MemoryPrivacyScreens.test.tsx`, `tests/MemorySuggestionDialog.test.tsx`

**Chi tiết thiết kế & logic cần giữ:**
- **`PRO-01` (`ProfileScreen` + `DemoSurfaceCatalog`):**
  - Header `"Hồ sơ"` + nút `settings` (mở Personal Info modal).
  - Card danh tính xanh gradient bo 32px: avatar trắng, tên, email, nút kính `edit` (mở Personal Info modal), 3 ô stat kính mờ (`chuyến đi`, `sở thích`, `điểm đến` — hiện `"—"` khi chưa tải được, không bịa `0`).
  - Nhóm `"Cá nhân hóa"`: `"Sở thích đã ghi nhớ"` (kèm badge số lượng khi tải được), `"Ngân sách mặc định"` (mở Personal Info modal), `"Ngôn ngữ"` (segmented `VI/EN` inline gọi `api.updateProfile({ locale })` có loading/error handling).
  - Nhóm `"Bảo mật & minh bạch"`: `"Quyền riêng tư"`, `"Minh bạch hệ thống"`, và `DemoSurfaceCatalog` (`testID="demo-surface-catalog"`, styling gọn như nhóm menu có badge `"Demo"` và vẫn mở rộng xem danh sách bề mặt API/Demo).
  - Nút outline đỏ `"Đăng xuất"`. Giữ nguyên Personal Info modal (tên, ngân sách nguyên ≥0, nhóm sở thích động `preferences_json`) và các trạng thái loading/unavailable/unauthorized.
- **`PRO-02` (`MemoryListScreen` + `CreateMemoryForm` + `MemoryValueEditor`):**
  - Topbar (`"N MỤC"` / `"Sở thích đã ghi nhớ"` + nút `+` xanh mở `CreateMemoryForm`), banner info thời hạn 90/30 ngày, filter chips (`Tất cả`, `Ăn uống`, `Di chuyển`, `Sức khỏe`).
  - Thẻ memory bo 24px; mục nhạy cảm dùng nền `alert-wash` (`#FEE2E2`) + icon `lock` + chữ đỏ `alert-red`.
  - Giữ chạm mở rộng chi tiết (`Phạm vi`, `Nguồn`, `Độ nhạy cảm`, `Hết hạn`) + nút `Sửa` (`MemoryValueEditor` inline) / `Xóa` (`memory-delete-confirm`), dialog đồng ý riêng khi sửa mục nhạy cảm (`memory-consent`), `CreateMemoryForm` (`memory-create-form`, `memory-create-consent`), deep-link `proposalIds`, OCC `expected_updated_at` (409/404 reload), và isolation theo `identity.email`.
- **`PRO-03` (`MemorySuggestionDialog`):**
  - Chuyển sang bottom sheet bo trên 32px (`testID="memory-suggestion-dialog"`, `ScrollView`, `accessibilityViewIsModal`), icon tile `psychology`, thẻ tóm tắt sở thích (nền `alert-wash` nếu nhạy cảm), ghi chú thời hạn 30/90 ngày.
  - **Không tạo checkbox giả đổi scope** — hiển thị phạm vi thật từ `proposal.scope`/`destination_id` và giữ đủ 3 hành động theo `available_actions` (`Đồng ý lưu`, `Chỉ dùng cho chuyến này` khi có `trip_only`, `Không lưu`).
  - **Giữ đầy đủ** hàng đợi đề xuất + auto-expire timer, bước xác nhận thứ 2 cho thông tin nhạy cảm (`consenting`), chọn mục thay thế khi có `conflicting_memories`, callback `onDecision`, và nút thoát `"Đóng đề xuất"` khi lỗi.
- **`PRO-04` (`PrivacyCenterScreen`):**
  - Topbar `"Quyền riêng tư"`, 3 section cards bo 32px (`Vị trí` có badge xanh `"Hỏi trước: đang bật"` + banner mist không lưu tọa độ; `Thông tin nhạy cảm`; `Dữ liệu` có 2 info tiles `90 ngày` / `30 ngày` + **hiển thị `savedCount` thật** + nút outline đỏ `"Xóa toàn bộ sở thích"`).
  - Dialog xác nhận giữa màn hình (`ConfirmDialog`) với icon đỏ `delete_forever`, giữ nguyên vòng lặp `deleteMemory` tuần tự + truy vấn lại `listAllMemory` để xác minh số lượng còn lại + thông báo partial failure.

**Checklist:**
- [x] Mở rộng tests cho `ProfileScreen` (ngân sách sai/đúng, đổi ngôn ngữ inline có lỗi, `DemoSurfaceCatalog`), `MemoryListScreen` (OCC 409, sensitive edit consent, create form), `MemorySuggestionDialog` (2-step sensitive consent, conflict replacement, `trip_only`, expire), `PrivacyCenterScreen` (xóa toàn bộ + re-verify).
- [x] Redesign `ProfileScreen`, `SettingsRow`, `DemoSurfaceCatalog` khớp `PRO-01`.
- [x] Redesign `MemoryListScreen`, `CreateMemoryForm`, `MemoryValueEditor` khớp `PRO-02`.
- [x] Redesign `MemorySuggestionDialog` khớp `PRO-03`.
- [x] Redesign `PrivacyCenterScreen` và `ConfirmDialog` khớp `PRO-04`.
- [ ] (Đã chạy tests liên quan + lint/typecheck/`api:check-generated`; **chưa** so ảnh Android, font scale 1.3) Chạy tests liên quan, cổng kiểm tra chung và so ảnh `PRO-01..04` trên Android (gồm font scale 1.3 & thao tác hủy).
- [x] Tick `[x]` Task 9 và commit dưới tên người dùng (không coauthor).
- Ghi chú: ngôn ngữ đổi inline (bỏ modal ngôn ngữ); thông tin cá nhân mở từ nút `settings` trên header và nút `edit` kính trên card danh tính (bỏ hàng "Thông tin cá nhân" vì mockup không có). `DemoSurfaceCatalog` thành hàng "Tính năng đang thử" có badge Demo trong nhóm Bảo mật & minh bạch, phụ đề ghi số thật (API/Demo) thay cho "Chưa có backend". Công tắc vị trí giả ở PRO-04 thay bằng badge "Hỏi trước: đang bật" (không phải control). `ConfirmDialog` dùng chung đổi sang `.dialog` (nút chính ở trên) nên Booking/Memory/Privacy đều đổi theo. Thêm biến thể nút `dangerOutline`.

---

## Task 10: Màn hình phụ, Kiểm kê toàn app, E2E & Nghiệm thu 100%

**Files:**
- Review/Modify: `apps/mobile/src/features/status/screens/StatusScreen.{tsx,styles.ts}`, `apps/mobile/App.tsx`, `docs/design/interface.md`
- Tests: Toàn bộ Jest suite + Playwright E2E (`e2e/rc-journey.spec.ts`) + `./scripts/check-secrets.sh`

**Checklist:**
- [ ] Rà soát và restyle `StatusScreen` cùng mọi modal/sheet/trạng thái phụ chưa có khung HTML riêng theo `DESIGN.md` & `09-kit.html` (giữ nguyên 5 trạng thái & accessibility labels).
- [ ] Kiểm kê 100% route trong `App.tsx` và `AuthNavigator.tsx`, lập bảng đối chiếu cuối cùng xác nhận không route/state nào bị bỏ sót.
- [ ] Review `git diff` để xác nhận **không thay đổi** API, DTO, `src/api/generated/schema.ts`, hooks/state/validator nghiệp vụ (ngoài Onboarding `Welcome` và fix bug nhỏ đã ghi nhận như 401 logout / `onBack` / typo).
- [ ] Chạy đầy đủ cổng kiểm tra:
  - `./scripts/check-secrets.sh`
  - `cd apps/mobile && bun run lint && bun run typecheck && bun run api:check-generated && bun run test`
  - `cd apps/mobile && bun run test:e2e -- e2e/rc-journey.spec.ts`
- [ ] Kiểm thử toàn hành trình trên Android: `OB-01..04` → `Login`/`Register` → `Home` → `CreateTrip` → `TripBasic` → `TripSuggestions` → `TripProfileSummary` → `PlanGenerating` → `ItineraryResult` + `Save/3 Reviewers` + `PoiDetail` + `Map` + `Edit/Replan` → `Booking` → `Incident` → `Companion` → `Trace` → `Guide` + `NarrationChat` + `NarrationReader` → `Sessions` → `Profile` + `Memory` + `Privacy`. Kiểm tra offline/401/409/timeout, font scale 1.3, VI/EN, bàn phím, Android Back và smoke Web/iOS.
- [ ] Cập nhật `docs/design/interface.md` phản ánh đúng luồng Onboarding `Welcome` và giao diện mới (không sửa `docs/requirement.md`).
- [ ] Tick `[x]` Task 10 và commit cuối dưới tên người dùng (không coauthor).
- [x] (Theo yêu cầu người dùng 13/12/2026, ưu tiên hiệu suất FE thay cho chỉnh UI theo HTML) Rà soát hiệu suất: cache danh mục POI dùng chung theo API client (`fetchPoiCatalog`) cho Home/Kế hoạch/Tổng quan/Lịch trình/Sửa lịch trình/Hỏi đáp/Form sở thích/Cẩm nang; memo `UiLanguageContext`; chỉ tải lại ngôn ngữ hồ sơ khi đổi người dùng (không theo refresh token); bỏ tải trùng khi mount và làm mới ngầm sở thích lập kế hoạch khi quay lại `TripProfileSummary`; tách bộ đếm 1 giây ở `PlanGenerating`/`IncidentReport` vào component lá; làm mới cảnh báo/tóm tắt chuyến tại chỗ ở `ItineraryResult` (không xoá banner); bỏ dòng thời lượng trùng trong `PoiDetailSheet`; sửa 4 test cũ lệch hành vi đã chốt → `bun run test` 746/746, lint/typecheck/`api:check-generated` sạch. Giữ nguyên `MemoryListScreen` unmount khi mất focus (cố ý vì quyền riêng tư, có test).
