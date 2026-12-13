import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { ItineraryResponse, TripApi, TripPlanningMemories, TripProfileResponse } from "../src/api/client/tourGuideApi";
import { AuthProvider, useAuth } from "../src/features/auth/AuthContext";
import { AppButton } from "../src/components/AppButton";
import type { RootStackParamList } from "../src/navigation/types";
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";
import { PlanGeneratingScreen } from "../src/features/trip/screens/PlanGeneratingScreen";
import { TripProfileSummaryScreen } from "../src/features/trip/screens/TripProfileSummaryScreen";
import { emptyDraft, TripDraftProvider, type TripDraft } from "../src/features/trip/TripDraftContext";

const trip = { trip_id: "trip-1", version: 2, status: "ready_for_plan" } as TripProfileResponse;
const itinerary = {
  trip_id: "trip-1",
  status: "planned",
  version: 3,
  validation_status: "warning",
  planner_rounds: 2,
  itinerary: { destination_id: "da-lat", days: [] }
} as unknown as ItineraryResponse;
const savedPace = { memory_id: "saved-pace", label: "Nhịp độ: Thong thả", kind: "pace", scope: "global", sensitivity: "normal" } as const;
const food = { memory_id: "food", label: "Ăn chay", kind: "food_preference", scope: "destination", destination_id: "da-lat", sensitivity: "normal" } as const;

function planningMemories(overrides: Partial<TripPlanningMemories> = {}): TripPlanningMemories {
  return { trip_id: trip.trip_id, trip_version: trip.version, destination_id: "da-lat", candidates: [], applied: [], overridden: [], unavailable_applied_count: 0, ...overrides };
}

function tripApi(createItinerary: TripApi["createItinerary"]): TripApi {
  return { getDestinations: jest.fn(), createTripProfile: jest.fn(), updateTripProfile: jest.fn(), createTripSuggestions: jest.fn(), createItinerary };
}

function renderScreen(Screen: React.ComponentType<any>, api: TripApi, draft: Partial<TripDraft>) {
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn(), addListener: jest.fn() };
  return { navigation, ...renderWith(Screen, api, draft, navigation) };
}

function renderWith(Screen: React.ComponentType<any>, api: TripApi, draft: Partial<TripDraft>, navigation: object) {
  return render(
    <AuthProvider tripApi={api}>
      <TripDraftProvider initialDraft={{ ...emptyDraft, ...draft }}>
        <Screen navigation={navigation} route={{ key: "k", name: "x" }} />
      </TripDraftProvider>
    </AuthProvider>
  );
}

function renderWithTripOnly(api: TripApi, params?: RootStackParamList["PlanGenerating"]) {
  const navigation = { replace: jest.fn(), goBack: jest.fn() };
  const expiry = Date.now() + 60_000;
  function Flow() {
    const { rememberTripOnlyMemory } = useAuth();
    const [planning, setPlanning] = React.useState(false);
    return planning ? <PlanGeneratingScreen navigation={navigation as never} route={{ key: "plan", name: "PlanGenerating", params }} pollIntervalMs={10} /> : <>
      <AppButton label="Nhận mã tạm" onPress={() => {
        rememberTripOnlyMemory({ constraint_id: "temp-this", trip_id: trip.trip_id, destination_id: "da-lat", expires_at: new Date(expiry).toISOString(), storage: "session_only" });
        rememberTripOnlyMemory({ constraint_id: "temp-other", trip_id: "other-trip", destination_id: "da-lat", expires_at: new Date(expiry).toISOString(), storage: "session_only" });
      }} />
      <AppButton label="Thêm lưu ý tạm mới" onPress={() => {
        rememberTripOnlyMemory({ constraint_id: "temp-new", trip_id: trip.trip_id, destination_id: "da-lat", expires_at: new Date(Date.now() + 60_000).toISOString(), storage: "session_only" });
      }} />
      <AppButton label="Mở lập lịch" onPress={() => setPlanning(true)} />
    </>;
  }
  render(<AuthProvider tripApi={api}><TripDraftProvider initialDraft={{ ...emptyDraft, trip }}><Flow /></TripDraftProvider></AuthProvider>);
  fireEvent.press(screen.getByRole("button", { name: "Nhận mã tạm" }));
  return { navigation, expiry };
}

