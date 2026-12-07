import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import {
  createTourGuideApi,
  type DestinationPoiCatalog,
  type TripApi,
  type TripProfileResponse,
  type TripResponse
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ItineraryEditScreen } from "../src/features/trip/screens/ItineraryEditScreen";
import { emptyDraft, TripDraftProvider } from "../src/features/trip/TripDraftContext";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";
import type { RootStackParamList } from "../src/navigation/types";

const fixture = getItineraryFixture("valid", "da-lat");
const tripItinerary = { ...fixture, trip_id: "trip-1", version: 3 };

const samplePoiCatalog: DestinationPoiCatalog = {
  destination_id: "da-lat",
  bounds: { north: 12.1, south: 11.65, east: 108.55, west: 108.2 },
  items: [
    {
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      name_vi: "Thác Datanla",
      name_en: "Datanla Waterfall",
      category: "sightseeing",
      lat: 11.9028,
      lon: 108.4489,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 120000,
      price_status: "verified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: 90,
      tags: ["waterfall"],
      source_url: "https://example.org/datanla",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14"
    },
    {
      poi_id: "da-lat:poi:002",
      destination_id: "da-lat",
      name_vi: "Ga Đà Lạt",
      name_en: "Da Lat Railway Station",
      category: "culture",
      lat: 11.9417,
      lon: 108.4549,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 50000,
      price_status: "verified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: 45,
      tags: ["heritage", "train"],
      source_url: "https://example.org/ga-da-lat",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14"
    },
    {
      poi_id: "da-lat:poi:005",
      destination_id: "da-lat",
      name_vi: "Vườn hoa Đà Lạt",
      name_en: "Da Lat Flower Gardens",
      category: "nature",
      lat: 11.9482,
      lon: 108.4487,
      opening_hours: "Mo-Su 07:00-18:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 100000,
      price_status: "verified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: 75,
      tags: ["flowers", "park"],
      source_url: "https://example.org/flower-garden",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14"
    }
  ]
};

function createTripApi(overrides: Partial<TripApi> = {}): TripApi {
  return {
    getDestinations: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createItinerary: jest.fn(),
    getTrip: jest.fn().mockResolvedValue({
      trip_id: "trip-1",
      destination_id: "da-lat",
      version: 3,
      status: "planned",
      itinerary: tripItinerary.itinerary,
      validation: tripItinerary.validation
    } as TripResponse),
    getDestinationPois: jest.fn().mockResolvedValue(samplePoiCatalog),
    patchItinerary: jest.fn().mockResolvedValue({
      applied: true,
      candidate: tripItinerary.itinerary,
      validation: tripItinerary.validation,
      version: 4
    }),
    replanItinerary: jest.fn().mockResolvedValue(fixture),
    ...overrides
  };
}

function renderEdit({
  tripApi,
  slotId = "slot-day1-1",
  routeParams
}: {
  tripApi?: TripApi;
  slotId?: string;
  routeParams?: Partial<RootStackParamList["ItineraryEdit"]>;
} = {}) {
  const navigation = { goBack: jest.fn(), navigate: jest.fn(), replace: jest.fn() };
  const params: RootStackParamList["ItineraryEdit"] = {
    tripId: "trip-1",
    ...(slotId ? { slotId } : {}),
    ...routeParams
  };
  const route = { key: "itinerary-edit", name: "ItineraryEdit" as const, params };
  const api = tripApi ?? createTripApi();
  const initialDraft = {
    ...emptyDraft,
    trip: {
      trip_id: "trip-1",
      destination_id: "da-lat",
      version: 3,
      status: "planned"
    } as TripProfileResponse,
    itinerary: tripItinerary
  };

  render(
    <AuthProvider tripApi={api}>
      <TripDraftProvider initialDraft={initialDraft}>
        <ItineraryEditScreen navigation={navigation as never} route={route as never} />
      </TripDraftProvider>
    </AuthProvider>
  );

  return { api, navigation };
}

