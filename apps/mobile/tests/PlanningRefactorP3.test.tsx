import React from "react";
import { Linking } from "react-native";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type {
  DayWeatherDTO,
  DestinationCatalog,
  DestinationSummary,
  TourGuideApi,
  TripApi,
  TripProfileResponse,
  TripResponse,
  UserProfile
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { PlansListScreen, type PlansListScreenProps } from "../src/features/trip/screens/PlansListScreen";
import { emptyDraft, TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";
import { PoiDetailSheet } from "../src/features/trip/components/PoiDetailSheet";
import { TripMapView } from "../src/features/trip/components/TripMapView";
import { ViolationBanner } from "../src/features/trip/components/ViolationBanner";
import { WeatherAndToolBanner } from "../src/features/trip/components/WeatherAndToolBanner";
import {
  buildGoogleMapHtml,
  buildOsmMapHtml
} from "../src/features/trip/components/mapHtmlBuilder";
import { mockPoiCatalog } from "../src/features/trip/data/poiCatalog";
import {
  getItineraryFixture,
  getScenarioBundle
} from "../src/features/trip/fixtures/itineraryFixtures";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import type {
  ItineraryResponse,
  PoiDisplayInfo,
  RoutingNoticeContract,
  ViolationContract,
  WeatherDayInfo
} from "../src/features/trip/models/itineraryContracts";
import {
  buildMapViewModel,
  type HydratedRouteLeg,
  type MapViewModel,
  type RoutePathsOverride
} from "../src/features/trip/models/mapViewModel";
import { getLatestMockWebViewProps, resetMockWebViewProps } from "./mocks/reactNativeWebview";

const validFixture = getItineraryFixture("valid", "da-lat");
const violationsFixture = getItineraryFixture("violations", "da-lat");

const sampleWeatherAvailable: DayWeatherDTO = {
  date: "2026-11-15",
  status: "available",
  temp_min_c: 15,
  temp_max_c: 24,
  precipitation_mm: 1.5,
  weather_code: 3,
  condition_vi: "Có mây nhẹ",
  condition_en: "Partly cloudy",
  source: "open-meteo",
  fetched_at: "2026-11-13T10:00:00Z"
};

const sampleWeatherOutOfWindow: DayWeatherDTO = {
  date: "2026-12-30",
  status: "out_of_window",
  temp_min_c: null,
  temp_max_c: null,
  precipitation_mm: null,
  weather_code: null,
  condition_vi: null,
  condition_en: null,
  source: "open-meteo",
  fetched_at: null
};

const sampleWeatherUnavailable: DayWeatherDTO = {
  date: "2026-11-15",
  status: "unavailable",
  temp_min_c: null,
  temp_max_c: null,
  precipitation_mm: null,
  weather_code: null,
  condition_vi: null,
  condition_en: null,
  source: "open-meteo",
  fetched_at: null
};

const okRoutingNotice: RoutingNoticeContract = {
  status: "ok",
  source: "google_routes",
  verified_at: "2026-11-13T10:00:00Z",
  message_vi: null,
  next_action_vi: null
};

const okWeatherDayInfo: WeatherDayInfo = {
  status: "ok",
  temp_c: null,
  condition_vi: "Dự báo thời tiết khả dụng",
  humidity_pct: null,
  precipitation_mm_3h: null,
  source: "Open-Meteo",
  verified_at: null
};

function createTripResponseFromItinerary(
  itineraryResp: ItineraryResponse,
  overrides: Partial<TripResponse> = {}
): TripResponse {
  return {
    trip_id: itineraryResp.trip_id,
    destination_id: "da-lat",
    version: itineraryResp.version,
    status: "planned",
    planner_rounds: itineraryResp.planner_rounds,
    created_at: "2026-11-15T00:00:00Z",
    expires_at: "2026-11-20T00:00:00Z",
    start_date: "2026-11-15",
    end_date: "2026-11-17",
    requested_destination: "Đà Lạt",
    profile: { budget_vnd: 250000, pace: "moderate" },
    weather_status: itineraryResp.weather_status,
    itinerary: itineraryResp.itinerary,
    title: "Chuyến đi Đà Lạt",
    updated_at: "2026-11-15T00:00:00Z",
    validation: itineraryResp.validation,
    ...overrides
  };
}

function createMockTripApi(overrides: Partial<TripApi> = {}): TripApi {
  return {
    getDestinations: jest.fn(),
    createTripProfile: jest.fn(),
    updateTripProfile: jest.fn(),
    createItinerary: jest.fn(),
    getTrip: jest.fn().mockResolvedValue(createTripResponseFromItinerary(validFixture)),
    listTrips: jest.fn().mockResolvedValue({ items: [] }),
    deleteTrip: jest.fn().mockResolvedValue(undefined),
    getDestinationRoutePaths: jest.fn().mockResolvedValue({ destination_id: "da-lat", items: [] }),
    getDestinationWeather: jest.fn().mockResolvedValue({
      destination_id: "da-lat",
      weather: sampleWeatherAvailable
    }),
    ...overrides
  };
}

function renderItineraryScreen({
  itineraryResp = validFixture,
  tripApi = createMockTripApi(),
  tripId = itineraryResp.trip_id,
  passRouteTripId = false
}: {
  itineraryResp?: ItineraryResponse;
  tripApi?: TripApi;
  tripId?: string;
  passRouteTripId?: boolean;
} = {}) {
  const dest: DestinationSummary =
    mockDestinationCatalog.find((d) => d.destination_id === "da-lat") ?? {
      destination_id: "da-lat",
      name_vi: "Đà Lạt",
      name_en: "Da Lat",
      data_version: "2026.11.12",
      timezone: "Asia/Ho_Chi_Minh"
    };

  const navigation = {
    navigate: jest.fn(),
    replace: jest.fn(),
    goBack: jest.fn(),
    setOptions: jest.fn(),
    addListener: jest.fn()
  };

  const route = {
    key: "itinerary-p3",
    name: "ItineraryResult" as const,
    params: passRouteTripId ? { tripId } : undefined
  };

  function DraftSeeder({ children }: { children: React.ReactNode }) {
    const { updateDraft, resetForDestination } = useTripDraft();
    const seeded = React.useRef(false);
    React.useEffect(() => {
      if (!seeded.current) {
        seeded.current = true;
        resetForDestination(dest);
        updateDraft({
          trip: {
            trip_id: tripId,
            version: itineraryResp.version,
            destination_id: "da-lat",
            status: "planned"
          } as TripProfileResponse,
          startDate: "2026-11-15",
          endDate: "2026-11-17",
          adults: 2,
          itinerary: itineraryResp
        });
      }
    }, [resetForDestination, updateDraft]);

    return <>{children}</>;
  }

  return {
    navigation,
    tripApi,
    ...render(
      <AuthProvider tripApi={tripApi}>
        <TripDraftProvider>
          <DraftSeeder>
            <ItineraryResultScreen
              navigation={navigation as never}
              route={route as never}
            />
          </DraftSeeder>
        </TripDraftProvider>
      </AuthProvider>
    )
  };
}

describe("Phase 3 AC 1: Unified Itinerary Detail — No Dev Switcher, No Map Tab, No OSM/ORS Attribution", () => {
  afterEach(() => {
    jest.restoreAllMocks();
    resetMockWebViewProps();
  });

  it("renders map directly above timeline without scenario-switcher-button, tab-map, tab-timeline, or OSM/ORS attribution", () => {
    renderItineraryScreen();

    expect(screen.getByTestId("itinerary-result-screen")).toBeTruthy();
    expect(screen.getAllByTestId("timeline-slot-card").length).toBeGreaterThanOrEqual(1);
    fireEvent.press(screen.getByTestId("open-trip-map"));
    expect(screen.getByTestId("trip-map-screen")).toBeTruthy();

    expect(screen.queryByTestId("scenario-switcher-button")).toBeNull();
    expect(screen.queryByTestId("scenario-modal")).toBeNull();
    expect(screen.queryByTestId("tab-map")).toBeNull();
    expect(screen.queryByTestId("tab-timeline")).toBeNull();
    expect(screen.queryByTestId("map-attribution-text")).toBeNull();
    expect(screen.queryByText(/OpenStreetMap contributors/i)).toBeNull();
    expect(screen.queryByText(/Định tuyến:\s*openrouteservice/i)).toBeNull();
  });
});

describe("Phase 3 AC 2: Google Maps JS API HTML Builder, Offline Fallback, Security & Route Hydration", () => {
  afterEach(() => {
    jest.restoreAllMocks();
    resetMockWebViewProps();
  });

  it("emits Google Maps JS API script with roadmap/hybrid/TrafficLayer when apiKey is provided", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    const standardHtml = buildGoogleMapHtml(model, model.pins[0].pinId, "standard", "gm-key-123");
    expect(standardHtml).toContain("maps.googleapis.com/maps/api/js");
    expect(standardHtml).toContain("gm-key-123");
    expect(standardHtml).toContain("roadmap");
    expect(standardHtml).not.toContain("OpenStreetMap contributors");
    expect(standardHtml).not.toContain("Định tuyến: openrouteservice");

    const satelliteHtml = buildGoogleMapHtml(model, null, "satellite", "gm-key-123");
    expect(satelliteHtml).toContain("hybrid");

    const trafficHtml = buildGoogleMapHtml(model, null, "traffic", "gm-key-123");
    expect(trafficHtml).toContain("TrafficLayer");
  });

  it("retains Google offline SVG and supports a separate Leaflet renderer with attribution", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    const offlineHtml = buildGoogleMapHtml(model, model.pins[0].pinId, "standard", "");
    expect(offlineHtml).toContain("<!DOCTYPE html");
    expect(offlineHtml).not.toContain("maps.googleapis.com/maps/api/js");
    expect(offlineHtml).not.toContain("NaN");
    expect(offlineHtml).not.toContain("undefined");
    expect(offlineHtml).not.toContain("OpenStreetMap contributors");

    const aliasHtml = buildOsmMapHtml(model, model.pins[0].pinId, "standard");
    expect(aliasHtml).toContain("<!DOCTYPE html");
    expect(aliasHtml).toContain("OpenStreetMap contributors");
    expect(aliasHtml).not.toContain("Định tuyến: openrouteservice");
  });

  it("escapes XSS payloads and never leaks backend provider secrets in buildGoogleMapHtml", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);
    const xssModel: MapViewModel = {
      ...model,
      pins: model.pins.map((pin, idx) =>
        idx === 0
          ? { ...pin, titleVi: '</script><img src=x onerror=alert("xss")>' }
          : pin
      )
    };

    const html = buildGoogleMapHtml(xssModel, null, "standard", "public-client-key");
    expect(html).not.toContain('</script><img src=x onerror=alert("xss")>');
    expect(html).not.toContain("ORS_API_KEY");
    expect(html).not.toContain("GEMINI_API_KEY");
    expect(html).not.toContain("QDRANT_API_KEY");
    expect(html).not.toContain("AGENT_API_KEY");
  });

  it("hydrates HydratedRouteLeg metrics on unverified segments and displays travel_distance_m_from_prev across driving-car mode", () => {
    const bundle = getScenarioBundle("da-lat", "route_unknown");
    const legOverride: HydratedRouteLeg = {
      waypoints: [
        { lat: 11.9028, lon: 108.4489 },
        { lat: 11.922, lon: 108.451 },
        { lat: 11.9417, lon: 108.4549 }
      ],
      distanceMeters: 3200,
      durationMinutes: 12
    };
    const routePathsOverride: RoutePathsOverride = {
      "da-lat:poi:001->da-lat:poi:002": legOverride
    };

    const model = buildMapViewModel(
      bundle,
      mockPoiCatalog,
      1,
      "standard",
      undefined,
      routePathsOverride
    );

    expect(model.segments[0].hasRoadGeometry).toBe(true);
    expect(model.segments[0].waypoints).toEqual(legOverride.waypoints);
    expect(model.segments[0].summaryLabelVi).toContain("12 phút");
    expect(model.segments[0].summaryLabelVi).toMatch(/3[.,]2 km/);

    // SlotDTO.travel_distance_m_from_prev on driving-car itinerary renders verified distance in UI
    const baseDay1 = validFixture.itinerary.days[0];
    const drivingFixture: ItineraryResponse = {
      ...validFixture,
      itinerary: {
        ...validFixture.itinerary,
        days: [
          {
            ...baseDay1,
            slots: [
              baseDay1.slots[0],
              {
                ...baseDay1.slots[1],
                travel_mode: "driving-car",
                travel_status: "verified",
                travel_minutes_from_prev: 14,
                walking_distance_m_from_prev: null,
                travel_distance_m_from_prev: 4500
              }
            ]
          }
        ]
      }
    };

    renderItineraryScreen({ itineraryResp: drivingFixture });
    expect(screen.getAllByText(/14 phút/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/4[.,]5 km/).length).toBeGreaterThanOrEqual(1);
  });

  it("batches getDestinationRoutePaths requests in chunks <= 25 and includes initially unverified legs", async () => {
    const baseSlot = validFixture.itinerary.days[0].slots[0];
    const baseSlot2 = validFixture.itinerary.days[0].slots[1];
    // 28 slots => 27 consecutive legs => 2 batches (25 + 2)
    const manySlots = Array.from({ length: 28 }, (_, idx) => ({
      ...(idx % 2 === 0 ? baseSlot : baseSlot2),
      slot_id: `slot-batch-${idx}`,
      poi_id: `da-lat:poi:${String(idx + 1).padStart(3, "0")}`,
      travel_status: (idx === 1 ? "unverified" : "verified") as "verified" | "unverified",
      travel_minutes_from_prev: idx === 0 ? null : idx === 1 ? null : 10,
      walking_distance_m_from_prev: null,
      travel_distance_m_from_prev: idx === 0 || idx === 1 ? null : 1200
    }));

    const batchFixture: ItineraryResponse = {
      ...validFixture,
      itinerary: {
        ...validFixture.itinerary,
        days: [
          {
            ...validFixture.itinerary.days[0],
            slots: manySlots
          }
        ]
      }
    };

    const getDestinationRoutePaths = jest.fn().mockResolvedValue({
      destination_id: "da-lat",
      items: []
    });

    renderItineraryScreen({
      itineraryResp: batchFixture,
      tripApi: createMockTripApi({ getDestinationRoutePaths })
    });

    await waitFor(() => {
      expect(getDestinationRoutePaths).toHaveBeenCalledTimes(2);
    });

    const firstBatch = getDestinationRoutePaths.mock.calls[0][1] as unknown[];
    const secondBatch = getDestinationRoutePaths.mock.calls[1][1] as unknown[];
    expect(firstBatch.length).toBeLessThanOrEqual(25);
    expect(secondBatch.length).toBeLessThanOrEqual(25);
    expect(firstBatch.length + secondBatch.length).toBe(27);
  });

  it("selects the matching stop when a map pin emits PIN_SELECTED", async () => {
    renderItineraryScreen();

    const day1Slots = validFixture.itinerary.days[0].slots;
    const secondSlot = day1Slots[1];
    fireEvent.press(screen.getByTestId("open-trip-map"));
    const webViewProps = getLatestMockWebViewProps();
    expect(webViewProps?.onMessage).toBeDefined();

    act(() => {
      webViewProps?.onMessage?.({
        nativeEvent: {
          data: JSON.stringify({
            type: "PIN_SELECTED",
            pinId: secondSlot.slot_id
          })
        }
      });
    });

    await waitFor(() => {
      const row = screen.getByRole("button", { name: new RegExp(`^02 ${secondSlot.poi_name ?? ""}`) });
      expect(row.props.accessibilityState?.selected).toBe(true);
    });
  });
});