describe("PlanGeneratingScreen", () => {
  it.each(["sync", "runs"])("passes only this trip's receipt when replanning via %s", async (transport) => {
    const replanRequest = { expected_version: trip.version };
    const create = jest.fn();
    const replan = jest.fn().mockResolvedValue(transport === "runs" ? { status: "completed", result: itinerary } : itinerary);
    const api = { ...tripApi(create), ...(transport === "runs" ? { startReplanRun: replan } : { replanItinerary: replan }) };
    const { navigation } = renderWithTripOnly(api, { mode: "replan", tripId: trip.trip_id, replanRequest });
    fireEvent.press(screen.getByRole("button", { name: "Mở lập lịch" }));

    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: trip.trip_id }));
    expect(replan.mock.calls[0].slice(0, 2)).toEqual([trip.trip_id, { ...replanRequest, session_constraint_ids: ["temp-this"] }]);
    expect(replanRequest).toEqual({ expected_version: trip.version });
    expect(create).not.toHaveBeenCalled();
  });

  it.each([
    [false, "Tiếp tục không dùng lưu ý tạm"],
    [true, "Tiếp tục với lưu ý còn hiệu lực"]
  ])("asks before continuing after expiry with a new receipt present: %s", async (hasNewReceipt, actionLabel) => {
    const create = jest.fn().mockResolvedValue(itinerary);
    const { navigation, expiry } = renderWithTripOnly(tripApi(create));
    const now = jest.spyOn(Date, "now").mockReturnValue(expiry + 1);
    try {
      if (hasNewReceipt) fireEvent.press(screen.getByRole("button", { name: "Thêm lưu ý tạm mới" }));
      fireEvent.press(screen.getByRole("button", { name: "Mở lập lịch" }));
      await screen.findByText("Lưu ý tạm không còn khả dụng");
      expect(create).not.toHaveBeenCalled();
      fireEvent.press(screen.getByRole("button", { name: actionLabel }));
      await waitFor(() => expect(navigation.replace).toHaveBeenCalled());
      expect(create).toHaveBeenCalledWith(trip.trip_id, trip.version, expect.any(AbortSignal), ...(hasNewReceipt ? [["temp-new"]] : []));
    } finally {
      now.mockRestore();
    }
  });

  it("resumes the existing run when the temporary receipt expires during a polling outage", async () => {
    const create = jest.fn();
    const startItineraryRun = jest.fn().mockResolvedValue({ run_id: "run-1", status: "running" });
    const getItineraryRunStatus = jest.fn().mockRejectedValue(new ApiClientError("unavailable", "offline"));
    const { navigation, expiry } = renderWithTripOnly({
      ...tripApi(create), startItineraryRun, getItineraryRunStatus
    });
    fireEvent.press(screen.getByRole("button", { name: "Mở lập lịch" }));
    const retry = await screen.findByRole("button", { name: "Thử lại" });
    expect(startItineraryRun).toHaveBeenCalledWith(trip.trip_id, trip.version, ["temp-this"]);
    const now = jest.spyOn(Date, "now").mockReturnValue(expiry + 1);
    try {
      getItineraryRunStatus.mockResolvedValueOnce({ run_id: "run-1", status: "completed", result: itinerary });
      fireEvent.press(retry);

      await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: trip.trip_id }));
      expect(getItineraryRunStatus).toHaveBeenLastCalledWith(trip.trip_id, "run-1");
      expect(startItineraryRun).toHaveBeenCalledTimes(1);
      expect(create).not.toHaveBeenCalled();
    } finally {
      now.mockRestore();
    }
  });

  it("stops after a server rejects the temporary receipt and lets the user decide", async () => {
    const create = jest.fn().mockRejectedValue(new ApiClientError("unexpected", "Trip-only constraint not found or expired", 404));
    renderWithTripOnly(tripApi(create));
    fireEvent.press(screen.getByRole("button", { name: "Mở lập lịch" }));
    expect(await screen.findByText("Lưu ý tạm không còn khả dụng")).toBeTruthy();
    expect(create).toHaveBeenCalledWith(trip.trip_id, trip.version, expect.any(AbortSignal), ["temp-this"]);
    expect(create).toHaveBeenCalledTimes(1);
  });

  it("calls createItinerary once with the trip version and opens the result", async () => {
    const createItinerary = jest.fn().mockResolvedValue(itinerary);
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), { trip });

    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(createItinerary).toHaveBeenCalledTimes(1);
    expect(createItinerary).toHaveBeenCalledWith("trip-1", 2, expect.any(AbortSignal));
  });

  it.each(["trip-1", "another-trip"])("scopes synchronous exclusions to %s", async (tripId) => {
    const createItinerary = jest.fn().mockResolvedValue(itinerary);
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), {
      trip, planningMemorySelection: { tripId, excludedIds: [savedPace.memory_id] }
    });
    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: trip.trip_id }));
    const excludedArgs = tripId === trip.trip_id ? [undefined, [savedPace.memory_id]] : [];
    expect(createItinerary).toHaveBeenCalledWith(trip.trip_id, trip.version, expect.any(AbortSignal), ...excludedArgs);
  });

  it("returns to the summary when the backend rejects stale memory selections", async () => {
    const create = jest.fn().mockRejectedValue(new ApiClientError("conflict", "Planning memories changed; refresh the selection", 409));
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(create), {
      trip, planningMemorySelection: { tripId: trip.trip_id, excludedIds: [savedPace.memory_id] }
    });
    fireEvent.press(await screen.findByRole("button", { name: "Xem lại sở thích" }));
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
    expect(navigation.navigate).not.toHaveBeenCalled();
    expect(create).toHaveBeenCalledTimes(1);
  });

  it("on 409 sends the user back to the profile instead of retrying the stale version", async () => {
    const createItinerary = jest.fn().mockRejectedValue(new ApiClientError("conflict", "Trip version conflict", 409));
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), { trip });

    expect(await screen.findByText("Hồ sơ đã thay đổi hoặc chưa sẵn sàng để lập lịch.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    fireEvent.press(screen.getByRole("button", { name: "Tạo lại hồ sơ" }));

    expect(navigation.navigate).toHaveBeenCalledWith("TripBasic");
    expect(createItinerary).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Chưa tạo được lịch trình")).toBeTruthy();
  });

  it("retries an unavailable planner with the same version", async () => {
    const createItinerary = jest
      .fn()
      .mockRejectedValueOnce(new ApiClientError("unavailable", "down", 503))
      .mockResolvedValueOnce(itinerary);
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), { trip });

    fireEvent.press(await screen.findByRole("button", { name: "Thử lại" }));

    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(createItinerary).toHaveBeenLastCalledWith("trip-1", 2, expect.any(AbortSignal));
  });

  it("does not show fake percentage progress", () => {
    renderScreen(PlanGeneratingScreen, tripApi(jest.fn(() => new Promise<ItineraryResponse>(() => undefined))), { trip });

    expect(screen.queryByText(/%$/)).toBeNull();
    expect(screen.getByText(/Đã chờ 0:00/)).toBeTruthy();
  });
});