describe("AC 7: Structured 3-Section Stop Edit & Sorted/Filtered Area Stops Catalog", () => {
  it("renders 3 structured sections without mode tabs, keeps save disabled until dirty, and commits atomic update_slot", async () => {
    const { api, navigation } = renderEdit();

    const stopCard = await screen.findByTestId("edit-stop-info-card");
    expect(screen.getByTestId("edit-start-time-input")).toBeTruthy();
    expect(screen.getByTestId("edit-end-time-input")).toBeTruthy();
    expect(screen.getByTestId("edit-note-input")).toBeTruthy();
    expect(screen.queryByText("Đổi giờ")).toBeNull();
    expect(screen.queryByText("Đổi điểm")).toBeNull();

    const saveBtn = screen.getByTestId("apply-itinerary-edit");
    expect(saveBtn.props.accessibilityState.disabled).toBe(true);

    fireEvent.press(stopCard);
    expect(await screen.findByTestId("area-poi-catalog-screen")).toBeTruthy();
    await screen.findByTestId("area-poi-item-da-lat:poi:002");

    // Sort selector inside AreaPoiCatalogModal
    const sortBtn = screen.getByTestId("area-poi-sort-btn");
    fireEvent.press(sortBtn);
    const alphaOption = screen.queryByText("Tên A-Z");
    if (alphaOption) {
      fireEvent.press(alphaOption);
    }

    const orderedCards = screen.getAllByTestId(/^area-poi-item-/);
    expect(orderedCards.map((el) => el.props.testID)).toEqual([
      "area-poi-item-da-lat:poi:002",
      "area-poi-item-da-lat:poi:001",
      "area-poi-item-da-lat:poi:005"
    ]);

    // Selecting a POI updates Section 1 without immediately committing patchItinerary
    const selectAction =
      screen.queryByTestId("select-poi-da-lat:poi:002") ??
      screen.getByTestId("select-and-save-poi-da-lat:poi:002");
    fireEvent.press(selectAction);
    expect(api.patchItinerary).not.toHaveBeenCalled();
    expect(screen.queryByTestId("area-poi-catalog-screen")).toBeNull();

    fireEvent.changeText(screen.getByTestId("edit-start-time-input"), "09:00");
    fireEvent.changeText(screen.getByTestId("edit-end-time-input"), "10:15");
    fireEvent.changeText(screen.getByTestId("edit-note-input"), "Đi tàu cổ");

    expect(screen.getByTestId("apply-itinerary-edit").props.accessibilityState.disabled).toBe(false);
    fireEvent.press(screen.getByTestId("apply-itinerary-edit"));

    await waitFor(() =>
      expect(api.patchItinerary).toHaveBeenCalledWith("trip-1", {
        kind: "update_slot",
        expected_version: 3,
        slot_id: "slot-day1-1",
        poi_id: "da-lat:poi:002",
        start_time: "09:00",
        end_time: "10:15",
        note: "Đi tàu cổ"
      })
    );
    await waitFor(() => expect(api.getTrip).toHaveBeenCalledWith("trip-1"));
    expect(navigation.goBack).toHaveBeenCalledTimes(1);
  });
});

describe("AC 8: AI Optimize / Replan Screen Routing to Live PlanGenerating Run & API Contract", () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("navigates to PlanGenerating in replan mode when 'Thực hiện tối ưu' is pressed", async () => {
    const { api, navigation } = renderEdit({
      slotId: "",
      routeParams: { initialMode: "replan" }
    });

    fireEvent.press(await screen.findByText("Ưu tiên trong nhà"));
    fireEvent.changeText(screen.getByLabelText("Ghi chú thêm"), "Bớt di chuyển buổi chiều");
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    await waitFor(() =>
      expect(navigation.navigate).toHaveBeenCalledWith(
        "PlanGenerating",
        expect.objectContaining({
          mode: "replan",
          tripId: "trip-1",
          replanRequest: expect.objectContaining({
            expected_version: 3,
            preferences: expect.arrayContaining(["indoor"]),
            instruction: "Bớt di chuyển buổi chiều"
          })
        })
      )
    );
    expect(api.replanItinerary).not.toHaveBeenCalled();
  });

  it("TourGuideApi.startReplanRun posts to /api/trips/{trip_id}/itinerary/replan/runs without user_id", async () => {
    const runStatus = {
      run_id: "run-replan-1",
      trip_id: "trip-1",
      destination_id: "da-lat",
      status: "running",
      current_step: "gather_facts",
      round: 1,
      steps: [],
      result: null,
      error_detail: null,
      updated_at: "2026-11-16T10:00:00Z"
    };
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(runStatus), {
        status: 202,
        headers: { "content-type": "application/json" }
      })
    );

    const api = createTourGuideApi({
      baseUrl: "http://127.0.0.1:4000",
      getAccessToken: () => "synthetic-token"
    });
    const apiRecord = api as unknown as Record<string, unknown>;
    expect(typeof apiRecord.startReplanRun).toBe("function");

    const startReplanRun = apiRecord.startReplanRun as (
      tripId: string,
      body: Record<string, unknown>
    ) => Promise<typeof runStatus>;
    const response = await startReplanRun("trip-1", {
      expected_version: 3,
      target_days: [2],
      preferences: ["indoor"]
    });

    expect(response.run_id).toBe("run-replan-1");
    const req = fetchSpy.mock.calls[0][0] as Request;
    expect(req.url).toBe("http://127.0.0.1:4000/api/trips/trip-1/itinerary/replan/runs");
    expect(req.method).toBe("POST");
    const sent = await req.json();
    expect(sent).toEqual({
      expected_version: 3,
      target_days: [2],
      preferences: ["indoor"]
    });
    expect(JSON.stringify(sent)).not.toContain("user_id");
  });
});
