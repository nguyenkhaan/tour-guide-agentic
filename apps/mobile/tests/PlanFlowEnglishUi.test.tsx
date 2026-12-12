import { cleanup, fireEvent, render, screen } from "@testing-library/react-native";

import { UiLanguageContext } from "../src/config/uiLanguage";
import { useAuth } from "../src/features/auth/AuthContext";
import { BookingScreen } from "../src/features/booking/BookingScreen";
import { IncidentReportScreen } from "../src/features/incident/screens/IncidentReportScreen";
import { TraceSummaryScreen } from "../src/features/trace/screens/TraceSummaryScreen";
import { TripDraftProvider } from "../src/features/trip/TripDraftContext";
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { PlansListScreen } from "../src/features/trip/screens/PlansListScreen";

jest.mock("../src/features/auth/AuthContext", () => ({ useAuth: jest.fn() }));
afterEach(() => { cleanup(); jest.clearAllMocks(); });

const nav = {
  navigate: jest.fn(),
  goBack: jest.fn(),
  canGoBack: jest.fn(() => true),
  addListener: jest.fn(() => jest.fn()),
  getParent: jest.fn()
} as never;

const sampleTrip = {
  trip_id: "trip-en-1",
  destination_id: "da-lat",
  title: "Da Lat Escape",
  status: "planned" as const,
  version: 1,
  start_date: "2026-12-12",
  end_date: "2026-12-13",
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
  profile: { budget_vnd: { total: 2_000_000 } },
  completed_slot_ids: [],
  itinerary: {
    days: [
      {
        day_number: 1,
        date: "2026-12-12",
        slots: [
          {
            slot_id: "slot-1",
            poi_id: "da-lat:poi:001",
            poi_name: "Ga Đà Lạt",
            start_time: "09:00:00",
            end_time: "10:30:00",
            travel_mode: "driving-car" as const,
            travel_status: "verified" as const,
            travel_minutes_from_prev: 10,
            cost_vnd: 50000,
            price_status: "verified" as const,
            opening_hours: "07:00-17:00",
            opening_hours_status: "verified" as const,
            is_outdoor: true
          }
        ]
      }
    ]
  },
  validation: { violations: [], summary: { total_cost_vnd: 50000, has_incomplete_budget: false, total_activity_minutes: {}, total_walking_distance_m: {}, unverified_walking_legs: 0 } },
  validation_status: "valid" as const,
  weather_status: { "2026-12-12": "available" as const }
};

function wrapEn(children: React.ReactNode, api: Record<string, unknown>, bookingApi?: Record<string, unknown>) {
  (useAuth as jest.Mock).mockReturnValue({
    api,
    tripApi: api,
    bookingApi: bookingApi ?? {},
    identity: { email: "traveler@example.com", role: "traveler", user_id: "u-1" },
    logout: jest.fn()
  });
  return (
    <UiLanguageContext.Provider value={{ language: "en", setLanguage: jest.fn() }}>
      <TripDraftProvider>{children}</TripDraftProvider>
    </UiLanguageContext.Provider>
  );
}

it("renders PlansListScreen in English when system language is en", async () => {
  const api = {
    listTrips: jest.fn().mockResolvedValue({ items: [sampleTrip], next_cursor: null }),
    getDestinations: jest.fn().mockResolvedValue({ items: [] }),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] })
  };
  render(wrapEn(<PlansListScreen navigation={nav} route={{ key: "p", name: "PlansList" } as never} />, api));
  expect((await screen.findAllByText("Plans")).length).toBeGreaterThanOrEqual(2);
  expect(await screen.findByText("All")).toBeTruthy();
  expect(screen.getByLabelText("Sort: Newest")).toBeTruthy();
  expect(screen.getByText("Upcoming")).toBeTruthy();
});

