import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { TourGuideApi, TripApi, TripResponse } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { AgentSessionsScreen } from "../src/features/conversation/screens/AgentSessionsScreen";
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { TripBasicScreen } from "../src/features/trip/screens/TripBasicScreen";
import { emptyDraft, TripDraftProvider } from "../src/features/trip/TripDraftContext";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";

const validFixture = getItineraryFixture("valid", "da-lat");

function createTripApiMock(overrides: Partial<jest.Mocked<TripApi>> = {}): jest.Mocked<TripApi> {
  return {
    getDestinations: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createTripSuggestions: jest.fn(),
    createItinerary: jest.fn(),
    startItineraryRun: jest.fn(),
    getItineraryRunStatus: jest.fn(),
    cancelItineraryRun: jest.fn(),
    getTrip: jest.fn<ReturnType<NonNullable<TripApi["getTrip"]>>, Parameters<NonNullable<TripApi["getTrip"]>>>().mockResolvedValue({
      trip_id: "trip-from-list",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: "Chuyến Đà Lạt từ Kế hoạch",
      start_date: "2026-12-20",
      end_date: "2026-12-22",
      status: "planned",
      version: 2,
      planner_rounds: 1,
      created_at: "2026-11-13T00:00:00Z",
      updated_at: "2026-11-13T00:00:00Z",
      expires_at: "2026-11-20T00:00:00Z",
      weather_status: { "2026-12-20": "available" },
      validation: validFixture.validation,
      itinerary: validFixture.itinerary
    } as TripResponse),
    listTrips: jest.fn().mockResolvedValue({ items: [] }),
    ...overrides
  };
}

function createFullApiMock(overrides: Partial<jest.Mocked<TourGuideApi>> = {}): jest.Mocked<TourGuideApi> {
  return {
    getLiveness: jest.fn(),
    getSession: jest.fn(),
    register: jest.fn(),
    login: jest.fn(),
    requestPasswordReset: jest.fn(),
    verifyPasswordReset: jest.fn(),
    confirmPasswordReset: jest.fn(),
    refresh: jest.fn(),
    logout: jest.fn(),
    getDestinations: jest.fn(),
    getDestinationPois: jest.fn(),
    getDestinationRoutePaths: jest.fn(),
    getDestinationWeather: jest.fn(),
    getTrip: jest.fn(),
    listTrips: jest.fn().mockResolvedValue({ items: [] }),
    deleteTrip: jest.fn(),
    createTrip: jest.fn(),
    updateTrip: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createTripSuggestions: jest.fn(),
    createItinerary: jest.fn(),
    startItineraryRun: jest.fn(),
    getItineraryRunStatus: jest.fn(),
    cancelItineraryRun: jest.fn(),
    narrate: jest.fn(),
    startNarrationRun: jest.fn(),
    getNarrationRun: jest.fn(),
    getProfile: jest.fn(),
    updateProfile: jest.fn(),
    listAgentSessions: jest.fn().mockResolvedValue({ items: [] }),
    getAgentSession: jest.fn(),
    createAgentSession: jest.fn(),
    updateAgentSession: jest.fn(),
    deleteAgentSession: jest.fn(),
    listSessionMessages: jest.fn(),
    createSessionMessage: jest.fn(),
    createAssistantChatSession: jest.fn(),
    sendAssistantChatMessage: jest.fn(),
    ...overrides
  };
}

describe("Phase 2 PlansList navigation & tripId hydration", () => {
  it("hydrates ItineraryResultScreen from route.params.tripId when draft has no trip or itinerary (AC 2)", async () => {
    const tripApi = createTripApiMock();
    const navigation = { navigate: jest.fn(), replace: jest.fn(), goBack: jest.fn(), addListener: jest.fn() };

    render(
      <AuthProvider tripApi={tripApi}>
        <TripDraftProvider initialDraft={emptyDraft}>
          <ItineraryResultScreen
            navigation={navigation as never}
            route={{
              key: "itinerary-result",
              name: "ItineraryResult",
              params: { tripId: "trip-from-list" }
            } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(tripApi.getTrip).toHaveBeenCalledWith("trip-from-list"));
    expect(await screen.findByTestId("itinerary-result-screen")).toBeTruthy();
    expect(screen.queryByTestId("tab-timeline")).toBeNull();

    fireEvent.press(screen.getByTestId("bottom-tab-plan"));
    expect(navigation.navigate).toHaveBeenCalledWith("PlansList");
  });

  it("displays an error state instead of fake itinerary when getTrip(tripId) fails with 503 (AC 2)", async () => {
    const tripApi = createTripApiMock({
      getTrip: jest
        .fn<ReturnType<NonNullable<TripApi["getTrip"]>>, Parameters<NonNullable<TripApi["getTrip"]>>>()
        .mockRejectedValue(new ApiClientError("unavailable", "Không tải được lịch trình", 503))
    });
    const navigation = { navigate: jest.fn(), replace: jest.fn(), goBack: jest.fn(), addListener: jest.fn() };

    render(
      <AuthProvider tripApi={tripApi}>
        <TripDraftProvider initialDraft={emptyDraft}>
          <ItineraryResultScreen
            navigation={navigation as never}
            route={{
              key: "itinerary-err",
              name: "ItineraryResult",
              params: { tripId: "trip-missing" }
            } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(tripApi.getTrip).toHaveBeenCalledWith("trip-missing"));
    expect(await screen.findByText(/Không tải được lịch trình|Thử lại/i)).toBeTruthy();
  });

  it("wires bottom-tab-plan on AgentSessionsScreen and TripBasicScreen to PlansList (AC 1)", async () => {
    const fullApi = createFullApiMock();
    const tabDispatch = jest.fn();
    const sessionsNav = { navigate: jest.fn(), replace: jest.fn(), goBack: jest.fn(), getParent: () => ({ dispatch: tabDispatch }) };

    render(
      <AuthProvider api={fullApi}>
        <AgentSessionsScreen
          navigation={sessionsNav as never}
          route={{ key: "sessions", name: "AgentSessions" } as never}
        />
      </AuthProvider>
    );

    fireEvent.press(await screen.findByTestId("bottom-tab-plan"));
    expect(tabDispatch).toHaveBeenCalledWith(expect.objectContaining({ type: "JUMP_TO", payload: { name: "PlanTab" } }));

    const tripNav = { navigate: jest.fn(), replace: jest.fn(), goBack: jest.fn(), addListener: jest.fn() };
    render(
      <AuthProvider api={fullApi}>
        <TripDraftProvider
          initialDraft={{ ...emptyDraft, destination: mockDestinationCatalog[0] }}
        >
          <TripBasicScreen
            navigation={tripNav as never}
            route={{ key: "trip-basic", name: "TripBasic" } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    const planTabs = screen.getAllByTestId("bottom-tab-plan");
    fireEvent.press(planTabs[planTabs.length - 1]);
    expect(tripNav.navigate).toHaveBeenCalledWith("PlansList");
  });
});
