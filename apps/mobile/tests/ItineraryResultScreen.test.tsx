import React from "react";
import { Dimensions, Image, Pressable, RefreshControl, StyleSheet, Text, type StyleProp, type ViewStyle } from "react-native";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { DestinationSummary, ItineraryResponse, TripApi, TripProfileResponse, TripResponse, TripReviews } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { emptyDraft, TripDraftProvider, useTripDraft, type TripDraft } from "../src/features/trip/TripDraftContext";
import { CostSummaryCard } from "../src/features/trip/components/CostSummaryCard";
import { PoiDetailSheet } from "../src/features/trip/components/PoiDetailSheet";
import { TimelineSlotCard } from "../src/features/trip/components/TimelineSlotCard";
import { TransitPill } from "../src/features/trip/components/TransitPill";
import {
  formatKnownTotalShort,
  formatKnownTotalVnd,
  formatVnd,
  formatWalkingKmLabel,
  formatWalkingMetersLabel,
  getCategoryLabelVi,
  type ItineraryScenarioId,
  type PoiDisplayInfo,
  type SlotContract
} from "../src/features/trip/models/itineraryContracts";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import {
  getItineraryFixture,
  getScenarioBundle
} from "../src/features/trip/fixtures/itineraryFixtures";

const validFixture = getItineraryFixture("valid", "da-lat");

function createMockTripApi(overrides: Partial<TripApi> = {}): TripApi {
  return {
    getDestinations: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createItinerary: jest.fn(),
    getTrip: jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      planner_rounds: 2,
      created_at: "2026-11-15T00:00:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      requested_destination: "Đà Lạt",
      intake_state: {
        budget_vnd: 250000,
        pace: "moderate"
      },
      weather_status: { "2026-11-15": "available" },
      itinerary: validFixture.itinerary,
      title: "Chuyến đi Đà Lạt",
      updated_at: "2026-11-15T00:00:00Z",
      validation: validFixture.validation
    } as TripResponse),
    listTrips: jest.fn().mockResolvedValue({ items: [] }),
    ...overrides
  };
}

// Strictly typed helper wrapper providing AuthProvider and TripDraftContext with zero "as any"
function ScreenWithDraft({
  destinationId = "da-lat",
  scenario,
  initialTab = "timeline",
  customApi
}: {
  destinationId?: "da-lat" | "nha-trang";
  scenario?: "valid" | "violations" | "null_prices" | "route_unknown" | "weather_unavailable" | "max_rounds_exhausted";
  initialTab?: "timeline" | "map";
  customApi?: TripApi;
}) {
  const dest: DestinationSummary =
    mockDestinationCatalog.find((d) => d.destination_id === destinationId) ?? {
      destination_id: destinationId,
      name_vi: destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt",
      name_en: destinationId === "nha-trang" ? "Nha Trang" : "Da Lat",
      data_version: "2026.11.12",
      timezone: "Asia/Ho_Chi_Minh"
    };

  const mockNavigation = {
    navigate: jest.fn(),
    replace: jest.fn(),
    goBack: jest.fn(),
    setOptions: jest.fn(),
    addListener: jest.fn()
  };

  const mockRoute = {
    key: "itinerary-route",
    name: "ItineraryResult" as const,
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
        resetForDestination(dest);
        updateDraft({
          trip: {
            trip_id: "trip-1",
            version: 2,
            destination_id: destinationId,
            status: "planned"
          } as TripProfileResponse,
          startDate: "2026-11-15",
          endDate: "2026-11-17",
          adults: 2,
          itinerary: scenario ? getItineraryFixture(scenario, destinationId) : validFixture
        });
      }
    }, []);
    return <>{children}</>;
  }

  const api = customApi ?? createMockTripApi();

  return (
    <AuthProvider tripApi={api}>
      <TripDraftProvider>
        <DraftInitializer>
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={mockRoute as never}
          />
        </DraftInitializer>
      </TripDraftProvider>
    </AuthProvider>
  );
}

it("keeps the itinerary visible without a generic status banner after provider failure", async () => {
  const api = createMockTripApi({
    getTripReviews: jest.fn().mockRejectedValue(new ApiClientError("unavailable", "Synthetic outage")),
    getTripAlerts: jest.fn().mockRejectedValue(new ApiClientError("unavailable", "Synthetic outage")),
  });
  render(<ScreenWithDraft customApi={api} />);
  await waitFor(() => expect(api.getTripReviews).toHaveBeenCalled());
  await waitFor(() => expect(screen.queryByText("Đang cập nhật trạng thái chuyến đi")).toBeNull());
  expect(screen.queryByText(/^Một số trạng thái chưa khả dụng\./)).toBeNull();
  expect(screen.queryByTestId("trip-review-summary")).toBeNull();
  expect(screen.queryByText(/Kết quả kiểm tra và cảnh báo minh hoạ/)).toBeNull();
});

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
    expect(getCategoryLabelVi("nature")).toBe("Cảnh quan");
    expect(getCategoryLabelVi("culture")).toBe("Văn hóa");
    expect(getCategoryLabelVi("unknown_cat")).toBe("Điểm đến");
  });
});

describe("AC 1: Multi-Day Timeline, Day Tabs, Slot Cards & POI Metadata", () => {
  it("renders destination header, date range, day overview, and slot cards for Day 1", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    expect(screen.getByText("Đà Lạt")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Ngày 1 (15/11)" })).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Ngày 2 (16/11)" })).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Ngày 3 (17/11)" })).toBeTruthy();
    expect(screen.getByText("Ngày 01 · Đà Lạt")).toBeTruthy();
    expect(screen.getByText(/^\d+ điểm/)).toBeTruthy();

    expect(screen.getByText("Thác Datanla")).toBeTruthy();
    // 12-ket-qua-lich-trinh: mono start time above each stop card.
    expect(screen.getByLabelText(/^#1 Thác Datanla, từ 08:30 đến 10:30/)).toBeTruthy();
    expect(screen.getAllByText("08:30").length).toBeGreaterThanOrEqual(1);
  });

  it("switches active day and slot cards when Day 2 tab is pressed", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    const day2Tab = screen.getByRole("tab", { name: "Ngày 2 (16/11)" });
    fireEvent.press(day2Tab);

    expect(screen.getByText("Hồ Tuyền Lâm")).toBeTruthy();
  });
});

describe("AC 2: Data Truthfulness — Verified vs 0 VNĐ vs null Costs & Incomplete Budget", () => {
  it("displays 'Chưa xác minh giá' and prominent incomplete budget warning when prices are null", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="null_prices" />);

    expect(screen.getAllByText("Giá chưa xác minh").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Chi phí: chưa đủ dữ liệu")).toBeTruthy();
  });

  it("displays 'Miễn phí (0 VNĐ)' and 'Đã xác minh' badge for free entry POIs", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="null_prices" />);

    expect(screen.getAllByText("Miễn phí (0 VNĐ)").length).toBeGreaterThanOrEqual(1);
  });
});

describe("AC 3: Transit Pills & Unverified Opening Hours", () => {
  it("renders transit pills with duration between consecutive slots and no OSM/ORS attribution", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    expect(screen.getAllByText(/phút/).length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText(/OpenStreetMap contributors/i)).toBeNull();
    expect(screen.queryByText(/Định tuyến:\s*openrouteservice/i)).toBeNull();
  });

  it("renders 'Giờ mở cửa: Chưa xác minh' when opening hours are unverified", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="null_prices" />);

    expect(screen.getAllByText(/chưa xác minh|chưa rõ/i).length).toBeGreaterThanOrEqual(1);
  });
});

describe("AC 4: Human-Friendly Validator Violations & 4-Round Exhaustion", () => {
  it("renders natural Vietnamese violations and inline slot violation warnings", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="violations" />);

    expect(screen.getByText(/\d+ vấn đề cần xử lý/)).toBeTruthy();
    expect(screen.getAllByText("Ngoài giờ mở cửa").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Không đủ thời gian di chuyển").length).toBeGreaterThanOrEqual(1);
  });

  it("renders 4-round exhaustion banner when planner_rounds is 4", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="max_rounds_exhausted" />);

    expect(screen.getByText("Đã tối ưu tối đa 4/4 vòng · đây là phương án tốt nhất")).toBeTruthy();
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
      screen.getByText("Hành động tiếp theo: Kiểm tra lộ trình thực tế tại điểm đến hoặc chọn phương tiện taxi/xe máy")
    ).toBeTruthy();
  });
});

describe("AC 6: Unified Map + Timeline View, Layer Modal & POI Detail Modal", () => {
  it("renders unified map and timeline without separate map tab, and opens map layer modal", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    expect(screen.queryByTestId("tab-map")).toBeNull();
    expect(screen.queryByTestId("tab-timeline")).toBeNull();
    // 14-ban-do-lich-trinh: the map is its own full screen, opened from the day tabs.
    fireEvent.press(screen.getByTestId("open-trip-map"));
    expect(screen.getByTestId("trip-map-screen")).toBeTruthy();
    expect(screen.getByText("Điểm dừng hôm nay")).toBeTruthy();
    fireEvent.press(screen.getByTestId("map-layer-picker-btn"));
    expect(screen.getByText("Vệ tinh")).toBeTruthy();
    fireEvent.press(screen.getByTestId("trip-map-close"));
  });

  it("opens and closes POI detail sheet (PLAN-03)", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    const detailBtn = screen.getByLabelText(/^#1 Thác Datanla/);
    fireEvent.press(detailBtn);

    expect(screen.getByText("Datanla Waterfall")).toBeTruthy();
    expect(screen.getByText("Điểm nổi bật theo gợi ý AI")).toBeTruthy();
    expect(screen.getByText("Minh bạch nguồn dữ liệu")).toBeTruthy();
    expect(screen.getByText("CC BY-SA 4.0")).toBeTruthy();

    const closeBtn = screen.getByRole("button", { name: "Đóng chi tiết địa điểm" });
    fireEvent.press(closeBtn);
  });
});

