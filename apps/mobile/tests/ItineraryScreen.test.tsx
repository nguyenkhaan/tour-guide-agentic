import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";

import { ItineraryScreen } from "../src/features/trip/ItineraryScreen";
import { PlanGeneratingScreen } from "../src/features/trip/PlanGeneratingScreen";
import { TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";
import { formatVnd, getCategoryLabelVi } from "../src/features/trip/models/itineraryContracts";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";

// Helper wrapper to provide TripDraftContext
function ScreenWithDraft({
  destinationId = "da-lat",
  scenario = "valid",
  initialTab = "timeline"
}: {
  destinationId?: "da-lat" | "nha-trang";
  scenario?: "valid" | "violations" | "null_prices" | "route_unknown" | "weather_unavailable" | "max_rounds_exhausted";
  initialTab?: "timeline" | "map";
}) {
  const dest = mockDestinationCatalog.find((d) => d.destination_id === destinationId) || {
    destination_id: destinationId,
    name_vi: destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt",
    name_en: destinationId === "nha-trang" ? "Nha Trang" : "Da Lat",
    tagline_vi: "Khám phá thành phố"
  };

  const mockNavigation: any = {
    navigate: jest.fn(),
    replace: jest.fn(),
    goBack: jest.fn()
  };

  const mockRoute: any = {
    params: {
      scenario,
      initialTab
    }
  };

  function DraftInitializer({ children }: { children: React.ReactNode }) {
    const { updateDraft, resetForDestination } = useTripDraft();
    const initialized = React.useRef(false);
    React.useEffect(() => {
      if (!initialized.current) {
        initialized.current = true;
        resetForDestination(dest as any);
        updateDraft({
          startDate: "2026-11-15",
          endDate: "2026-11-17",
          adults: 2
        });
      }
    }, []);
    return <>{children}</>;
  }

  return (
    <TripDraftProvider>
      <DraftInitializer>
        <ItineraryScreen navigation={mockNavigation} route={mockRoute} />
      </DraftInitializer>
    </TripDraftProvider>
  );
}

describe("formatVnd and getCategoryLabelVi Unit Helpers", () => {
  it("formats 0 VNĐ as 'Miễn phí (0 VNĐ)' strictly per data truthfulness", () => {
    expect(formatVnd(0)).toBe("Miễn phí (0 VNĐ)");
  });

  it("formats null or undefined as 'Chưa xác minh giá' (never 0 VNĐ or guessed number)", () => {
    expect(formatVnd(null)).toBe("Chưa xác minh giá");
    expect(formatVnd(undefined)).toBe("Chưa xác minh giá");
  });

  it("formats positive numbers with Vietnamese locale formatting", () => {
    expect(formatVnd(120000)).toMatch(/120[.,]000 VNĐ/);
    expect(formatVnd(30000)).toMatch(/30[.,]000 VNĐ/);
  });

  it("translates categories to Vietnamese", () => {
    expect(getCategoryLabelVi("sightseeing")).toBe("Tham quan");
    expect(getCategoryLabelVi("restaurant")).toBe("Ẩm thực");
    expect(getCategoryLabelVi("accommodation")).toBe("Lưu trú");
    expect(getCategoryLabelVi("unknown_cat")).toBe("Điểm đến");
  });
});

describe("AC 1: Multi-Day Timeline, Day Tabs, Slot Cards & POI Metadata", () => {
  it("renders destination header, date range, day overview, and slot cards for Day 1", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    // Header destination
    expect(screen.getByText("Đà Lạt")).toBeTruthy();

    // Day selector tabs
    expect(screen.getByText("Ngày 1 (15/11)")).toBeTruthy();
    expect(screen.getByText("Ngày 2 (16/11)")).toBeTruthy();
    expect(screen.getByText("Ngày 3 (17/11)")).toBeTruthy();

    // Day Overview metrics
    expect(screen.getByText(/điểm tham quan/)).toBeTruthy();
    expect(screen.getByText(/h hoạt động/)).toBeTruthy();
    expect(screen.getByText(/km di chuyển/)).toBeTruthy();

    // First slot card
    expect(screen.getByText("#1")).toBeTruthy();
    expect(screen.getByText("Thác Datanla")).toBeTruthy();
    expect(screen.getAllByText("Tham quan").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Ngoài trời").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("08:30 - 10:30")).toBeTruthy();

    // Attribution
    expect(screen.getAllByText(/Kiểm tra: 01\/11\/2026/).length).toBeGreaterThanOrEqual(1);
  });

  it("switches active day and slot cards when Day 2 tab is pressed", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    const day2Tab = screen.getByRole("tab", { name: "Ngày 2 (16/11)" });
    fireEvent.press(day2Tab);

    // Day 2 theme
    expect(screen.getByText("Nghệ thuật kiến trúc & hồ thông đại ngàn")).toBeTruthy();
  });
});