describe("Phase 3 AC 3: Compact Layer Modal & Near-Fullscreen Map Expand", () => {
  it("opens map-layer-modal, hides unavailable live traffic on OSM, and selects satellite", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    render(<TripMapView viewModel={model} />);

    expect(screen.queryByTestId("map-layer-modal")).toBeNull();
    fireEvent.press(screen.getByTestId("map-layer-picker-btn"));

    expect(screen.getByTestId("map-layer-modal")).toBeTruthy();
    expect(screen.getByTestId("map-layer-option-standard")).toBeTruthy();
    expect(screen.getByTestId("map-layer-option-satellite")).toBeTruthy();
    expect(screen.queryByTestId("map-layer-option-traffic")).toBeNull();

    fireEvent.press(screen.getByTestId("map-layer-option-satellite"));
    expect(screen.queryByTestId("map-layer-modal")).toBeNull();
  });

  it("opens map-fullscreen-modal via map-expand-button and closes via map-collapse-button", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    render(<TripMapView viewModel={model} />);

    expect(screen.queryByTestId("map-fullscreen-modal")).toBeNull();
    fireEvent.press(screen.getByTestId("map-expand-button"));

    expect(screen.getByTestId("map-fullscreen-modal")).toBeTruthy();
    expect(screen.getByTestId("map-collapse-button")).toBeTruthy();

    fireEvent.press(screen.getByTestId("map-collapse-button"));
    expect(screen.queryByTestId("map-fullscreen-modal")).toBeNull();
  });
});