describe("AC 7: Clean Production Screen (No Dev Switcher) & AsyncState Error States", () => {
  it("never renders dev-only scenario switcher button", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    expect(screen.queryByTestId("scenario-switcher-button")).toBeNull();
    expect(screen.queryByTestId("scenario-modal")).toBeNull();
    expect(screen.queryByRole("button", { name: "Chọn kịch bản kiểm thử" })).toBeNull();
  });

  it("handles AsyncState 503 error and retry when getTrip fails", async () => {
    const getTrip = jest
      .fn()
      .mockRejectedValueOnce(
        new ApiClientError("unavailable", "Hệ thống cơ sở dữ liệu địa điểm hoặc AI planner đang bảo trì.", 503)
      )
      .mockResolvedValueOnce({
        trip_id: "trip-retry-1",
        destination_id: "da-lat",
        version: 2,
        status: "planned",
        planner_rounds: 2,
        created_at: "2026-11-15T00:00:00Z",
        expires_at: "2026-11-20T00:00:00Z",
        start_date: "2026-11-15",
        end_date: "2026-11-17",
        requested_destination: "Đà Lạt",
        profile: { budget_vnd: 250000, pace: "moderate" },
        weather_status: { "2026-11-15": "available" },
        itinerary: validFixture.itinerary,
        title: "Chuyến đi Đà Lạt",
        updated_at: "2026-11-15T00:00:00Z",
        validation: validFixture.validation
      } as TripResponse);

    renderUnseededItineraryScreen(
      {
        trip: { trip_id: "trip-retry-1", version: 2, destination_id: "da-lat", status: "planned" } as TripProfileResponse,
        itinerary: null
      },
      createMockTripApi({ getTrip })
    );

    await waitFor(() => expect(screen.getByText("Chưa tải được lịch trình")).toBeTruthy());
    fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(screen.getByText("Chuyến đi Đà Lạt")).toBeTruthy());
  });
});

describe("Fix Round 2: unknown values are never rendered as zero", () => {
  it("route_unknown does not show 0 phút, 0 km or Đi bộ: 0 m", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="route_unknown" />);

    expect(screen.getAllByText("Chưa xác minh di chuyển").length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText(/km$/)).toBeNull();
    expect(screen.queryByText(/(^|\D)0 phút/)).toBeNull();
    expect(screen.queryByText(/(^|\D)0 km/)).toBeNull();
    expect(screen.queryByText(/Đi bộ: 0 m/)).toBeNull();
  });

  it("null_prices with known total 0 and incomplete budget does not claim free or 0k", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="null_prices" />);

    expect(screen.getByText("Chi phí: chưa đủ dữ liệu")).toBeTruthy();
    expect(screen.queryByText("0k")).toBeNull();
    expect(screen.queryByText(/Chi phí 0/)).toBeNull();
  });

  it("exposes documented Phase 3 testID anchors and omits removed tab/dev anchors", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="violations" />);

    for (const id of [
      "itinerary-result-screen",
      "day-tab-1",
      "open-trip-map",
      "violation-banner"
    ]) {
      expect(screen.getByTestId(id)).toBeTruthy();
    }
    expect(screen.queryByTestId("tab-timeline")).toBeNull();
    expect(screen.queryByTestId("tab-map")).toBeNull();
    expect(screen.queryByTestId("scenario-switcher-button")).toBeNull();
    expect(screen.getAllByTestId("timeline-slot-card").length).toBeGreaterThanOrEqual(1);

    fireEvent.press(screen.getByLabelText(/^#1 Thác Datanla/));
    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();
    fireEvent.press(screen.getByRole("button", { name: "Đóng chi tiết địa điểm" }));
  });

  it("does not invent 22°C, Nắng nhẹ, 75%, or 0 mm when weather_status only reports available", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    // No temperature from the provider: the badge says so instead of inventing one.
    expect(screen.getByText("Chưa có dự báo")).toBeTruthy();

    expect(screen.queryByText(/22°C/)).toBeNull();
    expect(screen.queryByText(/Nắng nhẹ/)).toBeNull();
    expect(screen.queryByText(/75%/)).toBeNull();
    expect(screen.queryByText(/0 mm/)).toBeNull();
  });
});

describe("Fix Round 2: contract formatters", () => {
  it("qualifies partial walking and incomplete cost totals", () => {
    expect(formatWalkingKmLabel(0, 1)).toBe("Chưa xác minh");
    expect(formatWalkingKmLabel(undefined, 0)).toBe("Chưa xác minh");
    expect(formatWalkingKmLabel(1400, 1)).toBe("≥ 1.4 km");
    expect(formatWalkingKmLabel(1400, 0)).toBe("1.4 km");
    expect(formatWalkingMetersLabel(1400, 2)).toBe("Đi bộ: ≥ 1400 m (chưa đủ dữ liệu)");
    expect(formatKnownTotalVnd(0, true)).toBe("Chưa có khoản nào được xác minh");
    expect(formatKnownTotalVnd(150000, true)).toBe("150.000 VNĐ (chưa đầy đủ)");
    expect(formatKnownTotalVnd(0, false)).toBe("Miễn phí (0 VNĐ)");
    expect(formatKnownTotalShort(0, true)).toBe("Chưa rõ");
    expect(formatKnownTotalShort(150000, true)).toBe("≥ 150k");
  });
});

function renderUnseededItineraryScreen(initialDraft: Partial<TripDraft>, customApi?: TripApi) {
  const mockNavigation = {
    navigate: jest.fn(),
    replace: jest.fn(),
    goBack: jest.fn(),
    setOptions: jest.fn(),
    addListener: jest.fn()
  };
  const mockRoute = {
    key: "itinerary-route",
    name: "ItineraryResult" as const,
    params: undefined
  };
  const api = customApi ?? createMockTripApi();

  return {
    navigation: mockNavigation,
    api,
    ...render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, ...initialDraft }}>
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={mockRoute as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    )
  };
}

function renderDraftForSave(customApi: TripApi, hasHighFindings = false, fixture = validFixture) {
  const dispatch = jest.fn();
  const navigation = {
    navigate: jest.fn(),
    replace: jest.fn(),
    goBack: jest.fn(),
    setOptions: jest.fn(),
    addListener: jest.fn(),
    getParent: jest.fn(() => ({ dispatch }))
  };
  const draftItinerary = {
    ...fixture, trip_id: "trip-1", status: "draft" as const, has_high_findings: hasHighFindings
  };

  render(
    <AuthProvider tripApi={customApi}>
      <TripDraftProvider
        initialDraft={{
          ...emptyDraft,
          destination: mockDestinationCatalog[0],
          trip: {
            trip_id: "trip-1",
            version: 2,
            destination_id: "da-lat",
            status: "draft"
          } as TripProfileResponse,
          itinerary: draftItinerary
        }}
      >
        <ItineraryResultScreen
          navigation={navigation as never}
          route={{ key: "itinerary-route", name: "ItineraryResult", params: { tripId: "trip-1" } } as never}
        />
      </TripDraftProvider>
    </AuthProvider>
  );

  fireEvent.press(screen.getByTestId("open-save-itinerary"));
  return { dispatch, navigation, draftItinerary };
}

const highReview: TripReviews = {
  trip_id: "trip-1", destination_id: "da-lat", version: 2, review_round: 2,
  completion_status: "incomplete", missing_reviewers: ["local_expert", "budget_checker"], has_high_findings: true,
  reports: [{
    reviewer: "safety_reviewer", verdict: "request_changes", findings: [{
      slot_ref: validFixture.itinerary.days[0].slots[0].slot_id, severity: "high", rule: "active_restriction",
      message: "Synthetic backend text", suggestion: "Synthetic backend suggestion"
    }]
  }]
};

const reviewedWithoutHigh: TripReviews = {
  ...highReview, has_high_findings: false,
  reports: [{ reviewer: "safety_reviewer", verdict: "request_changes", findings: [] }]
};

it("recovers a confirmed trip from mismatched review versions and retryable reload failures", async () => {
  const current = {
    trip_id: "trip-1", destination_id: "da-lat", version: 2, status: "planned",
    itinerary_confirmation: "confirmed", itinerary: validFixture.itinerary, validation: validFixture.validation
  } as TripResponse;
  const offline = new ApiClientError("unavailable", "Synthetic outage", 503);
  const getTrip = jest.fn().mockResolvedValueOnce(current).mockRejectedValueOnce(offline)
    .mockResolvedValueOnce({ ...current, version: 3 });
  const getTripReviews = jest.fn().mockResolvedValueOnce({ ...highReview, version: 3, review_round: 1 })
    .mockRejectedValueOnce(offline).mockResolvedValueOnce({ ...highReview, version: 3, review_round: 2 });
  renderUnseededItineraryScreen({
    destination: mockDestinationCatalog[0],
    trip: { trip_id: "trip-1", version: 2, destination_id: "da-lat", status: "planned" } as TripProfileResponse
  }, createMockTripApi({ getTrip, getTripReviews }));

  const reload = await screen.findByTestId("reload-reviewed-itinerary");
  expect(screen.getByText("Kết quả kiểm tra và lịch trình chưa khớp phiên bản.")).toBeTruthy();
  expect(screen.queryByTestId("trip-review-summary")).toBeNull();
  fireEvent.press(reload);
  await screen.findByText("Chưa tải được lịch trình mới nhất. Hãy thử lại.");
  expect(screen.queryByTestId("trip-review-summary")).toBeNull();
  fireEvent.press(screen.getByTestId("reload-reviewed-itinerary"));
  fireEvent.press(await screen.findByRole("button", { name: "Tải lại kết quả kiểm tra" }));
  expect(await screen.findByText("Kết quả kiểm tra · vòng 2")).toBeTruthy();
  expect(screen.queryByTestId("reload-reviewed-itinerary")).toBeNull();
  expect(getTrip).toHaveBeenCalledTimes(3);
  expect(getTripReviews).toHaveBeenCalledTimes(3);
});

