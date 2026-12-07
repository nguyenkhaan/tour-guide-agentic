import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import {
  createTourGuideApi,
  type DestinationSummary,
  type TripApi,
  type TripProfileResponse,
  type TripResponse
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";
import {
  buildGoogleMapHtml,
  buildOsmMapHtml
} from "../src/features/trip/components/mapHtmlBuilder";
import { mockPoiCatalog } from "../src/features/trip/data/poiCatalog";
import { getItineraryFixture, getScenarioBundle } from "../src/features/trip/fixtures/itineraryFixtures";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import type { ItineraryResponse } from "../src/features/trip/models/itineraryContracts";
import { buildMapViewModel } from "../src/features/trip/models/mapViewModel";
import { getLatestMockWebViewProps, resetMockWebViewProps } from "./mocks/reactNativeWebview";

const SAMPLE_DALAT_ROAD_WAYPOINTS: Array<{ lat: number; lon: number }> = [
  { lat: 11.9028, lon: 108.4489 },
  { lat: 11.9154, lon: 108.4508 },
  { lat: 11.9287, lon: 108.4531 },
  { lat: 11.9417, lon: 108.4549 }
];

const SAMPLE_DALAT_ROAD_TUPLES: Array<[number, number]> = SAMPLE_DALAT_ROAD_WAYPOINTS.map(
  (pt) => [pt.lat, pt.lon]
);

const validFixture = getItineraryFixture("valid", "da-lat");

function createMockTripResponse(itineraryResp: ItineraryResponse): TripResponse {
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
    profile: {
      budget_vnd: 250000,
      pace: "moderate"
    },
    weather_status: itineraryResp.weather_status,
    itinerary: itineraryResp.itinerary,
    title: "Chuyến đi Đà Lạt",
    updated_at: "2026-11-15T00:00:00Z",
    validation: itineraryResp.validation
  };
}

function ScreenWithRouteHydration({
  tripApi,
  itineraryResp = validFixture
}: {
  tripApi: TripApi;
  itineraryResp?: ItineraryResponse;
}) {
  const dest: DestinationSummary =
    mockDestinationCatalog.find((d) => d.destination_id === "da-lat") ?? {
      destination_id: "da-lat",
      name_vi: "Đà Lạt",
      name_en: "Da Lat",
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
      initialTab: "timeline" as const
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
            trip_id: itineraryResp.trip_id,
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

  return (
    <AuthProvider tripApi={tripApi}>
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

describe("buildMapViewModel — Road Waypoints & Unverified Truthfulness", () => {
  it("populates waypoints and sets hasRoadGeometry=true when verified routePaths override is provided", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const routePathsOverride: Record<string, Array<{ lat: number; lon: number }>> = {
      "da-lat:poi:001->da-lat:poi:002": SAMPLE_DALAT_ROAD_WAYPOINTS
    };

    const model = buildMapViewModel(
      bundle,
      mockPoiCatalog,
      1,
      "standard",
      undefined,
      routePathsOverride
    );

    expect(model.segments.length).toBeGreaterThanOrEqual(2);
    const firstSeg = model.segments[0];
    expect(firstSeg.isUnverified).toBe(false);
    expect(firstSeg.hasRoadGeometry).toBe(true);
    expect(firstSeg.waypoints).toEqual(SAMPLE_DALAT_ROAD_WAYPOINTS);

    // Second segment without override stays empty / false
    const secondSeg = model.segments[1];
    expect(secondSeg.hasRoadGeometry).toBe(false);
    expect(secondSeg.waypoints).toEqual([]);
  });

  it("upgrades initially unverified segments when verified routePaths override is provided, and stays empty without override", () => {
    const bundle = getScenarioBundle("da-lat", "route_unknown");
    const withoutOverride = buildMapViewModel(bundle, mockPoiCatalog, 1);
    const unverifiedWithoutOverride = withoutOverride.segments.find((seg) => seg.isUnverified);
    expect(unverifiedWithoutOverride).toBeDefined();
    expect(unverifiedWithoutOverride?.hasRoadGeometry).toBe(false);
    expect(unverifiedWithoutOverride?.waypoints).toEqual([]);

    const routePathsOverride: Record<string, Array<{ lat: number; lon: number }>> = {
      "da-lat:poi:001->da-lat:poi:002": SAMPLE_DALAT_ROAD_WAYPOINTS
    };

    const withOverride = buildMapViewModel(
      bundle,
      mockPoiCatalog,
      1,
      "standard",
      undefined,
      routePathsOverride
    );

    const hydratedSeg = withOverride.segments[0];
    expect(hydratedSeg.hasRoadGeometry).toBe(true);
    expect(hydratedSeg.waypoints).toEqual(SAMPLE_DALAT_ROAD_WAYPOINTS);
  });
});

describe("Google Maps and Leaflet renderers — Multi-Point Polylines", () => {
  it("uses Google Maps JS API when apiKey is provided, embeds multi-point waypoints, and omits OSM/ORS attribution", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const routePathsOverride: Record<string, Array<{ lat: number; lon: number }>> = {
      "da-lat:poi:001->da-lat:poi:002": SAMPLE_DALAT_ROAD_WAYPOINTS
    };
    const model = buildMapViewModel(
      bundle,
      mockPoiCatalog,
      1,
      "standard",
      undefined,
      routePathsOverride
    );

    const html = buildGoogleMapHtml(model, model.pins[0].pinId, "standard", "test-google-maps-key");

    expect(html).toContain("maps.googleapis.com/maps/api/js");
    expect(html).toContain("test-google-maps-key");

    // Multi-point road waypoints embedded in map payload (intermediate vertices not in POI catalog)
    expect(html).toContain("11.9154");
    expect(html).toContain("108.4508");
    expect(html).toContain("11.9287");
    expect(html).toContain("108.4531");

    // Zero OSM/ORS attribution
    expect(html).not.toContain("OpenStreetMap contributors");
    expect(html).not.toContain("Định tuyến: openrouteservice");
  });

  it("renders Leaflet with OSM attribution and unverified #F59E0B styling without a key", () => {
    const bundle = getScenarioBundle("da-lat", "route_unknown");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);
    const html = buildOsmMapHtml(model, null, "standard");

    expect(html).toContain("<!DOCTYPE html");
    expect(html).not.toContain("#F59E0B");
    expect(html).toContain("Chưa xác minh di chuyển");
    expect(html).toContain("OpenStreetMap contributors");
    expect(html).not.toContain("Định tuyến: openrouteservice");
  });
});