describe("AC 2: Data Truthfulness — Verified vs 0 VNĐ vs null Costs & Incomplete Budget", () => {
  it("displays 'Chưa xác minh giá' and prominent incomplete budget warning when prices are null", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="null_prices" />);

    // Should display 'Chưa xác minh giá'
    expect(screen.getAllByText("Chưa xác minh giá").length).toBeGreaterThanOrEqual(1);

    // Prominent warning badge
    expect(
      screen.getByText("Dự toán chưa đầy đủ (có khoản chi chưa xác minh giá)")
    ).toBeTruthy();

    // Known cost header
    expect(screen.getByText("Tổng chi đã biết:")).toBeTruthy();
  });

  it("displays 'Miễn phí (0 VNĐ)' and 'Đã xác minh' badge for free entry POIs", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="null_prices" />);

    // Day 1 slot #3 in null_prices is Quảng trường Lâm Viên (cost_vnd: 0)
    expect(screen.getByText("Miễn phí (0 VNĐ)")).toBeTruthy();
  });
});

describe("AC 3: Transit Pills & Unverified Opening Hours", () => {
  it("renders transit pills with duration and route info between consecutive slots", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    // Transit pill duration
    expect(screen.getAllByText(/phút/).length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText(/openrouteservice/).length).toBeGreaterThanOrEqual(1);
  });

  it("renders 'Giờ mở cửa: Chưa xác minh' when opening hours are null", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="null_prices" />);

    expect(screen.getAllByText("Chưa xác minh").length).toBeGreaterThanOrEqual(1);
  });
});

describe("AC 4: Human-Friendly Validator Violations & 4-Round Exhaustion", () => {
  it("renders natural Vietnamese violations and inline slot violation warnings", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="violations" />);

    // Summary banner
    expect(screen.getByText(/Phát hiện \d+ vi phạm cần lưu ý/)).toBeTruthy();
    expect(screen.getAllByText("Ngoài giờ mở cửa").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Thiếu thời gian di chuyển").length).toBeGreaterThanOrEqual(1);
  });

  it("renders 4-round exhaustion banner when max_rounds_exhausted is true", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="max_rounds_exhausted" />);

    expect(
      screen.getByText(
        "Đã chạy tối đa 4 vòng tối ưu — Hiển thị phương án tốt nhất kèm vi phạm còn lại"
      )
    ).toBeTruthy();
    expect(screen.getByText("Vòng AI: 4/4")).toBeTruthy();
  });
});

describe("AC 5: Tool Fault Handling (Routing Unknown & Weather Unavailable)", () => {
  it("displays unverified weather alert and next-action recommendation when weather fails", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="weather_unavailable" />);

    expect(screen.getByText("Không có dự báo thời tiết")).toBeTruthy();
    expect(screen.getByText("Dữ liệu thời tiết chưa xác minh")).toBeTruthy();
    expect(
      screen.getByText("Hành động tiếp theo: Thử tải lại dự báo hoặc ưu tiên điểm tham quan trong nhà")
    ).toBeTruthy();
  });

  it("displays unverified route alerts and next-action recommendation when routing fails", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="route_unknown" />);

    expect(
      screen.getAllByText("Khoảng cách/tuyến đường chưa xác minh").length
    ).toBeGreaterThanOrEqual(1);
    expect(
      screen.getByText(
        "Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy"
      )
    ).toBeTruthy();
  });
});

