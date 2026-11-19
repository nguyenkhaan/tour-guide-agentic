import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { ItineraryResponse, TripApi, TripProfileResponse } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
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

function tripApi(createItinerary: TripApi["createItinerary"]): TripApi {
  return { getDestinations: jest.fn(), createTripProfile: jest.fn(), updateTripProfile: jest.fn(), createTripSuggestions: jest.fn(), createItinerary };
}

function renderScreen(Screen: React.ComponentType<any>, api: TripApi, draft: Partial<TripDraft>) {
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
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

describe("PlanGeneratingScreen", () => {
  it("calls createItinerary once with the trip version and opens the result", async () => {
    const createItinerary = jest.fn().mockResolvedValue(itinerary);
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), { trip });

    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", { tripId: "trip-1" }));
    expect(createItinerary).toHaveBeenCalledTimes(1);
    expect(createItinerary).toHaveBeenCalledWith("trip-1", 2, expect.any(AbortSignal));
  });

  it("on 409 sends the user back to the profile instead of retrying the stale version", async () => {
    const createItinerary = jest.fn().mockRejectedValue(new ApiClientError("conflict", "Trip version conflict", 409));
    const { navigation } = renderScreen(PlanGeneratingScreen, tripApi(createItinerary), { trip });

    expect(await screen.findByText("Hồ sơ đã thay đổi hoặc chưa sẵn sàng để lập lịch.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    fireEvent.press(screen.getByRole("button", { name: "Tạo lại hồ sơ" }));

    expect(navigation.navigate).toHaveBeenCalledWith("TripBasic");
    expect(createItinerary).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Đang lập kế hoạch")).toBeTruthy();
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

    expect(screen.getByText("Đà Lạt")).toBeTruthy();
    expect(screen.getByText("Lịch trình")).toBeTruthy();
    expect(screen.getByText("Bản đồ")).toBeTruthy();
  });
});