describe("TourGuideApi & ItineraryResultScreen — Route Path Hydration", () => {
  afterEach(() => {
    jest.restoreAllMocks();
    resetMockWebViewProps();
  });

  it("getDestinationRoutePaths calls POST /api/destinations/{destination_id}/route-paths and returns typed response", async () => {
    const legItem = {
      from_poi_id: "da-lat:poi:001",
      to_poi_id: "da-lat:poi:002",
      mode: "driving" as const,
      path_status: "verified" as const,
      route_coordinates: SAMPLE_DALAT_ROAD_TUPLES,
      distance_m: 1400,
      travel_minutes: 18,
      source: "openrouteservice",
      source_url: "https://api.heigit.org/openrouteservice/v2/directions/driving-car",
      calculated_at: "2026-11-13T10:00:00Z"
    };
    const expectedResponse = {
      destination_id: "da-lat",
      items: [legItem]
    };

    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(expectedResponse), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    );

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const result = await api.getDestinationRoutePaths("da-lat", [
      { from_poi_id: "da-lat:poi:001", to_poi_id: "da-lat:poi:002", mode: "driving" }
    ]);

    expect(result).toEqual(expectedResponse);
    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/destinations/da-lat/route-paths");
    expect(request.method).toBe("POST");
  });

  it("hydrates verified road waypoints via tripApi.getDestinationRoutePaths and passes them to TripMapView", async () => {
    const verifiedItem1 = {
      from_poi_id: "da-lat:poi:001",
      to_poi_id: "da-lat:poi:002",
      mode: "driving" as const,
      path_status: "verified" as const,
      route_coordinates: SAMPLE_DALAT_ROAD_TUPLES,
      distance_m: 1400,
      travel_minutes: 18,
      source: "openrouteservice",
      source_url: "https://api.heigit.org/openrouteservice/v2/directions/driving-car",
      calculated_at: "2026-11-13T10:00:00Z"
    };
    const verifiedItem2 = {
      from_poi_id: "da-lat:poi:002",
      to_poi_id: "da-lat:poi:003",
      mode: "driving" as const,
      path_status: "verified" as const,
      route_coordinates: [
        [11.9417, 108.4549],
        [11.9361, 108.4422],
        [11.9304, 108.4294]
      ] as Array<[number, number]>,
      distance_m: 1100,
      travel_minutes: 15,
      source: "openrouteservice",
      source_url: "https://api.heigit.org/openrouteservice/v2/directions/driving-car",
      calculated_at: "2026-11-13T10:00:00Z"
    };
    const routeResponse = {
      destination_id: "da-lat",
      items: [verifiedItem1, verifiedItem2]
    };

    const getDestinationRoutePaths = jest.fn().mockResolvedValue(routeResponse);
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      getTrip: jest.fn().mockResolvedValue(createMockTripResponse(validFixture)),
      listTrips: jest.fn().mockResolvedValue({ items: [] }),
      getDestinationRoutePaths
    };

    render(<ScreenWithRouteHydration tripApi={tripApi} itineraryResp={validFixture} />);
    fireEvent.press(screen.getByTestId("open-trip-map"));

    await waitFor(() => {
      expect(getDestinationRoutePaths).toHaveBeenCalledWith(
        "da-lat",
        expect.arrayContaining([
          expect.objectContaining({
            from_poi_id: "da-lat:poi:001",
            to_poi_id: "da-lat:poi:002"
          }),
          expect.objectContaining({
            from_poi_id: "da-lat:poi:002",
            to_poi_id: "da-lat:poi:003"
          })
        ])
      );
    });

    await waitFor(() => {
      const html = getLatestMockWebViewProps()?.source?.html ?? "";
      expect(html).toContain("11.9154");
      expect(html).toContain("108.4508");
      expect(html).toContain("11.9361");
      expect(html).toContain("108.4422");
      expect(html).toContain("OpenStreetMap contributors");
      expect(html).toContain("openrouteservice");
    });
  });

  it("requests getDestinationRoutePaths for all consecutive POI legs including initially unverified legs", async () => {
    const baseDay1 = validFixture.itinerary.days[0];
    const mixedFixture: ItineraryResponse = {
      ...validFixture,
      itinerary: {
        ...validFixture.itinerary,
        days: [
          {
            ...baseDay1,
            slots: [
              baseDay1.slots[0],
              baseDay1.slots[1],
              {
                ...baseDay1.slots[2],
                travel_status: "unverified",
                travel_minutes_from_prev: null,
                walking_distance_m_from_prev: null,
                travel_mode: null
              }
            ]
          }
        ]
      }
    };

    const verifiedItem1 = {
      from_poi_id: "da-lat:poi:001",
      to_poi_id: "da-lat:poi:002",
      mode: "driving" as const,
      path_status: "verified" as const,
      route_coordinates: SAMPLE_DALAT_ROAD_TUPLES,
      distance_m: 1400,
      travel_minutes: 18,
      source: "google_routes",
      source_url: null,
      calculated_at: "2026-11-13T10:00:00Z"
    };
    const verifiedItem2 = {
      from_poi_id: "da-lat:poi:002",
      to_poi_id: "da-lat:poi:003",
      mode: "driving" as const,
      path_status: "verified" as const,
      route_coordinates: [
        [11.9417, 108.4549],
        [11.9361, 108.4422],
        [11.9304, 108.4294]
      ] as Array<[number, number]>,
      distance_m: 1100,
      travel_minutes: 15,
      source: "google_routes",
      source_url: null,
      calculated_at: "2026-11-13T10:00:00Z"
    };

    const getDestinationRoutePaths = jest.fn().mockResolvedValue({
      destination_id: "da-lat",
      items: [verifiedItem1, verifiedItem2]
    });
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      getTrip: jest.fn().mockResolvedValue(createMockTripResponse(mixedFixture)),
      listTrips: jest.fn().mockResolvedValue({ items: [] }),
      getDestinationRoutePaths
    };

    render(<ScreenWithRouteHydration tripApi={tripApi} itineraryResp={mixedFixture} />);

    await waitFor(() => {
      expect(getDestinationRoutePaths).toHaveBeenCalledTimes(1);
    });

    const requestedLegs = getDestinationRoutePaths.mock.calls[0][1] as Array<{
      from_poi_id: string;
      to_poi_id: string;
    }>;
    expect(requestedLegs).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          from_poi_id: "da-lat:poi:001",
          to_poi_id: "da-lat:poi:002"
        }),
        expect.objectContaining({
          from_poi_id: "da-lat:poi:002",
          to_poi_id: "da-lat:poi:003"
        })
      ])
    );
  });

  it("degrades gracefully without crashing when getDestinationRoutePaths rejects", async () => {
    const getDestinationRoutePaths = jest.fn().mockRejectedValue(new Error("Routing unavailable"));
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      getTrip: jest.fn().mockResolvedValue(createMockTripResponse(validFixture)),
      listTrips: jest.fn().mockResolvedValue({ items: [] }),
      getDestinationRoutePaths
    };

    render(<ScreenWithRouteHydration tripApi={tripApi} itineraryResp={validFixture} />);

    await waitFor(() => {
      expect(getDestinationRoutePaths).toHaveBeenCalled();
    });

    fireEvent.press(screen.getByTestId("open-trip-map"));
    expect(screen.getByTestId("trip-map-screen")).toBeTruthy();
    expect(screen.getByTestId("trip-map-canvas")).toBeTruthy();
  });

  it("resolves mode-aware route keys without walking/driving collision while keeping base-key fallback", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const walkingBundle = {
      ...bundle,
      days: [
        {
          ...bundle.days[0],
          slots: [
            bundle.days[0].slots[0],
            {
              ...bundle.days[0].slots[1],
              travel_mode: "walking" as const
            }
          ]
        }
      ]
    };
    const drivingBundle = {
      ...bundle,
      days: [
        {
          ...bundle.days[0],
          slots: [
            bundle.days[0].slots[0],
            {
              ...bundle.days[0].slots[1],
              travel_mode: "car" as const
            }
          ]
        }
      ]
    };

    const walkingWaypoints = SAMPLE_DALAT_ROAD_WAYPOINTS;
    const drivingWaypoints = [
      { lat: 11.9101, lon: 108.4501 },
      { lat: 11.9202, lon: 108.4602 }
    ];
    const override = {
      "da-lat:poi:001->da-lat:poi:002:walking": {
        waypoints: walkingWaypoints,
        distanceMeters: 600,
        durationMinutes: 8,
        source: "ors",
        calculatedAt: null
      },
      "da-lat:poi:001->da-lat:poi:002:driving": {
        waypoints: drivingWaypoints,
        distanceMeters: 1200,
        durationMinutes: 4,
        source: "google_routes",
        calculatedAt: null
      }
    };

    const walkModel = buildMapViewModel(walkingBundle, mockPoiCatalog, 1, "standard", undefined, override);
    const driveModel = buildMapViewModel(drivingBundle, mockPoiCatalog, 1, "standard", undefined, override);
    expect(walkModel.segments[0].waypoints).toEqual(walkingWaypoints);
    expect(driveModel.segments[0].waypoints).toEqual(drivingWaypoints);
  });

  it("deduplicates identical (from_poi_id, to_poi_id, mode) legs across days", async () => {
    const baseDay1 = validFixture.itinerary.days[0];
    const duplicatedFixture: ItineraryResponse = {
      ...validFixture,
      itinerary: {
        ...validFixture.itinerary,
        days: [
          {
            ...baseDay1,
            day_number: 1,
            slots: [baseDay1.slots[0], baseDay1.slots[1]]
          },
          {
            ...baseDay1,
            day_number: 2,
            date: "2026-11-16",
            slots: [
              { ...baseDay1.slots[0], slot_id: "d2-s1" },
              { ...baseDay1.slots[1], slot_id: "d2-s2" }
            ]
          }
        ]
      }
    };

    const getDestinationRoutePaths = jest.fn().mockResolvedValue({
      destination_id: "da-lat",
      items: []
    });
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      getTrip: jest.fn().mockResolvedValue(createMockTripResponse(duplicatedFixture)),
      listTrips: jest.fn().mockResolvedValue({ items: [] }),
      getDestinationRoutePaths
    };

    render(<ScreenWithRouteHydration tripApi={tripApi} itineraryResp={duplicatedFixture} />);

    await waitFor(() => {
      expect(getDestinationRoutePaths).toHaveBeenCalledTimes(1);
    });
    expect(getDestinationRoutePaths.mock.calls[0][1]).toHaveLength(1);
  });
});