describe("planner run in flight", () => {
  it("Hủy aborts the planner request, clears the in-flight flag and returns to the profile", async () => {
    let received: AbortSignal | undefined;
    const createItinerary = jest.fn(
      (_tripId: string, _version: number, signal?: AbortSignal) =>
        new Promise<ItineraryResponse>((_, reject) => {
          received = signal;
          signal?.addEventListener("abort", () => reject(new ApiClientError("cancelled", "Đã hủy")));
        })
    );
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), { trip });

    fireEvent.press(screen.getByRole("button", { name: "Hủy" }));

    expect(received?.aborted).toBe(true);
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(createItinerary).toHaveBeenCalledTimes(1));
    expect(screen.queryByText("Chưa tạo được lịch trình")).toBeNull();
  });

  it("summary allows planning again after a cancelled run", async () => {
    const createItinerary = jest.fn(
      (_tripId: string, _version: number, signal?: AbortSignal) =>
        new Promise<ItineraryResponse>((_, reject) => {
          signal?.addEventListener("abort", () => reject(new ApiClientError("cancelled", "Đã hủy")));
        })
    );
    const api = tripApi(createItinerary);
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip }}>
          <PlanGeneratingScreen navigation={navigation as never} route={{ key: "a", name: "PlanGenerating" }} />
          <TripProfileSummaryScreen navigation={navigation as never} route={{ key: "b", name: "TripProfileSummary" }} />
        </TripDraftProvider>
      </AuthProvider>
    );
    expect(screen.getByRole("button", { name: "Đang tạo lịch trình…" })).toBeTruthy();

    fireEvent.press(screen.getByRole("button", { name: "Hủy" }));

    expect(await screen.findByRole("button", { name: "Tạo lịch trình với AI" })).toBeTruthy();
  });

  it("does not navigate when the result arrives after the user left the screen", async () => {
    let resolve: (value: ItineraryResponse) => void = () => undefined;
    const createItinerary = jest.fn(() => new Promise<ItineraryResponse>((done) => (resolve = done)));
    const { navigation, unmount } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), { trip });

    unmount();
    resolve(itinerary);
    await Promise.resolve();

    expect(navigation.replace).not.toHaveBeenCalled();
  });

  it("summary disables planning while a run for this trip is in flight", () => {
    renderScreen(TripProfileSummaryScreen, tripApi(jest.fn()), { trip, planningTripId: "trip-1" });

    const button = screen.getByRole("button", { name: "Đang tạo lịch trình…" });
    expect(button.props.accessibilityState.disabled).toBe(true);
  });

  it("shows current-trip overrides before planning and separates applied items after a saved plan", async () => {
    const getTripPlanningMemories = jest.fn().mockResolvedValue(planningMemories({
      trip_version: itinerary.version, trip_pace: "packed",
      candidates: [{ ...savedPace, status: "trip_override" }, { ...food, status: "eligible" }],
      applied: [food], overridden: [savedPace], unavailable_applied_count: 1
    }));
    renderScreen(TripProfileSummaryScreen, { ...tripApi(jest.fn()), getTripPlanningMemories }, {
      trip: { ...trip, version: itinerary.version }, itinerary
    });
    const choices = within(await screen.findByTestId("planning-memory-choices"));
    expect(await choices.findByText("Ưu tiên nhịp độ của chuyến: Nhanh · Check-in.")).toBeTruthy();
    expect(choices.queryByRole("checkbox", { name: savedPace.label })).toBeNull();
    expect(choices.getByRole("checkbox", { name: food.label, checked: true })).toBeTruthy();

    const applied = within(screen.getByTestId("planning-memory-applied"));
    expect(applied.getByText(food.label)).toBeTruthy();
    expect(applied.getByText(savedPace.label)).toBeTruthy();
    expect(applied.getByText("Sở thích được thay bằng lựa chọn của chuyến")).toBeTruthy();
    expect(applied.getByText("Không còn xem được chi tiết của 1 sở thích đã dùng.")).toBeTruthy();
  });

  it("retries a planning-memory read and handles an empty list", async () => {
    const getTripPlanningMemories = jest.fn().mockRejectedValueOnce(new ApiClientError("unavailable", "offline"))
      .mockResolvedValueOnce(planningMemories());
    renderScreen(TripProfileSummaryScreen, { ...tripApi(jest.fn()), getTripPlanningMemories }, { trip });
    expect(await screen.findByText("Chưa tải được danh sách sở thích.")).toBeTruthy();
    fireEvent.press(screen.getByRole("button", { name: "Tải lại sở thích" }));
    expect(await screen.findByText("Chưa có sở thích đã lưu phù hợp với chuyến này.")).toBeTruthy();
    expect(getTripPlanningMemories).toHaveBeenCalledTimes(2);
  });

  it("summary displays the saved planning profile and the pace applied by memory", () => {
    const profile: TripProfileResponse["profile"] = {
      route: "plan", destination_id: "da-lat", start_date: "2026-11-26", end_date: "2026-11-27",
      travelers: { adults: 2, children: [7], child_heights_cm: [120] },
      budget_vnd: { total: 1000000, includes: ["stay", "tickets"] },
      language: "en", transport: "walking", interests: ["photography"],
      lodging: { mode: "auto", drop_off_or_checkin_before_sightseeing: true }, hard_constraints: ["Không leo dốc"]
    };
    const finished = {
      ...itinerary,
      planning_profile: profile,
      memory_context: {
        effective_pace: "relaxed", pace_source: "memory", max_activity_minutes_per_day: 360,
        applied_memory_count: 1, excluded_candidate_count: 0, deprioritized_candidate_count: 0,
        applied_memories: [{ memory_id: "memory-pace", updated_at: "2026-11-20T00:00:00Z" }], overridden_memories: [],
        session_constraint_count: 0, requires_preference_confirmation: false, has_unverified_constraints: false
      }
    } satisfies ItineraryResponse;
    renderScreen(TripProfileSummaryScreen, tripApi(jest.fn()), {
      trip: { ...trip, version: finished.version, profile: { ...profile, transport: "car" } },
      itinerary: finished
    });
    expect(screen.getByText("Thong thả · Từ sở thích đã ghi nhớ")).toBeTruthy();
    expect(screen.getByText("Đi bộ")).toBeTruthy();
    expect(screen.getByText("Lưu trú, Vé tham quan")).toBeTruthy();
    expect(screen.getByText("Tiếng Anh")).toBeTruthy();
    expect(screen.getByText("120 cm")).toBeTruthy();
    expect(screen.getByText("Nhiếp ảnh")).toBeTruthy();
    expect(screen.getByText("Không leo dốc")).toBeTruthy();
    expect(screen.getByText("360 phút")).toBeTruthy();
  });

  it("summary offers the finished itinerary", () => {
    const { navigation } = renderScreen(TripProfileSummaryScreen, tripApi(jest.fn()), { trip, itinerary });

    fireEvent.press(screen.getByRole("button", { name: "Xem lịch trình" }));

    expect(navigation.navigate).toHaveBeenCalledWith("ItineraryResult");
  });
});

describe("ItineraryResultScreen", () => {
  it("renders the real timeline and map experience with destination header", () => {
    const populatedItinerary = getItineraryFixture("valid", "da-lat");
    renderScreen(ItineraryResultScreen, tripApi(jest.fn()), { trip, itinerary: populatedItinerary });

    expect(screen.getByText("Ngày 01 · Đà Lạt")).toBeTruthy();
    expect(screen.getAllByTestId("timeline-slot-card").length).toBeGreaterThan(0);
    expect(screen.getByTestId("open-trip-map")).toBeTruthy();
  });
});