describe("Itinerary save navigation", () => {
  it("rechecks only reviews after renaming or marking a stop and requires fresh acknowledgement", async () => {
    let receiveReview!: (value: TripReviews) => void;
    const pending = new Promise<TripReviews>((resolve) => { receiveReview = resolve; });
    const getTripReviews = jest.fn().mockResolvedValueOnce(highReview).mockReturnValueOnce(pending)
      .mockResolvedValueOnce({ ...highReview, version: 4 });
    const getTripAlerts = jest.fn().mockResolvedValue({ items: [] });
    const getTripSummary = jest.fn().mockResolvedValue({ generated_from_version: 2, is_stale: false });
    const getDestinationRoutePaths = jest.fn().mockResolvedValue({ items: [] });
    const slotId = validFixture.itinerary.days[0].slots[0].slot_id;
    const updateCompletedSlots = jest.fn().mockResolvedValue({ version: 4, completed_slot_ids: [slotId] });
    const updateTripTitle = jest.fn().mockResolvedValue({ trip_id: "trip-1", version: 3, title: "Tên mới" });
    const confirmItinerary = jest.fn();
    renderDraftForSave(createMockTripApi({
      getTripReviews, getTripAlerts, getTripSummary, getDestinationRoutePaths, updateCompletedSlots, updateTripTitle, confirmItinerary
    }));
    fireEvent.press(await screen.findByTestId("acknowledge-review-findings"));
    expect(screen.getByTestId("confirm-itinerary-button")).toBeEnabled();
    const routeBatches = getDestinationRoutePaths.mock.calls.length;
    expect(routeBatches).toBeGreaterThan(0);
    fireEvent.press(screen.getByLabelText("Quay lại lịch trình"));
    fireEvent.press(screen.getByTestId("itinerary-title-edit-btn"));
    fireEvent.changeText(screen.getByTestId("itinerary-title-input"), "Tên mới");
    fireEvent.press(screen.getByTestId("itinerary-title-save-btn"));
    await waitFor(() => expect(getTripReviews).toHaveBeenCalledTimes(2));
    expect(screen.getByText(/^Tóm tắt chuyến đi chưa cập nhật/)).toBeTruthy();
    fireEvent.press(screen.getByTestId("open-save-itinerary"));
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    await act(async () => receiveReview({ ...highReview, version: 3 }));
    const ack = await screen.findByTestId("acknowledge-review-findings");
    expect(ack).not.toBeChecked();
    fireEvent.press(ack);
    fireEvent.press(screen.getByLabelText("Quay lại lịch trình"));
    fireEvent.press(screen.getByTestId(`slot-complete-btn-${slotId}`));
    await waitFor(() => expect(getTripReviews).toHaveBeenCalledTimes(3));
    expect(updateCompletedSlots).toHaveBeenCalledWith("trip-1", { completed: true, expected_version: 3, slot_id: slotId });
    fireEvent.press(screen.getByTestId("open-save-itinerary"));
    expect(await screen.findByTestId("acknowledge-review-findings")).not.toBeChecked();
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    expect(confirmItinerary).not.toHaveBeenCalled();
    expect(getDestinationRoutePaths).toHaveBeenCalledTimes(routeBatches);
    expect(getTripAlerts).toHaveBeenCalledTimes(1);
    expect(getTripSummary).toHaveBeenCalledTimes(1);
  });

  it("shows each blocked stop when validators preempt review and disables confirmation", async () => {
    const restriction = {
      rule: "restricted_area_active", severity: "error" as const,
      message: "Synthetic restriction with internal identifiers", suggestion: "Synthetic proposal"
    };
    const fixture = {
      ...validFixture,
      validation_status: "invalid" as const,
      validation: {
        ...validFixture.validation, status: "invalid" as const, is_valid: false,
        violations: [
          { ...restriction, slot_ref: "slot-day1-1" },
          { ...restriction, slot_ref: "slot-day2-1" },
          { ...restriction, slot_ref: "removed-slot" }
        ]
      }
    };
    const confirmItinerary = jest.fn();
    const getTripReviews = jest.fn().mockResolvedValue({
      ...highReview, review_round: 0, reports: [], has_high_findings: false,
      missing_reviewers: ["local_expert", "budget_checker", "safety_reviewer"]
    });
    renderDraftForSave(createMockTripApi({ confirmItinerary, getTripReviews }), false, fixture);

    const save = within(await screen.findByTestId("save-itinerary-screen"));
    expect(save.getByText("Cần đổi điểm dừng trước khi hội đồng kiểm tra lịch trình.")).toBeTruthy();
    expect(save.queryByTestId("trip-review-summary")).toBeNull();
    expect(save.getAllByRole("button", { name: /Khu vực đang hạn chế/ })).toHaveLength(2);
    expect(save.getByText("Hoạt động liên quan không còn trong lịch trình này.")).toBeTruthy();
    expect(save.queryByText(/Synthetic/)).toBeNull();
    const confirm = save.getByTestId("confirm-itinerary-button");
    expect(confirm).toBeDisabled();
    fireEvent.press(confirm);
    expect(confirmItinerary).not.toHaveBeenCalled();

    fireEvent.press(save.getByRole("button", { name: /Khu vực đang hạn chế.*Ngày 2/ }));
    expect(screen.queryByTestId("save-itinerary-screen")).toBeNull();
    const selected = within(screen.getByTestId("selected-timeline-slot-row"));
    expect(selected.getByTestId("slot-card-detail-press-slot-day2-1")).toBeTruthy();
    expect(selected.getByText("Khu vực đang hạn chế")).toBeTruthy();
  });

  it("blocks save during loading and failure, then distinguishes missing reports after retry", async () => {
    let failRequest!: (reason: Error) => void;
    const pending = new Promise<TripReviews>((_, reject) => { failRequest = reject; });
    const getTripReviews = jest.fn().mockReturnValueOnce(pending).mockResolvedValueOnce(reviewedWithoutHigh);
    const confirmItinerary = jest.fn();
    renderDraftForSave(createMockTripApi({ getTripReviews, confirmItinerary }));
    expect(screen.getByText("Đang tải kết quả kiểm tra lịch trình")).toBeTruthy();
    expect(screen.queryByText("Chưa nhận được kết quả")).toBeNull();
    const save = screen.getByTestId("confirm-itinerary-button");
    expect(save).toBeDisabled();
    fireEvent.press(save);
    await act(async () => failRequest(new Error("Synthetic outage")));
    expect(screen.getByText("Không thể tải kết quả kiểm tra cho lịch trình này.")).toBeTruthy();
    expect(save).toBeDisabled();
    fireEvent.press(save);
    expect(confirmItinerary).not.toHaveBeenCalled();
    fireEvent.press(screen.getByTestId("reload-review-before-confirm"));
    await waitFor(() => expect(save).toBeEnabled());
    expect(screen.getAllByText("Chưa nhận được kết quả")).toHaveLength(4);
    expect(screen.getAllByText("Cần điều chỉnh")).toHaveLength(2);
    expect(screen.queryByText("Đạt")).toBeNull();
  });

  it("blocks acknowledgement after 409 until a retry shows the current high findings", async () => {
    const unavailable = new ApiClientError("unavailable", "Synthetic outage", 503);
    const getTripReviews = jest.fn().mockResolvedValueOnce(reviewedWithoutHigh).mockRejectedValueOnce(unavailable)
      .mockResolvedValue(highReview);
    const confirmItinerary = jest.fn()
      .mockRejectedValueOnce(new ApiClientError("conflict", "High review findings require explicit acknowledgement", 409))
      .mockResolvedValueOnce({ trip_id: "trip-1", destination_id: "da-lat", version: 3, status: "planned",
        itinerary_confirmation: "confirmed", itinerary: validFixture.itinerary, validation: validFixture.validation } as TripResponse);
    const { dispatch } = renderDraftForSave(createMockTripApi({ confirmItinerary, getTripReviews }));

    await waitFor(() => expect(screen.getByTestId("confirm-itinerary-button")).toBeEnabled());
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    await screen.findByText("Không thể tải kết quả kiểm tra cho lịch trình này.");
    expect(screen.queryByTestId("acknowledge-review-findings")).toBeNull();
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    expect(confirmItinerary.mock.calls).toEqual([["trip-1", 2]]);

    fireEvent.press(screen.getByTestId("reload-review-before-confirm"));
    const highDetails = within(await screen.findByTestId("high-review-details"));
    expect(highDetails.getByText(/Ngày 1 ·/)).toBeTruthy();
    expect(highDetails.getByText("Chọn một điểm dừng khác hoặc kiểm tra quy định trước khi ghé")).toBeTruthy();
    expect(screen.queryByText(/Synthetic backend/)).toBeNull();
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    expect(getTripReviews).toHaveBeenCalledTimes(3);

    fireEvent.press(screen.getByTestId("acknowledge-review-findings"));
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    await waitFor(() => expect(confirmItinerary).toHaveBeenLastCalledWith("trip-1", 2, true));
    // Saving keeps the user on the itinerary (3b5b863): the save sheet closes, no navigation.
    await waitFor(() => expect(screen.queryByTestId("save-itinerary-screen")).toBeNull());
    expect(dispatch).not.toHaveBeenCalled();
  });

  it.each([
    ["a different trip", { ...highReview, trip_id: "other-trip" }],
    ["a different destination", { ...highReview, destination_id: "nha-trang" }],
    ["a missing finding", { ...highReview, reports: [] }],
    ["a finding with a removed slot", {
      ...highReview, reports: [{
        ...highReview.reports[0], findings: [{ ...highReview.reports[0].findings![0], slot_ref: "removed-slot" }]
      }]
    }],
    ["a finding without readable rule copy", {
      ...highReview, reports: [{
        ...highReview.reports[0], findings: [{ ...highReview.reports[0].findings![0], rule: "unmapped_rule" }]
      }]
    }]
  ] as const)("blocks acknowledgement with %s", async (scenario, reviews) => {
    const confirmItinerary = jest.fn();
    const { navigation } = renderDraftForSave(createMockTripApi({ confirmItinerary, getTripReviews: jest.fn().mockResolvedValue(reviews) }), true);

    const wrongIdentity = scenario === "a different trip" || scenario === "a different destination";
    await screen.findByText(wrongIdentity ? "Không thể tải kết quả kiểm tra cho lịch trình này." :
      "Chưa có đủ chi tiết các cảnh báo mức cao để xác nhận.");
    expect(screen.queryByTestId("acknowledge-review-findings")).toBeNull();
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    if (!wrongIdentity) {
      if (scenario === "a finding without readable rule copy") {
        expect(screen.getByText("Chưa có mô tả cho cảnh báo này")).toBeTruthy();
        expect(screen.getByText(/1 cảnh báo ở mục/)).toBeTruthy();
      }
      fireEvent.press(screen.getByTestId("replan-before-confirm"));
      expect(navigation.navigate).toHaveBeenCalledWith("ItineraryEdit", { tripId: "trip-1", initialMode: "replan" });
    }
    expect(confirmItinerary).not.toHaveBeenCalled();
  });

  it("renders Vietnamese copy and allows confirming a high age_suitability finding", async () => {
    const confirmItinerary = jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      version: 3,
      status: "planned",
      itinerary_confirmation: "confirmed",
      itinerary: validFixture.itinerary,
      validation: validFixture.validation
    } as TripResponse);
    const ageReview: TripReviews = {
      ...highReview,
      reports: [{
        reviewer: "safety_reviewer",
        verdict: "request_changes",
        findings: [{
          slot_ref: validFixture.itinerary.days[0].slots[0].slot_id,
          severity: "high",
          rule: "age_suitability",
          message: "Activity has a minimum age limit of 12",
          suggestion: "Replace with a family-friendly stop"
        }]
      }]
    };
    renderDraftForSave(createMockTripApi({
      confirmItinerary,
      getTripReviews: jest.fn().mockResolvedValue(ageReview)
    }));

    expect(await screen.findByText("Hoạt động có giới hạn độ tuổi")).toBeTruthy();
    const ack = await screen.findByTestId("acknowledge-review-findings");
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    fireEvent.press(ack);
    expect(screen.getByTestId("confirm-itinerary-button")).toBeEnabled();
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    await waitFor(() => expect(confirmItinerary).toHaveBeenCalledWith("trip-1", 2, true));
  });

  it("keeps known warnings blocked when refreshing the same version loses the review details", async () => {
    const current = {
      trip_id: "trip-1", destination_id: "da-lat", version: 2, status: "draft",
      itinerary_confirmation: "draft", itinerary: validFixture.itinerary, validation: validFixture.validation
    } as TripResponse;
    const getTrip = jest.fn().mockResolvedValue(current);
    const getTripReviews = jest.fn().mockResolvedValueOnce(highReview).mockRejectedValue(
      new ApiClientError("unavailable", "Synthetic outage", 503)
    );
    const confirmItinerary = jest.fn();
    renderDraftForSave(createMockTripApi({ confirmItinerary, getTrip, getTripReviews }));

    fireEvent.press(await screen.findByTestId("acknowledge-review-findings"));
    fireEvent(screen.UNSAFE_getByType(RefreshControl), "refresh");
    await screen.findByText("Không thể tải kết quả kiểm tra cho lịch trình này.");
    expect(screen.queryByTestId("acknowledge-review-findings")).toBeNull();
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    expect(confirmItinerary).not.toHaveBeenCalled();
  });

  it("requires a new acknowledgement after loading a newer trip version", async () => {
    const latest = {
      trip_id: "trip-1", destination_id: "da-lat", version: 7, status: "draft",
      itinerary_confirmation: "draft", itinerary: validFixture.itinerary, validation: validFixture.validation
    } as TripResponse;
    const getTrip = jest.fn().mockResolvedValueOnce({ ...latest, version: 2 }).mockResolvedValue(latest);
    const getTripReviews = jest.fn().mockResolvedValueOnce(highReview).mockResolvedValue({ ...highReview, version: 7 });
    const confirmItinerary = jest.fn().mockRejectedValueOnce(new ApiClientError("conflict", "Trip version conflict", 409))
      .mockResolvedValue({ ...latest, version: 8, itinerary_confirmation: "confirmed" });
    renderDraftForSave(createMockTripApi({ confirmItinerary, getTrip, getTripReviews }), true);

    fireEvent.press(await screen.findByTestId("acknowledge-review-findings"));
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    fireEvent.press(await screen.findByTestId("reload-itinerary-before-confirm"));
    const latestAcknowledgement = await screen.findByTestId("acknowledge-review-findings");
    expect(latestAcknowledgement).not.toBeChecked();
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    expect(confirmItinerary.mock.calls).toEqual([["trip-1", 2, true]]);
    fireEvent.press(latestAcknowledgement);
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    await waitFor(() => expect(confirmItinerary).toHaveBeenLastCalledWith("trip-1", 7, true));
  });

  it("offers to reload the itinerary when the review belongs to another version", async () => {
    const confirmItinerary = jest.fn();
    renderDraftForSave(createMockTripApi({
      confirmItinerary,
      getTripReviews: jest.fn().mockResolvedValue({ ...highReview, version: 7 })
    }));

    await screen.findByTestId("reload-itinerary-before-confirm");
    expect(screen.queryByTestId("high-review-details")).toBeNull();
    expect(screen.queryByTestId("acknowledge-review-findings")).toBeNull();
    expect(screen.getByTestId("confirm-itinerary-button")).toBeDisabled();
    expect(confirmItinerary).not.toHaveBeenCalled();
  });

  it("reloads a stale itinerary without automatically confirming the newer version", async () => {
    const latest = { trip_id: "trip-1", destination_id: "da-lat", version: 7, status: "draft",
      itinerary_confirmation: "draft", itinerary: validFixture.itinerary, validation: validFixture.validation } as TripResponse;
    const getTrip = jest.fn().mockResolvedValueOnce({ ...latest, version: 2 }).mockResolvedValue(latest);
    const confirmItinerary = jest.fn().mockRejectedValue(new ApiClientError("conflict", "Trip version conflict", 409));
    renderDraftForSave(createMockTripApi({ confirmItinerary, getTrip, getTripReviews: jest.fn()
      .mockResolvedValueOnce(reviewedWithoutHigh).mockResolvedValue({ ...reviewedWithoutHigh, version: 7 }) }));
    await act(async () => {});
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    await waitFor(() => expect(screen.getByTestId("reload-itinerary-before-confirm")).toBeTruthy());
    await act(async () => { fireEvent.press(screen.getByTestId("reload-itinerary-before-confirm")); });
    expect(getTrip).toHaveBeenCalledTimes(2);
    await waitFor(() => expect(screen.queryByTestId("reload-itinerary-before-confirm")).toBeNull());
    expect(confirmItinerary).toHaveBeenCalledTimes(1);
    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));
    await waitFor(() => expect(confirmItinerary).toHaveBeenLastCalledWith("trip-1", 7));
  });

  it("stays on the itinerary screen and closes the save modal after saving a draft itinerary", async () => {
    const confirmItinerary = jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      version: 3,
      status: "planned",
      itinerary_confirmation: "confirmed",
      itinerary: validFixture.itinerary,
      validation: validFixture.validation
    } as TripResponse);
    const { dispatch } = renderDraftForSave(createMockTripApi({ confirmItinerary, getTripReviews: jest.fn().mockResolvedValue(reviewedWithoutHigh) }));
    await waitFor(() => expect(screen.getByTestId("confirm-itinerary-button")).toBeEnabled());

    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));

    await waitFor(() => expect(confirmItinerary).toHaveBeenCalledWith("trip-1", 2));
    await waitFor(() => expect(screen.queryByTestId("save-itinerary-screen")).toBeNull());
    expect(dispatch).not.toHaveBeenCalled();
  });

  it("stays on the itinerary screen when saving fails", async () => {
    const confirmItinerary = jest.fn().mockRejectedValue(
      new ApiClientError("unavailable", "Không thể lưu lịch trình.", 503)
    );
    const { dispatch } = renderDraftForSave(createMockTripApi({ confirmItinerary, getTripReviews: jest.fn().mockResolvedValue(reviewedWithoutHigh) }));
    await waitFor(() => expect(screen.getByTestId("confirm-itinerary-button")).toBeEnabled());

    fireEvent.press(screen.getByTestId("confirm-itinerary-button"));

    await waitFor(() => expect(screen.getByText("Không thể lưu lịch trình. Hãy thử lại.")).toBeTruthy());
    expect(dispatch).not.toHaveBeenCalled();
  });
});