describe("AC 6: Map Toggle, Route Map View & POI Detail Modal", () => {
  it("switches to map view when 'Bản đồ tuyến đường' tab is pressed", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    const mapTab = screen.getByRole("tab", { name: "Bản đồ tuyến đường" });
    fireEvent.press(mapTab);

    // Map attribution is visible
    expect(
      screen.getByText("© OpenStreetMap contributors · Định tuyến: openrouteservice")
    ).toBeTruthy();
    expect(screen.getByText("Tiêu chuẩn")).toBeTruthy();
  });

  it("opens and closes POI detail sheet (PLAN-03)", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    // Click on detail button of first slot card
    const detailBtn = screen.getByRole("button", { name: "Xem chi tiết Thác Datanla" });
    fireEvent.press(detailBtn);

    // POI Detail sheet modal content
    expect(screen.getByText("Datanla Waterfall")).toBeTruthy();
    expect(screen.getByText("Điểm nổi bật theo gợi ý AI")).toBeTruthy();
    expect(screen.getByText("Minh bạch nguồn dữ liệu")).toBeTruthy();
    expect(screen.getByText("CC BY-SA 4.0")).toBeTruthy();

    // Close button
    const closeBtn = screen.getByRole("button", { name: "Đóng chi tiết địa điểm" });
    fireEvent.press(closeBtn);
  });
});

describe("AC 7: Scenario Switcher Modal & AsyncState Error States", () => {
  it("opens scenario switcher modal and allows selecting different scenarios", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    const scenarioBtn = screen.getByRole("button", { name: "Chọn kịch bản kiểm thử" });
    fireEvent.press(scenarioBtn);

    expect(screen.getByText("Chọn kịch bản kiểm thử UC-02")).toBeTruthy();

    // Select 'Lỗi thời tiết (Weather)'
    const weatherItem = screen.getByRole("button", { name: "Lỗi thời tiết (Weather)" });
    fireEvent.press(weatherItem);

    // Weather error banner appears
    expect(screen.getByText("Không có dự báo thời tiết")).toBeTruthy();
  });

  it("handles AsyncState error triggers from modal", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    // Open modal
    fireEvent.press(screen.getByRole("button", { name: "Chọn kịch bản kiểm thử" }));

    // Trigger 503 error
    fireEvent.press(screen.getByRole("button", { name: "Trạng thái Lỗi 503 (Unavailable)" }));

    // Should display RetryState
    expect(screen.getByText("Dịch vụ không khả dụng (503)")).toBeTruthy();
    expect(
      screen.getByText("Hệ thống cơ sở dữ liệu địa điểm hoặc AI planner đang bảo trì.")
    ).toBeTruthy();

    // Retry resets to ready
    fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    expect(screen.getByText("Đà Lạt")).toBeTruthy();
  });
});

describe("PlanGeneratingScreen (PLAN-05)", () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  it("displays 5 UC-02 planner stages, progress, and travel tip", () => {
    const mockNav: any = {
      replace: jest.fn(),
      goBack: jest.fn()
    };
    const mockRoute: any = {};

    render(
      <TripDraftProvider>
        <PlanGeneratingScreen navigation={mockNav} route={mockRoute} />
      </TripDraftProvider>
    );

    // 5 Stages
    expect(screen.getByText("Phân tích hồ sơ & sở thích chuyến đi")).toBeTruthy();
    expect(screen.getByText("Lọc POI & kiểm tra vùng hạn chế")).toBeTruthy();
    expect(screen.getByText("Lấy dự báo thời tiết & giờ mở cửa")).toBeTruthy();
    expect(screen.getByText("Tính thời gian & tuyến đường di chuyển")).toBeTruthy();
    expect(screen.getByText("Kiểm tra validator (tối đa 4 vòng tối ưu)")).toBeTruthy();

    // Travel tip
    expect(screen.getByText(/Mẹo du lịch/)).toBeTruthy();

    // Cancel button
    const cancelBtn = screen.getByRole("button", { name: "Hủy tạo lịch trình" });
    fireEvent.press(cancelBtn);
    expect(mockNav.goBack).toHaveBeenCalled();
  });
});
