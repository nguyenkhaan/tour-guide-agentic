import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type {
  ItineraryResponse,
  ItineraryRunStatusResponse,
  TripApi,
  TripProfileResponse
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import {
  PLAN_GENERATING_STEP_LABELS,
  PlanGeneratingScreen
} from "../src/features/trip/screens/PlanGeneratingScreen";
import { emptyDraft, TripDraftProvider } from "../src/features/trip/TripDraftContext";
import { TripMapView } from "../src/features/trip/components/TripMapView";
import {
  buildGoogleMapHtml,
  buildOsmMapHtml
} from "../src/features/trip/components/mapHtmlBuilder";
import { mockPoiCatalog } from "../src/features/trip/data/poiCatalog";
import { getScenarioBundle } from "../src/features/trip/fixtures/itineraryFixtures";
import { buildMapViewModel, type MapViewModel } from "../src/features/trip/models/mapViewModel";

const trip = {
  trip_id: "trip-1",
  version: 2,
  status: "ready_for_plan",
  destination_id: "da-lat"
} as TripProfileResponse;

const completedItinerary = {
  trip_id: "trip-1",
  destination_id: "da-lat",
  status: "draft",
  version: 3,
  run_id: "run-replan-1",
  validation_status: "valid",
  planner_rounds: 1,
  weather_status: { "2026-12-20": "available" },
  validation: { is_valid: true, violations: [], summary: {} },
  itinerary: { destination_id: "da-lat", days: [] }
} as unknown as ItineraryResponse;

function makeRunStatus(
  overrides: Partial<ItineraryRunStatusResponse> = {}
): ItineraryRunStatusResponse {
  return {
    run_id: "run-1",
    trip_id: "trip-1",
    destination_id: "da-lat",
    status: "running",
    current_step: "gather_facts",
    round: 1,
    review_round: 0,
    steps: [
      { step: "gather_facts", status: "running", round: 1, updated_at: "2026-11-16T10:00:00Z" },
      { step: "draft_itinerary", status: "pending", round: 1, updated_at: "2026-11-16T10:00:00Z" },
      { step: "enrich_slots", status: "pending", round: 1, updated_at: "2026-11-16T10:00:00Z" },
      { step: "validate_draft", status: "pending", round: 1, updated_at: "2026-11-16T10:00:00Z" },
      { step: "review_draft", status: "pending", round: 0, updated_at: "2026-11-16T10:00:00Z" }
    ],
    result: null,
    error_detail: null,
    updated_at: "2026-11-16T10:00:00Z",
    ...overrides
  };
}

function mountOsmRenderer(html: string) {
  const nodes = new Map<string, { style: Record<string, string>; addEventListener: jest.Mock }>();
  const document = {
    getElementById: (id: string) => {
      if (!nodes.has(id)) nodes.set(id, { style: {}, addEventListener: jest.fn() });
      return nodes.get(id)!;
    }
  };
  const layer = () => ({ addTo: jest.fn().mockReturnThis(), clearLayers: jest.fn(), on: jest.fn() });
  const polylineSpy = jest.fn(() => layer());
  const tileLayer = { ...layer(), redraw: jest.fn(), on: jest.fn() };
  const map = {
    fitBounds: jest.fn(),
    setView: jest.fn(),
    on: jest.fn(),
    getSize: () => ({ x: 390, y: 600 }),
    latLngToContainerPoint: () => ({ x: 150, y: 150 }),
    panTo: jest.fn(),
    zoomIn: jest.fn(),
    zoomOut: jest.fn(),
    invalidateSize: jest.fn()
  };
  const L = {
    map: () => map,
    tileLayer: () => tileLayer,
    layerGroup: layer,
    latLngBounds: jest.fn(),
    polyline: polylineSpy,
    divIcon: (options: unknown) => options,
    marker: () => ({ ...layer(), on: jest.fn() }),
    DomEvent: { disableClickPropagation: jest.fn() }
  };
  const window = {
    addEventListener: jest.fn(),
    ReactNativeWebView: { postMessage: jest.fn() },
    __mapBridge: undefined as unknown as (cmd: unknown) => void
  };
  const script = html.slice(
    html.lastIndexOf("<script>") + "<script>".length,
    html.lastIndexOf("</script>")
  );
  new Function("L", "document", "window", script)(L, document, window);
  return { polylineSpy };
}

describe("AC 4: Friendly AI Progress Labels & Replan Run Mode", () => {
  it("contains zero technical coder jargon (validator, Planner, raw step IDs) in visible step labels and screen copy", () => {
    for (const item of PLAN_GENERATING_STEP_LABELS) {
      expect(item.label.toLowerCase()).not.toContain("validator");
      expect(item.label.toLowerCase()).not.toContain("planner");
      expect(item.label).not.toMatch(/gather_facts|draft_itinerary|enrich_slots|validate_draft/);
    }

    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      startItineraryRun: jest.fn().mockResolvedValue(makeRunStatus()),
      getItineraryRunStatus: jest.fn().mockResolvedValue(makeRunStatus()),
      cancelItineraryRun: jest.fn()
    };
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };

    render(
      <AuthProvider tripApi={tripApi}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip }}>
          <PlanGeneratingScreen
            navigation={navigation as never}
            route={{ key: "gen", name: "PlanGenerating" } as never}
            pollIntervalMs={50}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    expect(screen.queryByText(/validator/i)).toBeNull();
    expect(screen.queryByText(/planner/i)).toBeNull();
    expect(
      screen.queryByText(/gather_facts|draft_itinerary|enrich_slots|validate_draft/i)
    ).toBeNull();
    expect(screen.getByTestId("generating-round-badge")).toBeTruthy();
  });

  it("supports mode='replan' by invoking startReplanRun, polling status, and replacing to ItineraryResult on completion", async () => {
    const startReplanRun = jest.fn().mockResolvedValue(makeRunStatus({ run_id: "run-replan-1" }));
    const getItineraryRunStatus = jest.fn().mockResolvedValue(
      makeRunStatus({
        run_id: "run-replan-1",
        status: "completed",
        current_step: "validate_draft",
        round: 1,
        result: completedItinerary
      })
    );
    const startItineraryRun = jest.fn();
    const tripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      startItineraryRun,
      startReplanRun,
      getItineraryRunStatus,
      cancelItineraryRun: jest.fn()
    } as unknown as TripApi;

    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };
    const replanRequest = {
      expected_version: 2,
      target_days: [2],
      preferences: ["indoor" as const]
    };

    render(
      <AuthProvider tripApi={tripApi}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip }}>
          <PlanGeneratingScreen
            navigation={navigation as never}
            route={
              {
                key: "gen-replan",
                name: "PlanGenerating",
                params: { mode: "replan", tripId: "trip-1", replanRequest }
              } as never
            }
            pollIntervalMs={15}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await waitFor(() =>
      expect(startReplanRun).toHaveBeenCalledWith("trip-1", replanRequest)
    );
    expect(startItineraryRun).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(navigation.replace).toHaveBeenCalledWith("ItineraryResult", {
        tripId: "trip-1"
      })
    );
  });

  it("navigates to TripSuggestions safely if run status returns needs_clarification", async () => {
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      startItineraryRun: jest.fn().mockResolvedValue(makeRunStatus()),
      getItineraryRunStatus: jest.fn().mockResolvedValue(
        makeRunStatus({
          status: "needs_clarification" as unknown as ItineraryRunStatusResponse["status"],
          clarification_questions: [
            {
              question_id: "q-stay",
              field: "accommodation",
              prompt: "Chọn khu vực lưu trú?",
              answer_type: "text",
              required: true,
              suggested_options: ["Trung tâm", "Hồ Tuyền Lâm"],
              allow_custom_input: true
            }
          ]
        } as unknown as Partial<ItineraryRunStatusResponse>)
      ),
      cancelItineraryRun: jest.fn()
    };
    const navigation = { navigate: jest.fn(), goBack: jest.fn(), replace: jest.fn() };

    render(
      <AuthProvider tripApi={tripApi}>
        <TripDraftProvider initialDraft={{ ...emptyDraft, trip }}>
          <PlanGeneratingScreen
            navigation={navigation as never}
            route={{ key: "gen-clarify", name: "PlanGenerating" } as never}
            pollIntervalMs={15}
          />
        </TripDraftProvider>
      </AuthProvider>
    );

    await waitFor(() => expect(navigation.replace).toHaveBeenCalledWith("TripSuggestions"));
  });
});