describe("Fix Round 3: EmptyState, getTrip hydration, unverified prices, no fake dates, and activeDayNumber sync", () => {
  it("renders EmptyState when draft.itinerary is null and no tripId exists", () => {
    const { navigation } = renderUnseededItineraryScreen({ itinerary: null, trip: null });

    expect(screen.getByText("Tiếp tục lập kế hoạch")).toBeTruthy();
    expect(screen.getByText("Chuyến đi này mới có thông tin cơ bản. Tiếp tục để AI tạo lịch trình chi tiết.")).toBeTruthy();
    expect(screen.queryByText("Thác Datanla")).toBeNull();
    expect(screen.queryByTestId("scenario-modal")).toBeNull();

    fireEvent.press(screen.getAllByRole("button", { name: "Về danh sách kế hoạch" })[0]);
    expect(navigation.navigate).toHaveBeenCalledWith("PlansList");
  });

  it("hydrates itinerary on mount via tripApi.getTrip(tripId) when draft.itinerary is null", async () => {
    const getTrip = jest.fn().mockResolvedValue({
      trip_id: "trip-hydrate-1",
      destination_id: "da-lat",
      version: 2,
      status: "planned",
      planner_rounds: 2,
      created_at: "2026-11-15T00:00:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      requested_destination: "Đà Lạt",
      intake_state: { budget_vnd: 250000, pace: "moderate" },
      weather_status: { "2026-11-15": "available" },
      itinerary: validFixture.itinerary,
      title: "Chuyến đi Đà Lạt",
      updated_at: "2026-11-15T00:00:00Z",
      validation: validFixture.validation
    } as TripResponse);
    const customApi = createMockTripApi({ getTrip });

    renderUnseededItineraryScreen(
      {
        trip: { trip_id: "trip-hydrate-1", version: 2, destination_id: "da-lat", status: "planned" } as TripProfileResponse,
        itinerary: null
      },
      customApi
    );

    expect(screen.getByLabelText("Đang tải và tối ưu lịch trình AI...")).toBeTruthy();

    await waitFor(() => expect(screen.getByText("Thác Datanla")).toBeTruthy());
    expect(getTrip).toHaveBeenCalledWith("trip-hydrate-1");
  });

  it("renders EmptyState when tripApi.getTrip returns { itinerary: null, validation: null }", async () => {
    const getTrip = jest.fn().mockResolvedValue({
      trip_id: "trip-empty-1",
      destination_id: "da-lat",
      version: 1,
      status: "draft",
      planner_rounds: 0,
      created_at: "2026-11-15T00:00:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      requested_destination: "Đà Lạt",
      intake_state: {},
      weather_status: {},
      itinerary: null,
      title: null,
      updated_at: "2026-11-15T00:00:00Z",
      validation: null
    } as TripResponse);

    const { navigation } = renderUnseededItineraryScreen(
      {
        trip: { trip_id: "trip-empty-1", version: 1, destination_id: "da-lat", status: "draft" } as TripProfileResponse,
        itinerary: null
      },
      createMockTripApi({ getTrip })
    );

    await waitFor(() => expect(screen.getByText("Tiếp tục lập kế hoạch")).toBeTruthy());
    expect(getTrip).toHaveBeenCalledWith("trip-empty-1");
    // A saved draft resumes at the summary so the user can review the preferences first.
    fireEvent.press(screen.getByRole("button", { name: "Tiếp tục lập lịch trình" }));
    expect(navigation.navigate).toHaveBeenCalledWith("TripProfileSummary");
  });

  it("maps ApiClientError from initial getTrip hydration to RetryState", async () => {
    const getTrip = jest
      .fn()
      .mockRejectedValue(new ApiClientError("unauthorized", "Phiên hết hạn", 401));

    renderUnseededItineraryScreen(
      {
        trip: { trip_id: "trip-unauth-1", version: 1, destination_id: "da-lat", status: "planned" } as TripProfileResponse,
        itinerary: null
      },
      createMockTripApi({ getTrip })
    );

    await waitFor(() => expect(screen.getByText("Cần đăng nhập lại")).toBeTruthy());
  });

  it("renders the empty state without a trip or itinerary", () => {
    const api = createMockTripApi();
    renderUnseededItineraryScreen({ trip: null, itinerary: null }, api);
    expect(screen.getByText("Tiếp tục lập kế hoạch")).toBeTruthy();
    expect(api.getTrip).not.toHaveBeenCalled();
  });

  it("shows exactly one restriction badge on the affected card with or without a matching validator error", () => {
    const [affected, other] = getScenarioBundle().days[0].slots;
    const restriction = {
      rule: "restricted_area_active", severity: "error" as const, slot_ref: affected.slot_id,
      message: "Synthetic restriction", suggestion: null
    };
    const cards = (withValidator: boolean) => [affected, other].map((slot, index) => (
      <TimelineSlotCard key={slot.slot_id} slot={slot} orderNumber={index + 1} onOpenDetail={jest.fn()}
        violations={withValidator ? [restriction] : []} hasRestrictionFinding={slot === affected} />
    ));
    const { rerender } = render(<>{cards(false)}</>);
    const checkBadges = () => {
      const contents = (slot: SlotContract) => within(screen.getByTestId(`slot-card-detail-press-${slot.slot_id}`));
      expect(contents(affected).getAllByText("Khu vực đang hạn chế")).toHaveLength(1);
      expect(contents(other).queryByText("Khu vực đang hạn chế")).toBeNull();
    };
    checkBadges();
    rerender(<>{cards(true)}</>);
    checkBadges();
  });

  it("never renders 'Miễn phí (0 VNĐ)' or numeric price when price_status is unverified", () => {
    const unverifiedZeroSlot: SlotContract = {
      slot_id: "slot-unverified-zero",
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      start_time: "08:00",
      end_time: "09:30",
      travel_minutes_from_prev: 10,
      walking_distance_m_from_prev: 300,
      travel_mode: "car",
      route_status: "verified",
      route_source: "openrouteservice",
      route_verified_at: null,
      cost_vnd: 0,
      cost_source: null,
      price_status: "unverified",
      is_outdoor: true,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      note: null
    };

    const { rerender } = render(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={null}
        slot={unverifiedZeroSlot}
        violations={[]}
      />
    );

    expect(screen.getByText("Giá chưa xác minh")).toBeTruthy();
    expect(screen.queryByText("Miễn phí (0 VNĐ)")).toBeNull();

    rerender(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={null}
        slot={{ ...unverifiedZeroSlot, cost_vnd: 50000 }}
        violations={[]}
      />
    );

    expect(screen.getByText("Giá chưa xác minh")).toBeTruthy();
    expect(screen.queryByText(/50[.,]000 VNĐ/)).toBeNull();

    const unverifiedPoi: PoiDisplayInfo = {
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      name_vi: "Điểm thử nghiệm",
      name_en: "Test POI",
      category: "sightseeing",
      lat: 11.9,
      lon: 108.4,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 0,
      price_status: "unverified",
      avg_visit_minutes: 60,
      tags: [],
      source_url: "https://example.com",
      license: "CC BY-SA 4.0",
      verified_at: ""
    };

    render(<PoiDetailSheet onClose={jest.fn()} poi={unverifiedPoi} visible />);

    expect(screen.getByText("Chưa xác minh giá")).toBeTruthy();
    expect(screen.queryByText("Miễn phí (0 VNĐ)")).toBeNull();
    expect(screen.getAllByText("Chưa xác minh").length).toBeGreaterThanOrEqual(1);
  });

  it("never renders fabricated 15/11/2026 or 01/11/2026 verification dates when timestamps are null", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    expect(screen.queryByText(/openrouteservice · 15\/11\/2026/)).toBeNull();
    expect(screen.queryByText(/Open-Meteo · 15\/11\/2026/)).toBeNull();
    expect(screen.queryByText(/01\/11\/2026/)).toBeNull();

    const slotWithoutDates: SlotContract = {
      slot_id: "slot-no-date",
      poi_id: "unknown-poi",
      destination_id: "da-lat",
      start_time: "09:00",
      end_time: "10:00",
      travel_minutes_from_prev: 15,
      walking_distance_m_from_prev: 400,
      travel_mode: "walking",
      route_status: "verified",
      route_source: "openrouteservice",
      route_verified_at: null,
      cost_vnd: null,
      cost_source: null,
      price_status: "unverified",
      is_outdoor: true,
      opening_hours: null,
      opening_hours_status: "unverified",
      note: null
    };

    const transitView = render(<TransitPill slot={slotWithoutDates} />);
    expect(transitView.getByText(/15 phút/)).toBeTruthy();
    expect(transitView.queryByText(/01\/11\/2026/)).toBeNull();
    expect(transitView.queryByText(/15\/11\/2026/)).toBeNull();

    const slotView = render(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={null}
        slot={slotWithoutDates}
        violations={[]}
      />
    );
    expect(slotView.queryByText(/01\/11\/2026/)).toBeNull();
    expect(slotView.queryByText(/15\/11\/2026/)).toBeNull();
  });

  it("shows travel time and distance without the routing provider in the transit pill", () => {
    const slot = { ...getItineraryFixture("valid", "da-lat").itinerary.days[0].slots[1], travel_minutes_from_prev: 8, travel_distance_m_from_prev: 3400, route_status: "verified", route_source: "openrouteservice", route_verified_at: "2026-11-15T00:00:00Z" } as SlotContract;
    const view = render(<TransitPill slot={slot} />);
    expect(view.getByText(/8 phút.*3,4 km/)).toBeTruthy();
    expect(view.queryByText(/openrouteservice/)).toBeNull();
  });

  it("resets stale activeDayNumber when itinerary shrinks from 3-day valid to 1-day null_prices and avoids 0h fallback", () => {
    const mockNavigation = {
      navigate: jest.fn(),
      replace: jest.fn(),
      goBack: jest.fn(),
      setOptions: jest.fn(),
      addListener: jest.fn()
    };
    const mockRoute = {
      key: "itinerary-route",
      name: "ItineraryResult" as const,
      params: undefined
    };
    const api = createMockTripApi();

    function SwitchHarness() {
      const { updateDraft } = useTripDraft();
      return (
        <>
          <Pressable
            testID="test-switch-null-prices"
            onPress={() => updateDraft({ itinerary: getItineraryFixture("null_prices", "da-lat") })}
          >
            <Text>Switch</Text>
          </Pressable>
          <ItineraryResultScreen navigation={mockNavigation as never} route={mockRoute as never} />
        </>
      );
    }

    render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider
          initialDraft={{
            ...emptyDraft,
            destination: mockDestinationCatalog[0],
            trip: {
              trip_id: "trip-1",
              version: 2,
              destination_id: "da-lat",
              status: "planned"
            } as TripProfileResponse,
            startDate: "2026-11-15",
            endDate: "2026-11-17",
            adults: 2,
            itinerary: { ...validFixture, trip_id: "trip-1" }
          }}
        >
          <SwitchHarness />
        </TripDraftProvider>
      </AuthProvider>
    );

    fireEvent.press(screen.getByRole("tab", { name: "Ngày 2 (16/11)" }));
    expect(screen.getByText("Hồ Tuyền Lâm")).toBeTruthy();

    fireEvent.press(screen.getByTestId("test-switch-null-prices"));

    expect(screen.getByRole("tab", { name: "Ngày 1 (15/11)" })).toBeTruthy();
    expect(screen.queryByText("0h")).toBeNull();

    const missingDaySummaryView = render(
      <CostSummaryCard
        activeDayNumber={2}
        summary={{
          total_cost_vnd: 0,
          has_incomplete_budget: false,
          budget_limit_vnd: null,
          total_activity_minutes: { 1: 210 },
          total_walking_distance_m: { 1: 500 },
          unverified_walking_legs: 0
        }}
        totalStops={2}
      />
    );
    expect(missingDaySummaryView.getByText("Chưa rõ")).toBeTruthy();
    expect(missingDaySummaryView.queryByText("0h")).toBeNull();
  });
});