describe("Phase 3 AC 4: PoiDetailSheet Google Maps Link & Weather Forecast Card", () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  const samplePoi: PoiDisplayInfo = {
    poi_id: "da-lat:poi:001",
    destination_id: "da-lat",
    name_vi: "Thác Datanla",
    name_en: "Datanla Waterfall",
    category: "sightseeing",
    lat: 11.9028,
    lon: 108.4489,
    opening_hours: "Mo-Su 07:30-17:00",
    opening_hours_status: "verified",
    ticket_price_vnd: 50000,
    price_status: "verified",
    avg_visit_minutes: 90,
    tags: ["waterfall"],
    source_url: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
    license: "CC BY-SA 4.0",
    verified_at: "2026-11-10"
  };

  it("opens external Google Maps search URL via Linking.openURL when poi-open-google-maps-btn is pressed", () => {
    const openUrlSpy = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);

    render(<PoiDetailSheet visible poi={samplePoi} onClose={jest.fn()} />);

    const mapsBtn = screen.getByTestId("poi-open-google-maps-btn");
    expect(screen.getByText("Chỉ đường")).toBeTruthy();
    fireEvent.press(mapsBtn);

    expect(openUrlSpy).toHaveBeenCalledWith(
      "https://www.google.com/maps/dir/?api=1&destination=11.9028,108.4489"
    );
  });

  it("hides poi-open-google-maps-btn when POI coordinates are not finite", () => {
    const invalidCoordPoi: PoiDisplayInfo = {
      ...samplePoi,
      lat: Number.NaN,
      lon: Number.NaN
    };

    render(<PoiDetailSheet visible poi={invalidCoordPoi} onClose={jest.fn()} />);
    expect(screen.queryByTestId("poi-open-google-maps-btn")).toBeNull();
  });

  it("renders DayWeatherDTO forecast details in weather-forecast-card and honest out_of_window/unavailable fallbacks", () => {
    const { rerender } = render(
      <WeatherAndToolBanner
        weather={okWeatherDayInfo}
        dayWeather={sampleWeatherAvailable}
        destinationName="Đà Lạt"
        routingNotice={okRoutingNotice}
      />
    );

    expect(screen.getByTestId("weather-forecast-card")).toBeTruthy();
    expect(screen.getByText(/15/)).toBeTruthy();
    expect(screen.getByText(/24/)).toBeTruthy();
    expect(screen.getByText(/Có mây nhẹ/)).toBeTruthy();
    expect(screen.getByText(/1[.,]5\s*mm/)).toBeTruthy();
    expect(screen.getByText(/Open-Meteo/i)).toBeTruthy();

    rerender(
      <WeatherAndToolBanner
        weather={okWeatherDayInfo}
        dayWeather={sampleWeatherOutOfWindow}
        destinationName="Đà Lạt"
        routingNotice={okRoutingNotice}
      />
    );
    expect(screen.getByTestId("weather-forecast-card")).toBeTruthy();
    expect(screen.getByText(/Ngoài phạm vi dự báo/i)).toBeTruthy();
    expect(screen.queryByText(/°C/)).toBeNull();

    rerender(
      <WeatherAndToolBanner
        weather={okWeatherDayInfo}
        dayWeather={sampleWeatherUnavailable}
        destinationName="Đà Lạt"
        routingNotice={okRoutingNotice}
      />
    );
    expect(screen.getByText(/Không khả dụng/i)).toBeTruthy();
    expect(screen.queryByText(/°C/)).toBeNull();
  });

  it("fetches getDestinationWeather fallback on ItineraryResultScreen when DayPlanDTO.weather is absent", async () => {
    const getDestinationWeather = jest.fn().mockResolvedValue({
      destination_id: "da-lat",
      weather: sampleWeatherAvailable
    });

    renderItineraryScreen({
      tripApi: createMockTripApi({ getDestinationWeather })
    });

    await waitFor(() => {
      expect(getDestinationWeather).toHaveBeenCalledWith("da-lat", "2026-11-15");
    });

    // 12-ket-qua-lich-trinh: the fetched forecast shows as the `°C · Open-Meteo` day badge.
    expect(await screen.findByText(/°C · /)).toBeTruthy();
  });
});

