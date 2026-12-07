import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type {
  DestinationPoiCatalog,
  ItineraryRunStatusResponse,
  TripApi,
  TripProfileResponse,
  TripResponse
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { TimelineSlotCard } from "../src/features/trip/components/TimelineSlotCard";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";
import type { SlotContract } from "../src/features/trip/models/itineraryContracts";
import { describeRule } from "../src/features/trip/models/violationCopy";
import { ItineraryEditScreen } from "../src/features/trip/screens/ItineraryEditScreen";
import { PlanGeneratingScreen } from "../src/features/trip/screens/PlanGeneratingScreen";
import { TripProfileSummaryScreen } from "../src/features/trip/screens/TripProfileSummaryScreen";
import { emptyDraft, TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";

const fixture = getItineraryFixture("valid", "da-lat");
const tripItinerary = { ...fixture, trip_id: "trip-1", version: 3 };

const lodgingCatalog: DestinationPoiCatalog = {
  destination_id: "da-lat",
  bounds: { north: 12.1, south: 11.65, east: 108.55, west: 108.2 },
  items: [
    {
      poi_id: "da-lat:poi:026",
      destination_id: "da-lat",
      name_vi: "Ana Mandara Villas",
      name_en: "Ana Mandara Villas Dalat",
      category: "accommodation",
      lat: 11.9467,
      lon: 108.4239,
      opening_hours: null,
      opening_hours_status: "unverified",
      ticket_price_vnd: null,
      price_status: "unverified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: null,
      tags: ["accommodation", "resort"],
      source_url: null,
      license: null,
      verified_at: "2026-11-14"
    },
    {
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      name_vi: "Thác Datanla",
      name_en: "Datanla Waterfall",
      category: "sightseeing",
      lat: 11.9028,
      lon: 108.4489,
      opening_hours: "Mo-Su 07:30-16:30",
      opening_hours_status: "verified",
      ticket_price_vnd: 80000,
      price_status: "verified",
      star_rating_status: "unverified",
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: 90,
      tags: ["waterfall"],
      source_url: null,
      license: null,
      verified_at: "2026-11-14"
    }
  ]
};

describe("Lodging itinerary UI & contracts (AC 7)", () => {
  it("renders Vietnamese lodging role badges on TimelineSlotCard for lodging_* roles only", () => {
    const baseSlot = fixture.itinerary.days[0].slots[0];
    const cases: Array<[string, string]> = [
      ["lodging_checkin", "Nhận phòng"],
      ["lodging_luggage_dropoff", "Gửi hành lý"],
      ["lodging_departure", "Xuất phát"],
      ["lodging_return", "Về chỗ nghỉ"],
      ["lodging_checkout", "Trả phòng"]
    ];

    for (const [role, expectedLabel] of cases) {
      const slotWithRole = {
        ...baseSlot,
        destination_id: "da-lat",
        slot_id: `slot-${role}`,
        slot_role: role
      } as unknown as SlotContract;
      const view = render(
        <TimelineSlotCard
          onOpenDetail={jest.fn()}
          orderNumber={1}
          poi={null}
          slot={slotWithRole}
          violations={[]}
        />
      );
      expect(view.getByTestId(`slot-role-badge-slot-${role}`)).toBeTruthy();
      expect(view.getByText(expectedLabel)).toBeTruthy();
      view.unmount();
    }

    const activitySlot = {
      ...baseSlot,
      destination_id: "da-lat",
      slot_id: "slot-activity",
      slot_role: "activity"
    } as unknown as SlotContract;
    const activityView = render(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={null}
        slot={activitySlot}
        violations={[]}
      />
    );
    expect(activityView.queryByTestId("slot-role-badge-slot-activity")).toBeNull();
  });

  it("provides Vietnamese copy for every lodging_* validator rule", () => {
    const lodgingRules = [
      "lodging_missing_accommodation",
      "lodging_inconsistent_accommodation",
      "lodging_selected_mismatch",
      "lodging_poi_category_invalid",
      "lodging_missing_arrival",
      "lodging_arrival_order_invalid",
      "lodging_missing_return",
      "lodging_missing_departure",
      "lodging_missing_checkout",
      "lodging_return_after_checkout",
      "lodging_hours_unverified",
      "lodging_luggage_dropoff_unverified",
      "lodging_checkin_before_verified_time",
      "lodging_checkout_after_verified_time"
    ];

    for (const rule of lodgingRules) {
      const copy = describeRule(rule);
      expect(copy.title).not.toBe("Cần kiểm tra lại hoạt động này");
      expect(copy.title.length).toBeGreaterThan(3);
      expect(copy.hint.length).toBeGreaterThan(3);
    }
  });

  it("syncs trip.version from trip_version when startItineraryRun returns needs_clarification", async () => {
    const trip = {
      trip_id: "trip-1",
      version: 2,
      status: "ready_for_plan",
      destination_id: "da-lat"
    } as TripProfileResponse;

    const clarificationRun = {
      run_id: "run-1",
      trip_id: "trip-1",
      destination_id: "da-lat",
      status: "needs_clarification",
      current_step: null,
      round: 0,
      steps: [],
      result: null,
      trip_version: 7,
      clarification_questions: [
        {
          question_id: "q-lodging",
          field: "accommodation",
          prompt: "Bạn muốn lưu trú ở đâu?",
          answer_type: "text",
          required: true,
          suggested_options: ["Ana Mandara Villas", "Để AI gợi ý chỗ nghỉ phù hợp", "Không cần lưu trú"],
          allow_custom_input: false
        }
      ],
      error_detail: null,
      updated_at: "2026-11-20T05:00:00Z"
    } as unknown as ItineraryRunStatusResponse;

    const api: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      startItineraryRun: jest.fn().mockResolvedValue(clarificationRun)
    };
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    let observedVersion: number | undefined;

    function DraftSpy() {
      const { draft } = useTripDraft();
      observedVersion = draft.trip?.version;
      return null;
    }

    render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip }}>
          <DraftSpy />
          <PlanGeneratingScreen
            navigation={navigation as never}
            route={{ key: "gen", name: "PlanGenerating" } as never}
            pollIntervalMs={15}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("TripSuggestions"));
    expect(observedVersion).toBe(7);
  });

  it("renders confirmed lodging preference row in TripProfileSummaryScreen", () => {
    const tripWithLodging = {
      trip_id: "trip-1",
      version: 3,
      status: "ready_for_plan",
      destination_id: "da-lat",
      profile: {
        route: "plan",
        language: "vi",
        destination_id: "da-lat",
        start_date: "2026-12-20",
        end_date: "2026-12-22",
        travelers: { adults: 2, children: [] },
        budget_vnd: { total: 5000000 },
        interests: ["nature"],
        lodging: {
          mode: "selected",
          accommodation_poi_id: "da-lat:poi:026",
          drop_off_or_checkin_before_sightseeing: true
        }
      }
    } as unknown as TripProfileResponse;

    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    render(
      <AuthProvider tripApi={{ getDestinations: jest.fn() } as unknown as TripApi}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip: tripWithLodging }}>
          <TripProfileSummaryScreen
            navigation={navigation as never}
            route={{ key: "sum", name: "TripProfileSummary" } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(screen.getByText("Chỗ nghỉ")).toBeTruthy();
    expect(screen.getByText(/Ana Mandara Villas|da-lat:poi:026/)).toBeTruthy();
  });

  it("lets replan mode select catalog accommodation & arrival-first toggle and serializes structured lodging fields", async () => {
    const api: TripApi = {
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
      getDestinationPois: jest.fn().mockResolvedValue(lodgingCatalog)
    };
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    const initialDraft = {
      ...emptyDraft,
      trip: { trip_id: "trip-1", destination_id: "da-lat", version: 3, status: "planned" } as TripProfileResponse,
      itinerary: tripItinerary
    };

    render(
      <AuthProvider tripApi={api}>
        <TripDraftProvider initialDraft={initialDraft}>
          <ItineraryEditScreen
            navigation={navigation as never}
            route={{ key: "edit", name: "ItineraryEdit", params: { tripId: "trip-1" } } as never}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(screen.getByTestId("replan-lodging-mode-auto")).toBeTruthy();
    expect(screen.getByTestId("replan-lodging-mode-selected")).toBeTruthy();
    expect(screen.getByTestId("replan-lodging-mode-none")).toBeTruthy();

    fireEvent.press(screen.getByTestId("replan-lodging-mode-selected"));
    fireEvent.press(screen.getByTestId("replan-select-accommodation-btn"));

    expect(await screen.findByTestId("area-poi-catalog-screen")).toBeTruthy();
    expect(await screen.findByTestId("area-poi-item-da-lat:poi:026")).toBeTruthy();
    expect(screen.queryByTestId("area-poi-item-da-lat:poi:001")).toBeNull();

    fireEvent.press(screen.getByTestId("select-and-save-poi-da-lat:poi:026"));
    expect(screen.queryByTestId("area-poi-catalog-screen")).toBeNull();

    fireEvent.press(screen.getByTestId("replan-lodging-arrival-first-chip"));
    fireEvent.press(screen.getByTestId("replan-itinerary-button"));

    await waitFor(() =>
      expect(navigation.navigate).toHaveBeenCalledWith("PlanGenerating", {
        mode: "replan",
        tripId: "trip-1",
        replanRequest: expect.objectContaining({
          expected_version: 3,
          lodging_mode: "selected",
          accommodation_poi_id: "da-lat:poi:026",
          drop_off_or_checkin_before_sightseeing: false
        })
      })
    );
  });
});