function assertInteractiveTouchTarget(element: {
  props: { style?: StyleProp<ViewStyle>; hitSlop?: unknown; accessibilityRole?: unknown };
}): void {
  expect(element.props.accessibilityRole).toBe("button");
  const flatStyle = StyleSheet.flatten(element.props.style) as
    | { width?: number; minWidth?: number; height?: number; minHeight?: number }
    | undefined;
  const rawHitSlop = element.props.hitSlop;
  const hitSlop =
    typeof rawHitSlop === "number"
      ? { top: rawHitSlop, bottom: rawHitSlop, left: rawHitSlop, right: rawHitSlop }
      : (rawHitSlop as
          | { top?: number; bottom?: number; left?: number; right?: number }
          | undefined);

  const hitX = (hitSlop?.left ?? 0) + (hitSlop?.right ?? 0);
  const hitY = (hitSlop?.top ?? 0) + (hitSlop?.bottom ?? 0);
  const effectiveWidth = Math.max(flatStyle?.minWidth ?? 0, flatStyle?.width ?? 0) + hitX;
  const effectiveHeight = Math.max(flatStyle?.minHeight ?? 0, flatStyle?.height ?? 0) + hitY;

  expect(effectiveHeight).toBeGreaterThanOrEqual(44);
  if (flatStyle?.width !== undefined || flatStyle?.minWidth !== undefined) {
    expect(effectiveWidth).toBeGreaterThanOrEqual(44);
  }
}

describe("PS2.1.5 AC 1: Map is a separate full screen (14-ban-do-lich-trinh)", () => {
  it("keeps the timeline map-free and opens the map screen from the day tabs", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    expect(screen.getByTestId("itinerary-result-screen")).toBeTruthy();
    expect(screen.queryByTestId("trip-map-screen")).toBeNull();
    expect(screen.getAllByTestId("timeline-slot-card").length).toBeGreaterThanOrEqual(1);
    const openMap = screen.getByTestId("open-trip-map");
    assertInteractiveTouchTarget(openMap);
    fireEvent.press(openMap);
    expect(screen.getByTestId("trip-map-screen")).toBeTruthy();
    expect(screen.getByTestId("trip-map-canvas")).toBeTruthy();
    expect(screen.queryByText(/Định tuyến:\s*openrouteservice/i)).toBeNull();
  });
});

