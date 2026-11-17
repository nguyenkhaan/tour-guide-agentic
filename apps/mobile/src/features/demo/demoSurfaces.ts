import type { DemoSurface } from "./demoSurfaceTypes";

export const DEMO_UNAVAILABLE_COPY = "Dữ liệu minh hoạ, chưa kết nối máy chủ";

/**
 * One truthful map for the functions listed in docs/plans/chuc_nang_con_thieu_14-11-2026.md.
 * API entries point at real surfaces; demo entries never masquerade as API data.
 */
export const demoSurfaces: readonly DemoSurface[] = [
  { id: 1, title: "Chatbot đồng hành chuyến đi", surface: "TripAssistant", source: "api", route: "Kế hoạch > Hỏi AI", statusCopy: "Đã kết nối API" },
  { id: 2, title: "Thuyết minh địa điểm", surface: "GuideDetail", source: "api", route: "Cẩm nang > Chi tiết địa điểm", statusCopy: "Đã kết nối API" },
  { id: 3, title: "Nguồn và độ tin cậy", surface: "GuideDetail", source: "api", route: "Cẩm nang > Nguồn tham khảo", statusCopy: "Đã kết nối API" },
  { id: 4, title: "Quyền vị trí và gợi ý gần đây", surface: "PrivacyCenter", source: "demo", route: "Hồ sơ > Quyền riêng tư & dữ liệu", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 5, title: "Báo sự cố chuyến đi", surface: "IncidentReport", source: "demo", route: "Kế hoạch > Chuyến đi > Báo sự cố", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 6, title: "Chi tiết ảnh hưởng của sự cố", surface: "IncidentReport", source: "demo", route: "Kế hoạch > Chuyến đi > Báo sự cố", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 7, title: "Phương án điều chỉnh lịch trình", surface: "IncidentReport", source: "demo", route: "Kế hoạch > Chuyến đi > Báo sự cố", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 8, title: "Xác nhận phương án điều chỉnh", surface: "IncidentReport", source: "demo", route: "Kế hoạch > Chuyến đi > Báo sự cố", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 9, title: "Tiếp tục xử lý sự cố", surface: "IncidentReport", source: "demo", route: "Kế hoạch > Chuyến đi > Báo sự cố", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 10, title: "Xung đột dữ liệu và lỗi điều chỉnh", surface: "ItineraryResult", source: "api", route: "Kế hoạch > Lịch trình", statusCopy: "Đã kết nối API" },
  { id: 11, title: "Đặt chỗ giả lập", surface: "Booking", source: "hidden", route: "Ẩn mặc định", statusCopy: "Ẩn mặc định" },
  { id: 12, title: "Nhận xét riêng của các reviewer", surface: "ReviewSummary", source: "api", route: "Kế hoạch > Kết quả kiểm tra", statusCopy: "Đã kết nối API" },
  { id: 13, title: "Nhận xét theo ngày và địa điểm", surface: "ReviewSummary", source: "api", route: "Kế hoạch > Kết quả kiểm tra", statusCopy: "Đã kết nối API" },
  { id: 14, title: "Cảnh báo nghiêm trọng chưa giải quyết", surface: "TripAlertRow", source: "api", route: "Kế hoạch > Cảnh báo", statusCopy: "Đã kết nối API" },
  { id: 15, title: "Thiếu kết quả hoặc ý kiến bất đồng", surface: "ReviewSummary", source: "api", route: "Kế hoạch > Kết quả kiểm tra", statusCopy: "Đã kết nối API" },
  { id: 16, title: "Tóm tắt trace của hệ thống", surface: "TraceSummary", source: "demo", route: "Hồ sơ > Tiến trình xử lý", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 17, title: "Danh sách sở thích đã ghi nhớ", surface: "MemoryList", source: "demo", route: "Hồ sơ > Sở thích đã ghi nhớ", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 18, title: "Chi tiết phạm vi và hạn dùng memory", surface: "MemoryList", source: "demo", route: "Hồ sơ > Sở thích đã ghi nhớ > Chi tiết", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 19, title: "Thêm, sửa, xóa memory", surface: "MemoryList", source: "demo", route: "Hồ sơ > Sở thích đã ghi nhớ", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 20, title: "Đồng thuận lưu thông tin nhạy cảm", surface: "PrivacyCenter", source: "demo", route: "Hồ sơ > Quyền riêng tư & dữ liệu", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 21, title: "Sở thích áp dụng cho chuyến mới", surface: "MemoryList", source: "demo", route: "Hồ sơ > Sở thích đã ghi nhớ > Áp dụng cho chuyến mới", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 22, title: "Quyền riêng tư và quản lý dữ liệu", surface: "PrivacyCenter", source: "demo", route: "Hồ sơ > Quyền riêng tư & dữ liệu", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 23, title: "Đánh dấu hoạt động đã hoàn thành", surface: "ItineraryResult", source: "api", route: "Kế hoạch > Lịch trình", statusCopy: "Đã kết nối API" },
  { id: 24, title: "Cảnh báo chuyến đi", surface: "TripAlertRow", source: "api", route: "Kế hoạch > Cảnh báo", statusCopy: "Đã kết nối API" },
  { id: 25, title: "Tóm tắt sau chuyến đi", surface: "ItineraryResult", source: "api", route: "Kế hoạch > Tóm tắt chuyến đi", statusCopy: "Đã kết nối API" },
  { id: 26, title: "Xác nhận lưu sở thích từ hội thoại", surface: "MemoryList", source: "demo", route: "Hồ sơ > Sở thích đã ghi nhớ > Đề xuất từ hội thoại", statusCopy: DEMO_UNAVAILABLE_COPY },
  { id: 27, title: "Tiến trình xử lý của trợ lý", surface: "TripAssistant", source: "api", route: "Kế hoạch > Hỏi AI", statusCopy: "Đã kết nối API" }
];