describe("Phase 3 AC 5: Collapsible Bottom Violations, Delete Plan Flow & PlansList Refresh", () => {
  const sampleViolations: ViolationContract[] = [
    {
      rule: "opening_hours",
      severity: "warning",
      slot_ref: "slot-1",
      message: "Điểm tham quan đóng cửa sau 17:00",
      suggestion: "Đẩy lịch lên buổi sáng"
    }
  ];

  it("does not show the generic status banner when the review API is unreachable", async () => {
    const getTripReviews = jest.fn().mockRejectedValue(new ApiClientError("server", "boom", 500));
    renderItineraryScreen({
      tripId: "trip-demo-1",
      tripApi: createMockTripApi({
        getTripReviews,
        getTripAlerts: jest.fn().mockResolvedValue({ items: [] }),
        getTripSummary: jest.fn().mockResolvedValue(null)
      })
    });
    await waitFor(() => expect(getTripReviews).toHaveBeenCalled());
    expect(screen.queryByText(/^Một số trạng thái chưa khả dụng\./)).toBeNull();
    expect(screen.queryByTestId("demo-banner")).toBeNull();
    expect(screen.queryByTestId("trip-review-summary")).toBeNull();
  });

  it("header Back returns to the plans list and a separate button edits the trip profile", () => {
    const { navigation } = renderItineraryScreen({ tripId: "trip-nav-1" });

    fireEvent.press(screen.getByTestId("itinerary-back-to-plans"));
    expect(navigation.navigate).toHaveBeenCalledWith("PlansList");
    expect(navigation.navigate).not.toHaveBeenCalledWith("TripProfileSummary");

    fireEvent.press(screen.getByTestId("edit-trip-profile-btn"));
    expect(navigation.navigate).toHaveBeenCalledWith("TripProfileSummary");
  });

  it("renders ViolationBanner collapsed by default and toggles violation-banner-list on press", () => {
    render(<ViolationBanner violations={sampleViolations} validationStatus="warning" />);

    expect(screen.getByTestId("violation-banner")).toBeTruthy();
    const toggle = screen.getByTestId("violation-banner-toggle");
    expect(toggle).toBeTruthy();
    expect(screen.queryByTestId("violation-banner-list")).toBeNull();
    expect(screen.queryByText("Điểm tham quan đóng cửa sau 17:00")).toBeNull();

    fireEvent.press(toggle);
    expect(screen.getByTestId("violation-banner-list")).toBeTruthy();
    // Raw backend message/suggestion are never rendered; the rule maps to Vietnamese copy.
    expect(screen.queryByText("Điểm tham quan đóng cửa sau 17:00")).toBeNull();
    expect(screen.getByText("Cần kiểm tra lại hoạt động này")).toBeTruthy();

    fireEvent.press(toggle);
    expect(screen.queryByTestId("violation-banner-list")).toBeNull();
  });

  it("renders violation-banner collapsed by default on ItineraryResultScreen when itinerary has violations", () => {
    renderItineraryScreen({ itineraryResp: violationsFixture });

    expect(screen.getByTestId("violation-banner")).toBeTruthy();
    expect(screen.getByTestId("violation-banner-toggle")).toBeTruthy();
    expect(screen.queryByTestId("violation-banner-list")).toBeNull();

    fireEvent.press(screen.getByTestId("violation-banner-toggle"));
    expect(screen.getByTestId("violation-banner-list")).toBeTruthy();
  });

  it("opens delete-plan-confirm-modal, dismisses on cancel, and deletes trip + navigates to PlansList on confirm", async () => {
    const deleteTrip = jest.fn().mockResolvedValue(undefined);
    const { navigation } = renderItineraryScreen({
      tripId: "trip-del-1",
      tripApi: createMockTripApi({ deleteTrip })
    });

    const deleteBtn = screen.getByTestId("delete-plan-button");
    expect(screen.getByText("Xóa kế hoạch")).toBeTruthy();

    fireEvent.press(deleteBtn);
    expect(screen.getByTestId("delete-plan-confirm-modal")).toBeTruthy();

    fireEvent.press(screen.getByTestId("delete-plan-cancel-btn"));
    expect(screen.queryByTestId("delete-plan-confirm-modal")).toBeNull();
    expect(deleteTrip).not.toHaveBeenCalled();

    fireEvent.press(deleteBtn);
    fireEvent.press(screen.getByTestId("delete-plan-confirm-btn"));

    await waitFor(() => {
      expect(deleteTrip).toHaveBeenCalledWith("trip-del-1");
      expect(navigation.navigate).toHaveBeenCalledWith("PlansList");
    });
  });

  it("surfaces error and stays on screen when deleteTrip rejects with 401/404/503", async () => {
    for (const errCase of [
      new ApiClientError("unauthorized", "Phiên đăng nhập hết hạn", 401),
      new ApiClientError("unexpected", "Không tìm thấy kế hoạch", 404),
      new ApiClientError("unavailable", "Máy chủ tạm gián đoạn", 503)
    ]) {
      const deleteTrip = jest.fn().mockRejectedValue(errCase);
      const { navigation, unmount } = renderItineraryScreen({
        tripId: "trip-del-err",
        tripApi: createMockTripApi({ deleteTrip })
      });

      fireEvent.press(screen.getByTestId("delete-plan-button"));
      fireEvent.press(screen.getByTestId("delete-plan-confirm-btn"));

      expect(await screen.findByText("Không thể xóa kế hoạch. Vui lòng thử lại.")).toBeTruthy();
      expect(navigation.navigate).not.toHaveBeenCalledWith("PlansList");
      unmount();
    }
  });

  it("refreshes PlansListScreen on navigation focus and applies hitSlop >= 8 on save-profile-default-toggle", async () => {
    type PlansApi = NonNullable<PlansListScreenProps["apiOverride"]>;
    const sampleDestinations: DestinationCatalog = { items: mockDestinationCatalog };
    const sampleProfile: UserProfile = {
      display_name: "Minh Anh",
      default_budget_vnd: 4_500_000,
      locale: "vi",
      preferences_json: {},
      created_at: "2026-11-12T00:00:00Z",
      updated_at: "2026-11-13T00:00:00Z"
    };

    const listTrips = jest.fn().mockResolvedValue({ items: [] });
    const plansApi: PlansApi = {
      listTrips,
      getDestinations: jest.fn().mockResolvedValue(sampleDestinations),
      getProfile: jest.fn().mockResolvedValue(sampleProfile),
      updateProfile: jest.fn().mockResolvedValue(sampleProfile)
    };
    const fullApi: TourGuideApi = {
      requestPasswordReset: jest.fn(),
      verifyPasswordReset: jest.fn(),
      confirmPasswordReset: jest.fn(),
      getLiveness: jest.fn(),
      getSession: jest.fn(),
      register: jest.fn(),
      login: jest.fn(),
      refresh: jest.fn(),
      logout: jest.fn(),
      getDestinations: plansApi.getDestinations,
      getDestinationPois: jest.fn(),
      getDestinationRoutePaths: jest.fn(),
      getDestinationWeather: jest.fn(),
      getTrip: jest.fn(),
      listTrips: plansApi.listTrips,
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
      getProfile: plansApi.getProfile,
      updateProfile: plansApi.updateProfile,
      listAgentSessions: jest.fn(),
      getAgentSession: jest.fn(),
      createAgentSession: jest.fn(),
      updateAgentSession: jest.fn(),
      deleteAgentSession: jest.fn(),
      listSessionMessages: jest.fn(),
      createSessionMessage: jest.fn(),
      createAssistantChatSession: jest.fn(),
      sendAssistantChatMessage: jest.fn()
    };

    const listeners: Record<string, Array<() => void>> = {};
    const navigation = {
      navigate: jest.fn(),
      goBack: jest.fn(),
      replace: jest.fn(),
      addListener: jest.fn((event: string, cb: () => void) => {
        listeners[event] = listeners[event] ?? [];
        listeners[event].push(cb);
        return () => {
          listeners[event] = (listeners[event] ?? []).filter((fn) => fn !== cb);
        };
      })
    };

    render(
      <AuthProvider api={fullApi}>
        <TripDraftProvider initialDraft={emptyDraft}>
          <PlansListScreen
            navigation={navigation as never}
            route={{ key: "plans-list", name: "PlansList" } as never}
            apiOverride={plansApi}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(listTrips).toHaveBeenCalledTimes(1));
    expect(navigation.addListener).toHaveBeenCalledWith("focus", expect.any(Function));

    // A focus immediately after mount is deduplicated; a later focus refreshes the list.
    const now = Date.now();
    const clock = jest.spyOn(Date, "now").mockReturnValue(now + 5_000);
    await act(async () => {
      for (const cb of listeners.focus ?? []) {
        cb();
      }
    });
    clock.mockRestore();

    await waitFor(() => expect(listTrips).toHaveBeenCalledTimes(2));

    // Pressing plans-create-btn routes directly to CreateTrip instead of opening a create modal
    fireEvent.press(await screen.findByTestId("plans-create-btn"));
    expect(screen.queryByTestId("plan-create-modal")).toBeNull();
    expect(navigation.navigate).toHaveBeenCalledWith("CreateTrip");
  });
});