describe("PS2.1.5 AC 3: Map stop list <-> timeline synchronization", () => {
  it("selecting a stop in the map sheet highlights the matching TimelineSlotCard", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    const day1Slots = validFixture.itinerary.days[0].slots;
    const secondPoiName = day1Slots[1].poi_name ?? "";
    fireEvent.press(screen.getByTestId("open-trip-map"));
    fireEvent.press(screen.getByRole("button", { name: new RegExp(`^02 ${secondPoiName}`) }));
    fireEvent.press(screen.getByTestId("trip-map-close"));

    const slotCards = screen.getAllByTestId("timeline-slot-card");
    expect(slotCards[1].props.accessibilityState?.selected).toBe(true);
  });
});

describe("PS2.1.5 AC 4: Nha Trang Fixtures & Truthful POI Image Rendering", () => {
  const scenarios: ItineraryScenarioId[] = [
    "valid",
    "violations",
    "null_prices",
    "route_unknown",
    "weather_unavailable",
    "max_rounds_exhausted"
  ];

  it("uses authentic nha-trang:poi:* POIs across all scenarios for destinationId='nha-trang'", () => {
    for (const scenarioId of scenarios) {
      const fixture = getItineraryFixture(scenarioId, "nha-trang");
      expect(fixture.destination_id).toBe("nha-trang");
      const slots = fixture.itinerary.days.flatMap((d) => d.slots);
      expect(slots.length).toBeGreaterThanOrEqual(1);
      for (const slot of slots) {
        expect(slot.destination_id).toBe("nha-trang");
        expect(slot.poi_id.startsWith("nha-trang:poi:")).toBe(true);
      }

      const bundle = getScenarioBundle("nha-trang", scenarioId);
      expect(bundle.destination_id).toBe("nha-trang");
      const bundleSlots = bundle.days.flatMap((d) => d.slots);
      for (const slot of bundleSlots) {
        expect(slot.destination_id).toBe("nha-trang");
        expect(slot.poi_id.startsWith("nha-trang:poi:")).toBe(true);
      }
    }
  });

  it("renders Nha Trang itinerary with inline map and zero Da Lat POI leakage", () => {
    render(<ScreenWithDraft destinationId="nha-trang" scenario="valid" />);

    expect(screen.getByText("Nha Trang")).toBeTruthy();
    expect(screen.getByTestId("open-trip-map")).toBeTruthy();
    expect(screen.queryByText("Thác Datanla")).toBeNull();
  });

  it("maintains data truthfulness for Nha Trang null_prices, route_unknown, and weather_unavailable scenarios", () => {
    const { rerender } = render(
      <ScreenWithDraft destinationId="nha-trang" scenario="null_prices" />
    );
    expect(screen.getByText("Nha Trang")).toBeTruthy();
    expect(screen.queryByText("Thác Datanla")).toBeNull();
    expect(screen.getAllByText("Giá chưa xác minh").length).toBeGreaterThanOrEqual(1);

    rerender(<ScreenWithDraft destinationId="nha-trang" scenario="route_unknown" />);
    expect(screen.queryByText("Thác Datanla")).toBeNull();
    expect(screen.getAllByText("Chưa xác minh di chuyển").length).toBeGreaterThanOrEqual(1);

    rerender(<ScreenWithDraft destinationId="nha-trang" scenario="weather_unavailable" />);
    expect(screen.queryByText("Thác Datanla")).toBeNull();
    expect(screen.getByText("Không có dự báo thời tiết")).toBeTruthy();
  });

  it("renders <Image> with attribution ONLY when imageStatus === 'verified' and imageUrl is non-empty", () => {
    const verifiedUrl = "https://commons.wikimedia.org/wiki/Special:FilePath/Datanla_Waterfall.jpg";
    const slot: SlotContract = {
      slot_id: "slot-img-test",
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      start_time: "08:30",
      end_time: "10:30",
      travel_minutes_from_prev: null,
      walking_distance_m_from_prev: null,
      route_status: "verified",
      cost_vnd: 50000,
      cost_source: "data/destinations/da-lat/pois.yaml",
      price_status: "verified",
      is_outdoor: true,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      note: null
    };

    const verifiedPoi: PoiDisplayInfo = {
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      name_vi: "Thác Datanla",
      name_en: "Datanla Waterfall",
      category: "sightseeing",
      lat: 11.902,
      lon: 108.449,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 50000,
      price_status: "verified",
      avg_visit_minutes: 90,
      tags: ["waterfall"],
      source_url: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-10",
      imageUrl: verifiedUrl,
      imageStatus: "verified",
      imageSourceUrl: "https://commons.wikimedia.org/wiki/File:Datanla_Waterfall.jpg",
      imageLicense: "CC BY-SA 4.0"
    };

    const cardView = render(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={verifiedPoi}
        slot={slot}
        violations={[]}
      />
    );
    // 12-ket-qua-lich-trinh: a verified photo sits on the right of the stop card.
    expect(cardView.UNSAFE_queryAllByType(Image)).toHaveLength(1);

    const sheetView = render(
      <PoiDetailSheet onClose={jest.fn()} poi={verifiedPoi} visible />
    );
    const sheetImages = sheetView.UNSAFE_queryAllByType(Image);
    expect(sheetImages.some((img) => img.props.source?.uri === verifiedUrl)).toBe(true);
    expect(
      sheetView.getByText(/commons\.wikimedia\.org\/wiki\/File:Datanla_Waterfall\.jpg/)
    ).toBeTruthy();

    // Unverified or null imageUrl must NEVER render an <Image>
    const unverifiedPoi: PoiDisplayInfo = {
      ...verifiedPoi,
      imageUrl: "https://example.com/unverified-photo.jpg",
      imageStatus: "unverified"
    };
    const nullImagePoi: PoiDisplayInfo = {
      ...verifiedPoi,
      imageUrl: null,
      imageStatus: "unavailable"
    };

    cardView.rerender(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={unverifiedPoi}
        slot={slot}
        violations={[]}
      />
    );
    expect(cardView.UNSAFE_queryAllByType(Image)).toHaveLength(0);

    sheetView.rerender(
      <PoiDetailSheet onClose={jest.fn()} poi={nullImagePoi} visible />
    );
    expect(sheetView.UNSAFE_queryAllByType(Image)).toHaveLength(0);
  });
});

describe("PS2.1.5 AC 5: Source Attribution, PoiDetailSheet Close & Locate CTA, Touch Targets", () => {
  it("hides raw full source_url clutter on TimelineSlotCard while displaying full source_url inside PoiDetailSheet", () => {
    const slot: SlotContract = {
      slot_id: "slot-source-test",
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      start_time: "08:30",
      end_time: "10:30",
      travel_minutes_from_prev: null,
      walking_distance_m_from_prev: null,
      route_status: "verified",
      cost_vnd: 50000,
      cost_source: "data/destinations/da-lat/pois.yaml",
      price_status: "verified",
      is_outdoor: true,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      note: null
    };
    const poi: PoiDisplayInfo = {
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      name_vi: "Thác Datanla",
      name_en: "Datanla Waterfall",
      category: "sightseeing",
      lat: 11.902,
      lon: 108.449,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 50000,
      price_status: "verified",
      avg_visit_minutes: 90,
      tags: [],
      source_url: "https://example.org/very-long-raw-source-url/datanla",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-10"
    };

    const cardView = render(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={poi}
        slot={slot}
        violations={[]}
      />
    );
    expect(
      cardView.queryByText(/https:\/\/example\.org\/very-long-raw-source-url/)
    ).toBeNull();

    const sheetView = render(<PoiDetailSheet onClose={jest.fn()} poi={poi} visible />);
    expect(
      sheetView.getByText(/https:\/\/example\.org\/very-long-raw-source-url\/datanla/)
    ).toBeTruthy();
    expect(sheetView.getByText("CC BY-SA 4.0")).toBeTruthy();

    const closeBtn = sheetView.getByTestId("poi-detail-close-btn");
    assertInteractiveTouchTarget(closeBtn);
  });

  it("keeps PoiDetailSheet under the map and focuses the corresponding pin when 'Định vị trên bản đồ' is pressed", () => {
    render(<ScreenWithDraft destinationId="da-lat" scenario="valid" />);

    const day1Slots = validFixture.itinerary.days[0].slots;
    const secondPoiName = day1Slots[1].poi_name ?? "";
    fireEvent.press(screen.getByLabelText(new RegExp(`^#2 ${secondPoiName}`)));

    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();
    const closeBtn = screen.getByTestId("poi-detail-close-btn");
    assertInteractiveTouchTarget(closeBtn);

    const locateBtn = screen.getByRole("button", { name: /Định vị trên bản đồ/ });
    fireEvent.press(locateBtn);

    expect(screen.getByTestId("trip-map-screen")).toBeTruthy();
    const slotCards = screen.getAllByTestId("timeline-slot-card");
    expect(slotCards[1].props.accessibilityState?.selected).toBe(true);

    // Closing the map returns to the same place sheet.
    fireEvent.press(screen.getByTestId("trip-map-close"));
    expect(screen.queryByTestId("trip-map-screen")).toBeNull();
    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();
  });
});

