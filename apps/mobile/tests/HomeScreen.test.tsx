import { act, cleanup, fireEvent, render, screen } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { DestinationCatalog, TripResponse } from "../src/api/client/tourGuideApi";
import { UiLanguageContext } from "../src/config/uiLanguage";
import { HomeScreen, selectPriorityTrip } from "../src/features/trip/screens/HomeScreen";

const mockApi = { getDestinations: jest.fn(), listTrips: jest.fn(), getDestinationPois: jest.fn() };
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({ api: mockApi, identity: null, logout: jest.fn() }) }));
jest.mock("../src/features/trip/TripDraftContext", () => ({ useTripDraft: () => ({ resetForDestination: jest.fn() }) }));

afterEach(cleanup);

const trip = (overrides: Partial<TripResponse>): TripResponse => ({
  trip_id: "trip",
  destination_id: "da-lat",
  requested_destination: "Đà Lạt",
  title: "Hành trình Đà Lạt",
  start_date: "2026-12-20",
  end_date: "2026-12-22",
  status: "draft",
  version: 1,
  planner_rounds: null,
  created_at: "2026-11-18T00:00:00Z",
  updated_at: "2026-11-18T00:00:00Z",
  expires_at: "2026-12-01T00:00:00Z",
  profile: null,
  ...overrides
});

it("prioritizes in-progress, then nearest planned, then newest draft", () => {
  const now = Date.parse("2026-11-18T00:00:00Z");
  const draft = trip({ trip_id: "draft", updated_at: "2026-11-17T00:00:00Z" });
  const planned = trip({ trip_id: "planned", status: "planned", start_date: "2026-11-20", updated_at: "2026-11-10T00:00:00Z" });
  const active = trip({ trip_id: "active", status: "in_progress", updated_at: "2026-11-01T00:00:00Z" });
  expect(selectPriorityTrip([draft, planned, active], now)?.trip_id).toBe("active");
  expect(selectPriorityTrip([draft, planned], now)?.trip_id).toBe("planned");
  expect(selectPriorityTrip([draft], now)?.trip_id).toBe("draft");
});

it("renders EXP-01 sections: priority trip, destinations count, food to try, and my trips", async () => {
  const destinations: DestinationCatalog = {
    items: [
      { destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", data_version: "2026.11", timezone: "Asia/Ho_Chi_Minh" },
      { destination_id: "nha-trang", name_vi: "Nha Trang", name_en: "Nha Trang", data_version: "2026.11", timezone: "Asia/Ho_Chi_Minh" }
    ]
  };
  mockApi.getDestinations.mockResolvedValue(destinations);
  mockApi.listTrips.mockResolvedValue({
    items: [trip({ trip_id: "t1", status: "in_progress" }), trip({ trip_id: "t2", status: "planned", destination_id: "nha-trang", title: "Nha Trang 4 ngày" })]
  });
  mockApi.getDestinationPois.mockResolvedValue({
    items: [
      { poi_id: "da-lat:food-1", destination_id: "da-lat", name_vi: "Bánh ướt lòng gà LONG", name_en: "Banh uot long ga LONG", category: "restaurant", opening_hours: "06:30 – 18:00", opening_hours_status: "verified" }
    ]
  });
  const navigate = jest.fn();
  render(<HomeScreen navigation={{ navigate, getParent: jest.fn(() => ({ dispatch: jest.fn() })) } as never} route={{ key: "home", name: "Home" } as never} />);

  expect(await screen.findByTestId("home-priority-trip")).toBeTruthy();
  expect(screen.getByText("Chuyến đi của bạn")).toBeTruthy();
  expect(screen.getByText("Xem tất cả")).toBeTruthy();
  expect(screen.getByText("2 điểm được hỗ trợ")).toBeTruthy();
  expect(await screen.findByText("Địa điểm nên trải nghiệm")).toBeTruthy();
  expect(screen.getByText("Bánh ướt lòng gà LONG")).toBeTruthy();
  expect(screen.getByText("Chuyến đi của tôi")).toBeTruthy();
  expect(screen.getByText("Nha Trang 4 ngày")).toBeTruthy();

  fireEvent.press(screen.getByText("2 điểm được hỗ trợ"));
  expect(navigate).toHaveBeenCalledWith("CreateTrip");
});

it.each([true, false])("shows English labels when trips exist: %s", async (hasTrip) => {
  mockApi.getDestinations.mockResolvedValue({ items: [] });
  mockApi.listTrips.mockResolvedValue({ items: hasTrip ? [trip({ status: "in_progress" })] : [] });
  mockApi.getDestinationPois.mockResolvedValue({ items: [] });
  render(
    <UiLanguageContext.Provider value={{ language: "en", setLanguage: jest.fn() }}>
      <HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch: jest.fn() })) } as never} route={{ key: "home", name: "Home" } as never} />
    </UiLanguageContext.Provider>
  );
  expect(await screen.findByRole("header", { name: "Destinations" })).toBeTruthy();
  expect(screen.queryByText("Chuyến đi của tôi")).toBeNull();
  if (hasTrip) {
    expect(screen.getByRole("header", { name: "Your trip" })).toBeTruthy();
  } else {
    expect(screen.getByText("No active trips")).toBeTruthy();
  }
});