describe("AC 6: Map Hygiene — Zero Crow-Flies Lines & Hide Unavailable Traffic Layer", () => {
  function unverifiedModel(): MapViewModel {
    const bundle = getScenarioBundle("da-lat", "route_unknown");
    const base = buildMapViewModel(bundle, mockPoiCatalog, 1);
    return {
      ...base,
      segments: base.segments.map((seg) => ({
        ...seg,
        isUnverified: true,
        hasRoadGeometry: false,
        waypoints: []
      }))
    };
  }

  it("draws ZERO polylines in buildOsmMapHtml when segments lack verified road geometry", () => {
    const model = unverifiedModel();
    const html = buildOsmMapHtml(model, null, "standard");
    const { polylineSpy } = mountOsmRenderer(html);

    expect(polylineSpy).not.toHaveBeenCalled();
  });

  it("draws ZERO polylines or straight SVG lines in buildGoogleMapHtml (JS & offline SVG) when road geometry is unverified", () => {
    const model = unverifiedModel();

    const offlineSvgHtml = buildGoogleMapHtml(model, null, "standard", "");
    const offlineScript = offlineSvgHtml.slice(
      offlineSvgHtml.lastIndexOf("<script>") + "<script>".length,
      offlineSvgHtml.lastIndexOf("</script>")
    );
    const offlineNodes = new Map<string, Record<string, unknown>>();
    const getOfflineNode = (id: string) => {
      if (!offlineNodes.has(id)) {
        offlineNodes.set(id, {
          style: {},
          innerHTML: "",
          clientWidth: 360,
          clientHeight: 240,
          setAttribute: jest.fn(),
          addEventListener: jest.fn(),
          querySelectorAll: () => []
        });
      }
      return offlineNodes.get(id)!;
    };
    const offlineWindow: Record<string, unknown> = {
      addEventListener: jest.fn(),
      ReactNativeWebView: { postMessage: jest.fn() }
    };
    new Function("window", "document", offlineScript)(offlineWindow, {
      getElementById: getOfflineNode
    });
    (offlineWindow.__activateOfflineFallback as () => void)();
    expect(String(getOfflineNode("offline-svg").innerHTML)).not.toMatch(/<path\b/i);
    expect(String(getOfflineNode("offline-pins-layer").innerHTML)).not.toContain("seg-pill");

    const googleJsHtml = buildGoogleMapHtml(model, null, "standard", "test-google-key");
    const script = googleJsHtml.slice(
      googleJsHtml.lastIndexOf("<script>") + "<script>".length,
      googleJsHtml.lastIndexOf("</script>")
    );
    const polylineCtor = jest.fn();
    const markerCtor = jest.fn(() => ({ addListener: jest.fn(), setMap: jest.fn() }));
    const infoWindowCtor = jest.fn(() => ({ setContent: jest.fn(), open: jest.fn() }));
    const mapInstance = {
      fitBounds: jest.fn(),
      setCenter: jest.fn(),
      setMapTypeId: jest.fn(),
      setZoom: jest.fn(),
      getZoom: () => 13,
      panTo: jest.fn()
    };
    const google = {
      maps: {
        Map: jest.fn(() => mapInstance),
        LatLngBounds: jest.fn(() => ({ extend: jest.fn() })),
        Polyline: polylineCtor,
        Marker: markerCtor,
        InfoWindow: infoWindowCtor,
        TrafficLayer: jest.fn(() => ({ setMap: jest.fn() })),
        SymbolPath: { CIRCLE: 0 }
      }
    };
    const jsNodes = new Map<string, Record<string, unknown>>();
    const document = {
      getElementById: (id: string) => {
        if (!jsNodes.has(id)) {
          jsNodes.set(id, {
            style: {},
            innerHTML: "",
            setAttribute: jest.fn(),
            addEventListener: jest.fn(),
            querySelectorAll: () => []
          });
        }
        return jsNodes.get(id)!;
      }
    };
    const window: Record<string, unknown> = {
      google,
      addEventListener: jest.fn(),
      ReactNativeWebView: { postMessage: jest.fn() }
    };
    new Function("window", "document", script)(window, document);
    (window.__initGoogleMap as () => void)();
    expect(polylineCtor).not.toHaveBeenCalled();
  });

  it("omits 'Giao thông' (map-layer-option-traffic) completely from layer modal when Google key is unset", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    render(<TripMapView model={model} />);

    fireEvent.press(screen.getByTestId("map-layer-picker-btn"));
    expect(screen.getByTestId("map-layer-modal")).toBeTruthy();
    expect(screen.getByTestId("map-layer-option-standard")).toBeTruthy();
    expect(screen.getByTestId("map-layer-option-satellite")).toBeTruthy();
    expect(screen.queryByTestId("map-layer-option-traffic")).toBeNull();
  });
});