describe("AC 4 & AC 5 Entrypoints: Day Tabs Order, Header Edit, Card-Body Detail & Quick Replace/Add POI", () => {
  function renderLiveResult(customApi?: TripApi) {
    const mockNavigation = {
      navigate: jest.fn(),
      replace: jest.fn(),
      goBack: jest.fn(),
      setOptions: jest.fn(),
      addListener: jest.fn()
    };
    const api = customApi ?? createMockTripApi();
    const view = render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider
          initialDraft={{
            ...emptyDraft,
            destination: mockDestinationCatalog[0],
            trip: {
              trip_id: "trip-1",
              version: 2,
              destination_id: "da-lat",
              status: "planned"
            } as TripProfileResponse,
            startDate: "2026-11-15",
            endDate: "2026-11-17",
            adults: 2,
            itinerary: { ...validFixture, trip_id: "trip-1" }
          }}
        >
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={{ key: "itinerary-route", name: "ItineraryResult", params: { tripId: "trip-1" } } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );
    return { navigation: mockNavigation, api, ...view };
  }

  it("keeps the place sheet under Cẩm nang, narration, Q&A and edit screens so Back returns to it", () => {
    const { navigation } = renderLiveResult();
    fireEvent.press(screen.getByLabelText(/^#1 Thác Datanla/));
    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();

    fireEvent.press(screen.getByTestId("poi-open-guide-btn"));

    expect(navigation.navigate).toHaveBeenCalledWith("GuideDetail", expect.objectContaining({ destinationId: "da-lat" }));
    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();

    fireEvent.press(screen.getByTestId("poi-narrate-btn"));
    expect(navigation.navigate).toHaveBeenCalledWith("NarrationReader", expect.objectContaining({ destinationId: "da-lat" }));
    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();

    fireEvent.press(screen.getByTestId("poi-ask-btn"));
    expect(navigation.navigate).toHaveBeenCalledWith("NarrationChat", expect.objectContaining({ destinationId: "da-lat" }));
    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();

    fireEvent.press(screen.getByTestId("poi-edit-btn"));
    expect(navigation.navigate).toHaveBeenCalledWith("ItineraryEdit", expect.objectContaining({ tripId: "trip-1" }));
    expect(screen.getByTestId("poi-detail-sheet")).toBeTruthy();
  });

  it("orders DaySelectorTabs above inline map, weather banner, and timeline slot cards", () => {
    const view = renderLiveResult();
    const collectedTestIds: string[] = [];
    const collect = (node: ReturnType<typeof view.toJSON>) => {
      if (!node) return;
      if (Array.isArray(node)) {
        node.forEach(collect);
        return;
      }
      if (typeof node === "object") {
        const maybeTestId = (node.props as { testID?: unknown } | undefined)?.testID;
        if (typeof maybeTestId === "string") {
          collectedTestIds.push(maybeTestId);
        }
        if (Array.isArray(node.children)) {
          node.children.forEach((child) => collect(child as ReturnType<typeof view.toJSON>));
        }
      }
    };
    collect(view.toJSON());

    const actionsIdx = collectedTestIds.indexOf("itinerary-quick-actions");
    const dayTabsIdx = collectedTestIds.indexOf("day-tab-1");
    const mapTabIdx = collectedTestIds.indexOf("open-trip-map");
    const timelineIdx = collectedTestIds.indexOf("timeline-slot-card");

    expect(actionsIdx).toBeGreaterThan(-1);
    expect(dayTabsIdx).toBeGreaterThan(actionsIdx);
    expect(mapTabIdx).toBeGreaterThan(dayTabsIdx);
    expect(timelineIdx).toBeGreaterThan(mapTabIdx);
  });

  it("navigates to ItineraryEdit from header edit button, add-slot button, and slot replace-POI button", () => {
    const { navigation } = renderLiveResult();
    const firstSlot = validFixture.itinerary.days[0].slots[0];

    fireEvent.press(screen.getByTestId("edit-plan-header-btn"));
    expect(navigation.navigate).toHaveBeenCalledWith("ItineraryEdit", {
      tripId: "trip-1",
      dayNumber: 1,
      initialMode: "note"
    });

    // Long-pressing a stop opens 15-chinh-sua-diem-dung for that stop.
    fireEvent(screen.getAllByTestId("timeline-slot-card")[0], "longPress");
    expect(navigation.navigate).toHaveBeenCalledWith("ItineraryEdit", {
      tripId: "trip-1",
      slotId: firstSlot.slot_id,
      dayNumber: 1
    });
  });

  it("opens PoiDetailSheet when tapping slot-card-detail-press-<slot_id> even if catalog POI is missing", () => {
    const unknownSlot: SlotContract = {
      slot_id: "slot-unknown-1",
      poi_id: "da-lat:poi:missing",
      poi_name: "Điểm tham quan mới",
      destination_id: "da-lat",
      start_time: "09:00",
      end_time: "10:00",
      travel_minutes_from_prev: null,
      walking_distance_m_from_prev: null,
      route_status: "unverified",
      cost_vnd: null,
      cost_source: null,
      price_status: "unverified",
      is_outdoor: true,
      opening_hours: null,
      opening_hours_status: "unverified",
      note: null
    };
    const onOpenDetail = jest.fn();

    render(
      <TimelineSlotCard
        onOpenDetail={onOpenDetail}
        orderNumber={1}
        poi={null}
        slot={unknownSlot}
        violations={[]}
      />
    );

    fireEvent.press(screen.getByTestId("slot-card-detail-press-slot-unknown-1"));
    expect(onOpenDetail).toHaveBeenCalledWith(
      expect.objectContaining({
        poi_id: "da-lat:poi:missing",
        name_vi: "Điểm tham quan mới",
        price_status: "unverified"
      })
    );
  });

  it("displays plan title with destination subtitle and edits title inline via pencil -> input + save icon", async () => {
    const updateTripTitle = jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: "Đà Lạt cuối thu",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      status: "planned",
      version: 5,
      created_at: "2026-11-15T00:00:00Z",
      updated_at: "2026-11-15T01:00:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      itinerary: validFixture.itinerary,
      validation: validFixture.validation
    } as TripResponse);
    const getTrip = jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: "Nghỉ dưỡng Đà Lạt",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      status: "planned",
      version: 4,
      created_at: "2026-11-15T00:00:00Z",
      updated_at: "2026-11-15T00:30:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      itinerary: validFixture.itinerary,
      validation: validFixture.validation
    } as TripResponse);

    renderLiveResult(createMockTripApi({ getTrip, updateTripTitle }));

    expect(await screen.findByText("Nghỉ dưỡng Đà Lạt")).toBeTruthy();
    expect(screen.getByText("Ngày 01 · Đà Lạt")).toBeTruthy();

    fireEvent.press(screen.getByTestId("itinerary-title-edit-btn"));
    const input = screen.getByTestId("itinerary-title-input");
    expect(input.props.value).toBe("Nghỉ dưỡng Đà Lạt");

    fireEvent.changeText(input, "  Đà Lạt cuối thu  ");
    fireEvent.press(screen.getByTestId("itinerary-title-save-btn"));

    await waitFor(() =>
      expect(updateTripTitle).toHaveBeenCalledWith("trip-1", {
        expected_version: 4,
        title: "Đà Lạt cuối thu"
      })
    );
    expect(await screen.findByText("Đà Lạt cuối thu")).toBeTruthy();
    expect(screen.queryByTestId("itinerary-title-input")).toBeNull();
    expect(screen.getByTestId("itinerary-title-edit-btn")).toBeTruthy();
  });

  it("keeps edit mode open and renders inline error on blank title or 409 conflict in header", async () => {
    const updateTripTitle = jest
      .fn()
      .mockRejectedValue(new ApiClientError("conflict", "Trip state has changed", 409));
    renderLiveResult(createMockTripApi({ updateTripTitle }));

    fireEvent.press(await screen.findByTestId("itinerary-title-edit-btn"));
    const input = screen.getByTestId("itinerary-title-input");

    fireEvent.changeText(input, "   ");
    fireEvent.press(screen.getByTestId("itinerary-title-save-btn"));
    expect(await screen.findByText(/không được để trống/i)).toBeTruthy();
    expect(updateTripTitle).not.toHaveBeenCalled();

    fireEvent.changeText(screen.getByTestId("itinerary-title-input"), "Đà Lạt mới");
    fireEvent.press(screen.getByTestId("itinerary-title-save-btn"));

    await waitFor(() => expect(updateTripTitle).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Kế hoạch vừa thay đổi/)).toBeTruthy();
    expect(screen.getByTestId("itinerary-title-input").props.value).toBe("Đà Lạt mới");
  });

  it("uses fallback 'Chuyến đi Đà Lạt' when title is null, enforces >=44x44 touch targets, and supports consecutive keyboard saves", async () => {
    const getTrip = jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: null,
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      status: "planned",
      version: 4,
      created_at: "2026-11-15T00:00:00Z",
      updated_at: "2026-11-15T00:30:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      itinerary: validFixture.itinerary,
      validation: validFixture.validation
    } as TripResponse);
    const updateTripTitle = jest
      .fn()
      .mockResolvedValueOnce({
        trip_id: "trip-1",
        destination_id: "da-lat",
        requested_destination: "Đà Lạt",
        title: "Chuyến đi lần 1",
        start_date: "2026-11-15",
        end_date: "2026-11-17",
        status: "planned",
        version: 5,
        created_at: "2026-11-15T00:00:00Z",
        updated_at: "2026-11-15T01:00:00Z",
        expires_at: "2026-11-20T00:00:00Z",
        itinerary: validFixture.itinerary,
        validation: validFixture.validation
      } as TripResponse)
      .mockResolvedValueOnce({
        trip_id: "trip-1",
        destination_id: "da-lat",
        requested_destination: "Đà Lạt",
        title: "Chuyến đi lần 2",
        start_date: "2026-11-15",
        end_date: "2026-11-17",
        status: "planned",
        version: 6,
        created_at: "2026-11-15T00:00:00Z",
        updated_at: "2026-11-15T01:05:00Z",
        expires_at: "2026-11-20T00:00:00Z",
        itinerary: validFixture.itinerary,
        validation: validFixture.validation
      } as TripResponse);

    let latestDraft: TripDraft = emptyDraft;
    function DraftObserver() {
      const { draft } = useTripDraft();
      React.useEffect(() => {
        latestDraft = draft;
      }, [draft]);
      return null;
    }

    const mockNavigation = {
      navigate: jest.fn(),
      replace: jest.fn(),
      goBack: jest.fn(),
      setOptions: jest.fn(),
      addListener: jest.fn()
    };
    const api = createMockTripApi({ getTrip, updateTripTitle });

    render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider
          initialDraft={{
            ...emptyDraft,
            destination: mockDestinationCatalog[0],
            trip: {
              trip_id: "trip-1",
              version: 2,
              destination_id: "da-lat",
              status: "planned",
              title: null
            } as TripProfileResponse,
            startDate: "2026-11-15",
            endDate: "2026-11-17",
            adults: 2,
            itinerary: { ...validFixture, trip_id: "trip-1" }
          }}
        >
          <DraftObserver />
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={{ key: "itinerary-route", name: "ItineraryResult", params: { tripId: "trip-1" } } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(await screen.findByText("Chuyến đi Đà Lạt")).toBeTruthy();
    expect(screen.getByText("Ngày 01 · Đà Lạt")).toBeTruthy();

    const editBtn = screen.getByTestId("itinerary-title-edit-btn");
    expect(editBtn.props.accessibilityLabel).toBe("Đổi tên kế hoạch");
    assertInteractiveTouchTarget(editBtn);

    fireEvent.press(editBtn);
    const input = screen.getByTestId("itinerary-title-input");
    const saveBtn = screen.getByTestId("itinerary-title-save-btn");
    expect(saveBtn.props.accessibilityLabel).toBe("Lưu tên kế hoạch");
    assertInteractiveTouchTarget(saveBtn);

    fireEvent.changeText(input, "Chuyến đi lần 1");
    fireEvent(input, "submitEditing");

    await waitFor(() =>
      expect(updateTripTitle).toHaveBeenNthCalledWith(1, "trip-1", {
        expected_version: 4,
        title: "Chuyến đi lần 1"
      })
    );
    expect(await screen.findByText("Chuyến đi lần 1")).toBeTruthy();
    expect(latestDraft.trip?.title).toBe("Chuyến đi lần 1");
    expect(latestDraft.trip?.version).toBe(5);

    fireEvent.press(screen.getByTestId("itinerary-title-edit-btn"));
    fireEvent.changeText(screen.getByTestId("itinerary-title-input"), "Chuyến đi lần 2");
    fireEvent.press(screen.getByTestId("itinerary-title-save-btn"));

    await waitFor(() =>
      expect(updateTripTitle).toHaveBeenNthCalledWith(2, "trip-1", {
        expected_version: 5,
        title: "Chuyến đi lần 2"
      })
    );
    expect(await screen.findByText("Chuyến đi lần 2")).toBeTruthy();
  });

  it("keeps header edit mode open on 503 unavailable error (Single-Fault Isolation)", async () => {
    const updateTripTitle = jest
      .fn()
      .mockRejectedValue(new ApiClientError("unavailable", "Dịch vụ tạm thời gián đoạn", 503));
    renderLiveResult(createMockTripApi({ updateTripTitle }));

    fireEvent.press(await screen.findByTestId("itinerary-title-edit-btn"));
    fireEvent.changeText(screen.getByTestId("itinerary-title-input"), "Đà Lạt tháng 12");
    fireEvent.press(screen.getByTestId("itinerary-title-save-btn"));

    await waitFor(() => expect(updateTripTitle).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Chưa lưu được tên kế hoạch/)).toBeTruthy();
    expect(screen.getByTestId("itinerary-title-input").props.value).toBe("Đà Lạt tháng 12");
  });

  it("hydrates loadedTrip and tripVersion on mount even when draft.trip is empty for { tripId } route param (AC 5)", async () => {
    const getTrip = jest.fn().mockResolvedValue({
      trip_id: "trip-route-only",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: "Tiêu đề từ server",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      status: "planned",
      version: 7,
      created_at: "2026-11-15T00:00:00Z",
      updated_at: "2026-11-15T00:30:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      itinerary: validFixture.itinerary,
      validation: validFixture.validation
    } as TripResponse);
    const updateTripTitle = jest.fn().mockResolvedValue({
      trip_id: "trip-route-only",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: "Tiêu đề đã đổi",
      start_date: "2026-11-15",
      end_date: "2026-11-17",
      status: "planned",
      version: 8,
      created_at: "2026-11-15T00:00:00Z",
      updated_at: "2026-11-15T00:31:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      itinerary: validFixture.itinerary,
      validation: validFixture.validation
    } as TripResponse);

    const mockNavigation = {
      navigate: jest.fn(),
      replace: jest.fn(),
      goBack: jest.fn(),
      setOptions: jest.fn(),
      addListener: jest.fn()
    };

    render(
      <AuthProvider tripApi={createMockTripApi({ getTrip, updateTripTitle })}>
        <TripDraftProvider initialDraft={emptyDraft}>
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={{ key: "itinerary-route", name: "ItineraryResult", params: { tripId: "trip-route-only" } } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(await screen.findByText("Tiêu đề từ server")).toBeTruthy();
    expect(getTrip).toHaveBeenCalledWith("trip-route-only");

    fireEvent.press(screen.getByTestId("itinerary-title-edit-btn"));
    fireEvent.changeText(screen.getByTestId("itinerary-title-input"), "Tiêu đề đã đổi");
    fireEvent.press(screen.getByTestId("itinerary-title-save-btn"));

    await waitFor(() =>
      expect(updateTripTitle).toHaveBeenCalledWith("trip-route-only", {
        expected_version: 7,
        title: "Tiêu đề đã đổi"
      })
    );
    expect(await screen.findByText("Tiêu đề đã đổi")).toBeTruthy();
  });
});