it("opens a trip through the Plan tab so Back returns to the plans list", async () => {
  mockApi.getDestinations.mockResolvedValue({ items: [] });
  mockApi.listTrips.mockResolvedValue({ items: [trip({ trip_id: "trip-open", status: "planned" })] });
  mockApi.getDestinationPois.mockResolvedValue({ items: [] });
  const dispatch = jest.fn();
  render(<HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch })) } as never} route={{ key: "home", name: "Home" } as never} />);
  fireEvent.press(await screen.findByTestId("home-open-trip"));
  const action = dispatch.mock.calls[0][0]({ routes: [{ name: "ExploreTab", key: "e" }, { name: "PlanTab", key: "p" }], index: 0 });
  expect(action.payload.routes[1].state.routes).toEqual([{ name: "PlansList" }, { name: "ItineraryResult", params: { tripId: "trip-open" } }]);
});

it("opens general chat from the Home search prompt", async () => {
  mockApi.getDestinations.mockResolvedValue({ items: [] });
  mockApi.listTrips.mockResolvedValue({ items: [] });
  mockApi.getDestinationPois.mockResolvedValue({ items: [] });
  const dispatch = jest.fn();
  render(<HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch })) } as never} route={{ key: "home", name: "Home" } as never} />);

  fireEvent.press(await screen.findByTestId("home-quick-assistant"));
  expect(dispatch).toHaveBeenCalledWith(expect.objectContaining({
    type: "JUMP_TO",
    payload: expect.objectContaining({
      name: "SessionsTab",
      params: expect.objectContaining({ screen: "AssistantChat", initial: false })
    })
  }));
});

it("refreshes quietly on return without a loader, a duplicate mount fetch or losing content on failure", async () => {
  jest.useFakeTimers();
  try {
    mockApi.getDestinations.mockReset().mockResolvedValue({ items: [] });
    mockApi.listTrips.mockReset().mockResolvedValue({ items: [trip({ trip_id: "trip-open", status: "planned" })] });
    mockApi.getDestinationPois.mockReset().mockResolvedValue({ items: [] });
    const listeners: Array<() => void> = [];
    const navigation = {
      navigate: jest.fn(),
      getParent: jest.fn(() => ({ dispatch: jest.fn() })),
      addListener: jest.fn((_event: string, callback: () => void) => {
        listeners.push(callback);
        return jest.fn();
      })
    };
    render(<HomeScreen navigation={navigation as never} route={{ key: "home", name: "Home" } as never} />);
    expect(await screen.findByTestId("home-open-trip")).toBeTruthy();
    expect(mockApi.listTrips).toHaveBeenCalledTimes(1);

    act(() => listeners.forEach((listener) => listener()));
    expect(mockApi.listTrips).toHaveBeenCalledTimes(1);

    act(() => jest.advanceTimersByTime(5_000));
    mockApi.listTrips.mockRejectedValueOnce(new Error("offline"));
    act(() => listeners.forEach((listener) => listener()));
    expect(screen.queryByLabelText("Đang chuẩn bị trang chủ…")).toBeNull();
    expect(await screen.findByTestId("home-refresh-error")).toBeTruthy();
    expect(mockApi.listTrips).toHaveBeenCalledTimes(2);
    expect(screen.getByTestId("home-open-trip")).toBeTruthy();

    fireEvent.press(screen.getByTestId("home-refresh-retry"));
    await act(async () => { await Promise.resolve(); });
    expect(mockApi.listTrips).toHaveBeenCalledTimes(3);
    expect(screen.queryByTestId("home-refresh-error")).toBeNull();

    act(() => jest.advanceTimersByTime(5_000));
    mockApi.listTrips.mockRejectedValueOnce(new ApiClientError("unauthorized", "Expired", 401));
    act(() => listeners.forEach((listener) => listener()));
    expect(await screen.findByText("Cần đăng nhập lại")).toBeTruthy();
  } finally {
    jest.useRealTimers();
  }
});

it("pushes quick-action screens onto ExploreStack so Back returns to Home", async () => {
  mockApi.getDestinations.mockResolvedValue({
    items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", data_version: "2026.11", timezone: "Asia/Ho_Chi_Minh" }]
  });
  mockApi.listTrips.mockResolvedValue({
    items: [trip({ trip_id: "trip-1", status: "in_progress", itinerary: { trip_id: "trip-1", destination_id: "da-lat", version: 1, status: "confirmed", validation_status: "valid", days: [] } as never })]
  });
  mockApi.getDestinationPois.mockResolvedValue({ items: [] });
  const navigate = jest.fn();
  render(<HomeScreen navigation={{ navigate, getParent: jest.fn(() => ({ dispatch: jest.fn() })) } as never} route={{ key: "home", name: "Home" } as never} />);

  fireEvent.press(await screen.findByTestId("home-quick-guide"));
  fireEvent.press(screen.getByTestId("home-quick-sessions"));
  fireEvent.press(screen.getByTestId("home-quick-preferences"));
  fireEvent.press(screen.getByTestId("home-quick-plans"));

  expect(navigate).toHaveBeenNthCalledWith(1, "GuideList");
  expect(navigate).toHaveBeenNthCalledWith(2, "NarrationChat", { chatIntent: "knowledge", destinationId: "da-lat" });
  expect(navigate).toHaveBeenNthCalledWith(3, "MemoryList");
  expect(navigate).toHaveBeenNthCalledWith(4, "IncidentReport", { tripId: "trip-1", destinationId: "da-lat" });
});