it("renders ItineraryResultScreen quick actions and header in English when system language is en", async () => {
  const api = {
    getTrip: jest.fn().mockResolvedValue(sampleTrip),
    getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    getDestinationRestrictions: jest.fn().mockResolvedValue({ items: [] }),
    getDestinationWeather: jest.fn().mockResolvedValue({ weather: null }),
    getTripReviews: jest.fn().mockResolvedValue({
      trip_id: sampleTrip.trip_id,
      destination_id: "da-lat",
      version: 1,
      review_round: 1,
      has_high_findings: false,
      missing_reviewers: [],
      reports: [
        { reviewer: "local_expert", verdict: "approve", findings: [] },
        { reviewer: "budget_checker", verdict: "approve", findings: [] },
        { reviewer: "safety_reviewer", verdict: "approve", findings: [] }
      ]
    })
  };
  render(
    wrapEn(
      <ItineraryResultScreen navigation={nav} route={{ key: "i", name: "ItineraryResult", params: { tripId: sampleTrip.trip_id } } as never} />,
      api
    )
  );
  // Chips show short labels; the full English names are their accessibility labels.
  expect(await screen.findByLabelText("Mock booking")).toBeTruthy();
  expect(screen.getByLabelText("Report incident")).toBeTruthy();
  expect(screen.getByText("Cited Q&A")).toBeTruthy();
  expect(screen.getByLabelText("Activity trace")).toBeTruthy();
  expect(screen.getByText("Edit profile")).toBeTruthy();
  expect(screen.getByLabelText("Re-optimize plan")).toBeTruthy();
  expect(screen.getByText("Delete plan")).toBeTruthy();
  expect(screen.getByText("Edit")).toBeTruthy();
});

it("renders IncidentReportScreen in English when system language is en", async () => {
  const api = {
    getTrip: jest.fn().mockResolvedValue(sampleTrip),
    resumeIncident: jest.fn().mockResolvedValue({ status: "idle", options: [], affected_slot_ids: [] }),
    reportIncident: jest.fn()
  };
  render(
    wrapEn(
      <IncidentReportScreen navigation={nav} route={{ key: "inc", name: "IncidentReport", params: { tripId: sampleTrip.trip_id, destinationId: "da-lat" } } as never} />,
      api
    )
  );
  expect(await screen.findByText("Running late")).toBeTruthy();
  expect(screen.getByText("Feeling tired")).toBeTruthy();
  expect(screen.getByText("Place closed")).toBeTruthy();
  expect(screen.getByText("Bad weather")).toBeTruthy();
  fireEvent.press(screen.getByTestId("incident-type-delay"));
  fireEvent.press(screen.getByTestId("incident-next-scope"));
  expect(await screen.findByText("Find adjustment options")).toBeTruthy();
});

it("renders BookingScreen in English when system language is en", async () => {
  const bookingApi = {
    history: jest.fn().mockResolvedValue({ items: [] }),
    search: jest.fn().mockResolvedValue({
      destination_id: "da-lat",
      total_planned_cost_vnd: 500000,
      budget_remaining_vnd: 1500000,
      items: [{ option_id: "opt-1", name: "Pine Hill Hotel", price_vnd: 450000, cancellation_policy: "Free cancel 24h" }]
    })
  };
  render(
    wrapEn(
      <BookingScreen navigation={nav} route={{ key: "b", name: "Booking", params: { tripId: sampleTrip.trip_id } } as never} />,
      {},
      bookingApi
    )
  );
  expect(await screen.findByText("Mock booking")).toBeTruthy();
  expect(screen.getByText("Simulation only — no real payment")).toBeTruthy();
  expect(await screen.findByText("Available options")).toBeTruthy();
  expect(screen.getByText("Hold mock booking")).toBeTruthy();
});

it("renders TraceSummaryScreen in English including incident node label when system language is en", async () => {
  const api = {
    getTrip: jest.fn().mockResolvedValue(sampleTrip),
    getTraceSummary: jest.fn().mockResolvedValue({ total_api_cost_usd: 0.01, cost_status: "complete", truncated: false }),
    listTripTraces: jest.fn().mockResolvedValue({
      items: [
        {
          event_id: "ev-1",
          event_type: "workflow_step",
          node: "incident",
          status: "success",
          duration_ms: 1200,
          created_at: "2026-12-12T10:00:00Z"
        }
      ],
      next_cursor: null
    })
  };
  render(
    wrapEn(
      <TraceSummaryScreen navigation={nav} route={{ key: "t", name: "TraceSummary", params: { tripId: sampleTrip.trip_id, destinationId: "da-lat" } } as never} />,
      api
    )
  );
  expect(await screen.findByText("Activity trace")).toBeTruthy();
  expect(await screen.findByText("Incident handling")).toBeTruthy();
  expect(screen.getAllByText("Completed").length).toBeGreaterThanOrEqual(1);
});
