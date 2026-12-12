import { act, cleanup, fireEvent, render, screen } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { DestinationCatalog, TripResponse } from "../src/api/client/tourGuideApi";
import { HomeScreen, selectPriorityTrip } from "../src/features/trip/screens/HomeScreen";
import { UiLanguageContext } from "../src/config/uiLanguage";

const mockApi = { getDestinations: jest.fn(), listTrips: jest.fn() };
jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: () => ({ api: mockApi, identity: null }) }));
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

it("renders the selected trip and keeps the all-plans action explicit", async () => {
  const destinations: DestinationCatalog = { items: [{ destination_id: "da-lat", name_vi: "Đà Lạt", name_en: "Da Lat", data_version: "2026.11", timezone: "Asia/Ho_Chi_Minh" }, { destination_id: "nha-trang", name_vi: "Nha Trang", name_en: "Nha Trang", data_version: "2026.11", timezone: "Asia/Ho_Chi_Minh" }] };
  mockApi.getDestinations.mockResolvedValue(destinations);
  mockApi.listTrips.mockResolvedValue({ items: [trip({ status: "in_progress" })] });
  render(<HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch: jest.fn() })) } as never} route={{ key: "home", name: "Home" } as never} />);
  expect(await screen.findByTestId("home-priority-trip")).toBeTruthy();
  expect(screen.getAllByText("Xem tất cả").length).toBe(2);
  expect(screen.getAllByText("Đà Lạt").length).toBeGreaterThanOrEqual(1);
  expect(screen.getByText("Nha Trang")).toBeTruthy();
});

it.each([true, false])("shows English trip labels and actions when trips exist: %s", async (hasTrip) => {
  mockApi.getDestinations.mockResolvedValue({ items: [] });
  mockApi.listTrips.mockResolvedValue({ items: hasTrip ? [trip({ status: "in_progress" })] : [] });
  render(<UiLanguageContext.Provider value={{ language: "en", setLanguage: jest.fn() }}><HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch: jest.fn() })) } as never} route={{ key: "home", name: "Home" } as never} /></UiLanguageContext.Provider>);
  expect(await screen.findByRole("header", { name: "My trips" })).toBeTruthy();
  expect(screen.getAllByRole("button", { name: "View all" })).toHaveLength(2);
  expect(screen.queryByText("Chuyến đi của tôi")).toBeNull();
  expect(screen.queryByText("Xem tất cả")).toBeNull();
  if (!hasTrip) expect(screen.getByText("No active trips")).toBeTruthy();
});

it("opens a trip through the Plan tab so Back returns to the plans list", async () => {
  mockApi.getDestinations.mockResolvedValue({ items: [] });
  mockApi.listTrips.mockResolvedValue({ items: [trip({ trip_id: "trip-open", status: "planned" })] });
  const dispatch = jest.fn();
  render(<HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch })) } as never} route={{ key: "home", name: "Home" } as never} />);
  fireEvent.press(await screen.findByTestId("home-open-trip"));
  const action = dispatch.mock.calls[0][0]({ routes: [{ name: "ExploreTab", key: "e" }, { name: "PlanTab", key: "p" }], index: 0 });
  expect(action.payload.routes[1].state.routes).toEqual([{ name: "PlansList" }, { name: "ItineraryResult", params: { tripId: "trip-open" } }]);
});

it("opens general chat from the Home prompt and keeps contextual shortcuts in knowledge mode", async () => {
  mockApi.getDestinations.mockResolvedValue({ items: [] });
  mockApi.listTrips.mockResolvedValue({ items: [] });
  const dispatch = jest.fn();
  render(<HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch })) } as never} route={{ key: "home", name: "Home" } as never} />);

  fireEvent.press(await screen.findByTestId("home-quick-assistant"));
  fireEvent.press(screen.getByTestId("home-ask-food"));
  fireEvent.press(screen.getByTestId("home-ask-weather"));

  expect(dispatch.mock.calls.map(([action]) => action)).toEqual([
    { type: "JUMP_TO", payload: { name: "SessionsTab", params: { screen: "NarrationChat", params: { chatIntent: "auto" }, initial: false } } },
    { type: "JUMP_TO", payload: { name: "SessionsTab", params: { screen: "NarrationChat", params: { chatIntent: "knowledge", initialQuestion: "Món nên thử ở điểm đến?" }, initial: false } } },
    { type: "JUMP_TO", payload: { name: "SessionsTab", params: { screen: "NarrationChat", params: { chatIntent: "knowledge", initialQuestion: "Thời tiết điểm đến hôm nay thế nào?" }, initial: false } } }
  ]);
});

it("uses English for home shortcut questions when the interface is English", async () => {
  mockApi.getDestinations.mockResolvedValue({ items: [] });
  mockApi.listTrips.mockResolvedValue({ items: [] });
  const dispatch = jest.fn();
  render(<UiLanguageContext.Provider value={{ language: "en", setLanguage: jest.fn() }}><HomeScreen navigation={{ navigate: jest.fn(), getParent: jest.fn(() => ({ dispatch })) } as never} route={{ key: "home", name: "Home" } as never} /></UiLanguageContext.Provider>);
  fireEvent.press(await screen.findByTestId("home-ask-food"));
  fireEvent.press(screen.getByTestId("home-ask-weather"));
  expect(dispatch.mock.calls[0][0].payload.params.params.initialQuestion).toBe("What food should I try in the destination?");
  expect(dispatch.mock.calls[1][0].payload.params.params.initialQuestion).toBe("What is the weather like in the destination today?");
});

it("refreshes quietly on return without a loader, a duplicate mount fetch or losing content on failure", async () => {
  jest.useFakeTimers();
  try {
    mockApi.getDestinations.mockReset().mockResolvedValue({ items: [] });
    mockApi.listTrips.mockReset().mockResolvedValue({ items: [trip({ trip_id: "trip-open", status: "planned" })] });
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
    expect(mockApi.listTrips).toHaveBeenCalledWith({ limit: 50 });

    // React Navigation also emits focus right after mount: it must not refetch.
    act(() => listeners.forEach((listener) => listener()));
    expect(mockApi.listTrips).toHaveBeenCalledTimes(1);

    // Returning later refreshes in place: the trip stays visible, no full-screen loader.
    act(() => jest.advanceTimersByTime(5_000));
    mockApi.listTrips.mockRejectedValueOnce(new Error("offline"));
    act(() => listeners.forEach((listener) => listener()));
    expect(screen.queryByText("Đang chuẩn bị trang chủ…")).toBeNull();
    await act(async () => {
      await Promise.resolve();
    });
    expect(mockApi.listTrips).toHaveBeenCalledTimes(2);
    expect(screen.getByTestId("home-open-trip")).toBeTruthy();
    expect(screen.queryByText("Đang chuẩn bị trang chủ…")).toBeNull();

    // 401 during silent refresh must still surface the unauthorized state.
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