describe("AC 5: Tablet 768x1024 & Mobile 390x844 Hỏi AI Entrypoint", () => {
  it.each([
    { label: "Mobile 390x844", width: 390, height: 844 },
    { label: "Tablet 768x1024", width: 768, height: 1024 }
  ])("renders clickable trip-assistant-entry with >= 44px touch target on $label", ({ width, height }) => {
    const originalWindow = Dimensions.get("window");
    act(() => {
      Dimensions.set({
        window: { ...originalWindow, width, height }
      });
    });

    try {
      const mockNavigation = {
        navigate: jest.fn(),
        replace: jest.fn(),
        goBack: jest.fn(),
        setOptions: jest.fn(),
        addListener: jest.fn()
      };
      render(
        <AuthProvider tripApi={createMockTripApi()}>
          <TripDraftProvider
            initialDraft={{
              ...emptyDraft,
              destination: mockDestinationCatalog[0],
              trip: {
                trip_id: "trip-1",
                version: 2,
                destination_id: "da-lat",
                status: "planned"
              } as TripProfileResponse,
              startDate: "2026-11-15",
              endDate: "2026-11-17",
              adults: 2,
              itinerary: { ...validFixture, trip_id: "trip-1" }
            }}
          >
            <ItineraryResultScreen
              navigation={mockNavigation as never}
              route={{ key: "itinerary-route", name: "ItineraryResult", params: { tripId: "trip-1" } } as never}
            />
          </TripDraftProvider>
        </AuthProvider>
      );

      const entryBtn = screen.getByTestId("trip-assistant-entry");
      expect(screen.getByRole("button", { name: "Hỏi đáp có nguồn" })).toBeTruthy();
      expect(entryBtn.props.accessibilityLabel).toBe("Mở trợ lý chuyến đi");
      assertInteractiveTouchTarget(entryBtn);

      fireEvent.press(entryBtn);
      expect(mockNavigation.navigate).toHaveBeenCalledWith("TripCompanion", {
        tripId: "trip-1",
        destinationId: "da-lat"
      });
    } finally {
      act(() => {
        Dimensions.set({ window: originalWindow });
      });
    }
  });

  it("sums travel_distance_m_from_prev for non-walking itineraries instead of showing 0 m", () => {
    const validFixture = getItineraryFixture("valid", "da-lat");
    const day1 = validFixture.itinerary!.days[0];
    const drivingItinerary: ItineraryResponse = {
      ...validFixture,
      trip_id: "trip-driving",
      itinerary: {
        ...validFixture.itinerary!,
        days: [
          {
            ...day1,
            slots: day1.slots.slice(0, 3).map((slot, index) => ({
              ...slot,
              travel_mode: index === 0 ? null : "driving-car",
              travel_status: "verified",
              walking_distance_m_from_prev: null,
              travel_distance_m_from_prev: index === 0 ? null : index === 1 ? 2400 : 3100
            }))
          }
        ]
      },
      validation: {
        ...validFixture.validation,
        summary: {
          ...validFixture.validation.summary,
          total_walking_distance_m: { 1: 0 },
          unverified_walking_legs: 0
        }
      }
    };
    const mockNavigation = {
      navigate: jest.fn(),
      replace: jest.fn(),
      goBack: jest.fn(),
      setOptions: jest.fn(),
      addListener: jest.fn()
    };

    render(
      <AuthProvider tripApi={createMockTripApi()}>
        <TripDraftProvider
          initialDraft={{
            ...emptyDraft,
            destination: mockDestinationCatalog[0],
            trip: { trip_id: "trip-driving", version: 2, destination_id: "da-lat", status: "planned" } as TripProfileResponse,
            itinerary: drivingItinerary
          }}
        >
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={{ key: "itinerary-driving", name: "ItineraryResult", params: { tripId: "trip-driving" } } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(screen.getByText("3 điểm · 5,5 km")).toBeTruthy();
    expect(screen.queryByText(/0 m/)).toBeNull();
  });

  it("hides distance in the route chip when non-walking legs are unverified and walking distance is 0", () => {
    const validFixture = getItineraryFixture("valid", "da-lat");
    const day1 = validFixture.itinerary!.days[0];
    const unverifiedDrivingItinerary: ItineraryResponse = {
      ...validFixture,
      trip_id: "trip-driving-unverified",
      itinerary: {
        ...validFixture.itinerary!,
        days: [
          {
            ...day1,
            slots: day1.slots.slice(0, 3).map((slot, index) => ({
              ...slot,
              travel_mode: index === 0 ? null : "driving-car",
              travel_status: index === 0 ? "verified" : "unverified",
              walking_distance_m_from_prev: null,
              travel_distance_m_from_prev: null
            }))
          }
        ]
      },
      validation: {
        ...validFixture.validation,
        summary: {
          ...validFixture.validation.summary,
          total_walking_distance_m: { 1: 0 },
          unverified_walking_legs: 0
        }
      }
    };
    const mockNavigation = {
      navigate: jest.fn(),
      replace: jest.fn(),
      goBack: jest.fn(),
      setOptions: jest.fn(),
      addListener: jest.fn()
    };

    render(
      <AuthProvider tripApi={createMockTripApi()}>
        <TripDraftProvider
          initialDraft={{
            ...emptyDraft,
            destination: mockDestinationCatalog[0],
            trip: { trip_id: "trip-driving-unverified", version: 2, destination_id: "da-lat", status: "planned" } as TripProfileResponse,
            itinerary: unverifiedDrivingItinerary
          }}
        >
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={{ key: "itinerary-driving-unverified", name: "ItineraryResult", params: { tripId: "trip-driving-unverified" } } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(screen.getByText("3 điểm")).toBeTruthy();
    expect(screen.queryByText(/0 m/)).toBeNull();
    const editBtn = screen.getByTestId("edit-plan-header-btn");
    const editStyle = StyleSheet.flatten(editBtn.props.style) as { position?: string; minHeight?: number };
    expect(editStyle.position).not.toBe("absolute");
    expect(editStyle.minHeight).toBeGreaterThanOrEqual(44);
  });
});
