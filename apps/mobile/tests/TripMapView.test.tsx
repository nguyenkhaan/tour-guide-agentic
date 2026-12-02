import React from "react";
import { StyleSheet, type StyleProp, type ViewStyle } from "react-native";
import { fireEvent, render, screen } from "@testing-library/react-native";

import {
  buildMapViewModel,
  type MapLayerFilter,
  type MapViewModel
} from "../src/features/trip/models/mapViewModel";
import { TripMapView } from "../src/features/trip/components/TripMapView";
import { buildOsmMapHtml } from "../src/features/trip/components/mapHtmlBuilder";
import type {
  TripMapCanvasHandle,
  TripMapCanvasProps
} from "../src/features/trip/components/TripMapCanvas.types";
import { getScenarioBundle } from "../src/features/trip/fixtures/itineraryFixtures";
import { mockPoiCatalog } from "../src/features/trip/data/poiCatalog";

describe("buildMapViewModel", () => {
  it("shows restriction status and unverified hours on the selected map stop", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const slot = bundle.days[0].slots[0];
    const model = buildMapViewModel({
      ...bundle,
      days: [{ ...bundle.days[0], slots: [{ ...slot, opening_hours: null, opening_hours_status: "unverified" }, ...bundle.days[0].slots.slice(1)] }, ...bundle.days.slice(1)],
      violations: [
        { rule: "restricted_area_active", severity: "error", slot_ref: slot.slot_id, message: "", suggestion: null },
        { rule: "restricted_area_unknown", severity: "warning", slot_ref: bundle.days[0].slots[1].slot_id, message: "", suggestion: null }
      ]
    }, mockPoiCatalog, 1);

    expect(model.pins[0].restrictionNoticeVi).toBe("Khu vực đang hạn chế");
    expect(model.pins[1].restrictionNoticeVi).toBe("Chưa rõ tình trạng khu vực");
    expect(model.pins[0].openingHoursLabelVi).toBe("Giờ mở cửa chưa xác minh");
    const { rerender } = render(<TripMapView model={model} selectedPinId={model.pins[0].pinId} />);
    expect(screen.getByText("Khu vực đang hạn chế")).toBeTruthy();
    expect(screen.getByText("Giờ mở cửa chưa xác minh")).toBeTruthy();
    rerender(<TripMapView model={model} selectedPinId={model.pins[1].pinId} />);
    expect(screen.getByText("Chưa rõ tình trạng khu vực")).toBeTruthy();
  });

  it("shows unverified opening hours in the inline itinerary map", () => {
    const bundle = getScenarioBundle("nha-trang", "valid");
    const slot = bundle.days[0].slots[0];
    const model = buildMapViewModel({
      ...bundle,
      days: [{ ...bundle.days[0], slots: [{ ...slot, opening_hours: null, opening_hours_status: "unverified" }, ...bundle.days[0].slots.slice(1)] }, ...bundle.days.slice(1)]
    }, mockPoiCatalog, 1);
    render(<TripMapView model={model} variant="inline" selectedPinId={model.pins[0].pinId} />);
    expect(screen.getByText("Giờ mở cửa chưa xác minh")).toBeTruthy();
  });

  it("builds a normalized MapViewModel for Day 1 with correct pins and segments", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    expect(model.destinationId).toBe("da-lat");
    expect(model.destinationNameVi).toBe("Đà Lạt");
    expect(model.activeDayNumber).toBe(1);
    expect(model.availableDays.length).toBe(bundle.days.length);
    expect(model.pins.length).toBe(bundle.days[0].slots.length);
    expect(model.segments.length).toBe(bundle.days[0].slots.length - 1);

    // Verify OSM/ORS attribution is removed per Phase 3 AC 1
    expect(model.attribution?.tiles ?? "").not.toContain("OpenStreetMap");
    expect(model.attribution?.routing ?? "").not.toContain("openrouteservice");

    // Pins order check
    model.pins.forEach((pin, index) => {
      expect(pin.orderNumber).toBe(index + 1);
      expect(pin.normalizedPosition.xPercent).toBeGreaterThanOrEqual(0);
      expect(pin.normalizedPosition.xPercent).toBeLessThanOrEqual(100);
      expect(pin.normalizedPosition.yPercent).toBeGreaterThanOrEqual(0);
      expect(pin.normalizedPosition.yPercent).toBeLessThanOrEqual(100);
      expect(pin.titleVi).toBeTruthy();
    });

    // Segments connectivity check
    for (let i = 0; i < model.segments.length; i++) {
      const seg = model.segments[i];
      expect(seg.fromOrder).toBe(i + 1);
      expect(seg.toOrder).toBe(i + 2);
      expect(seg.isUnverified).toBe(false);
    }
  });

  it("marks route segments as unverified when route_unknown scenario is active", () => {
    const bundle = getScenarioBundle("da-lat", "route_unknown");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    const unverifiedSeg = model.segments.find((s) => s.isUnverified);
    expect(unverifiedSeg).toBeDefined();
    expect(unverifiedSeg?.distanceLabelVi).toBe("Chưa xác minh di chuyển");
    expect(unverifiedSeg?.durationLabelVi).toBe("Chưa xác minh di chuyển");
    expect(unverifiedSeg?.summaryLabelVi).toBe("Chưa xác minh di chuyển");
    expect(unverifiedSeg?.summaryLabelVi).not.toMatch(/0 phút/);
    expect(model.pins[1].travelMinutesFromPrev).toBeNull();
    expect(model.pins[1].legSummaryVi).toBe("Chưa xác minh di chuyển");
  });

  it("handles empty day plan gracefully without throwing", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const emptyBundle = {
      ...bundle,
      days: []
    };
    const model = buildMapViewModel(emptyBundle, mockPoiCatalog, 1);

    expect(model.pins).toEqual([]);
    expect(model.segments).toEqual([]);
    expect(model.bounds).toBeDefined();
    expect(model.attribution?.tiles ?? "").not.toContain("OpenStreetMap");
  });
});

describe("TripMapView Component", () => {
  const createTestModel = (): MapViewModel => {
    const bundle = getScenarioBundle("da-lat", "valid");
    return buildMapViewModel(bundle, mockPoiCatalog, 1);
  };

  it("renders pins, compact layer picker button, and zero OpenStreetMap/ORS attribution", () => {
    const model = createTestModel();
    render(<TripMapView model={model} />);

    // Pins rendered with order numbers
    expect(screen.getByText("1")).toBeTruthy();
    expect(screen.getByText("2")).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy();

    // Compact layer picker button (Phase 3 AC 3)
    expect(screen.getByTestId("map-layer-picker-btn")).toBeTruthy();

    // OSM/ORS attribution removed (Phase 3 AC 1)
    expect(screen.queryByText(/OpenStreetMap contributors/i)).toBeNull();
    expect(screen.queryByText(/Định tuyến:\s*openrouteservice/i)).toBeNull();
    expect(screen.queryByTestId("map-attribution-text")).toBeNull();
  });

  it("switches map layer via map-layer-picker-btn and map-layer-modal", () => {
    const model = createTestModel();
    render(<TripMapView model={model} />);

    fireEvent.press(screen.getByTestId("map-layer-picker-btn"));
    expect(screen.getByTestId("map-layer-modal")).toBeTruthy();

    const satelliteOption = screen.getByTestId("map-layer-option-satellite");
    fireEvent.press(satelliteOption);

    expect(screen.queryByTestId("map-layer-modal")).toBeNull();
  });

  it("displays selected stop card with POI info and triggers onOpenDetail", () => {
    const model = createTestModel();
    const onSelectPin = jest.fn();
    const onOpenDetail = jest.fn();

    render(
      <TripMapView
        model={model}
        selectedPinId={model.pins[0].pinId}
        onSelectPin={onSelectPin}
        onOpenDetail={onOpenDetail}
      />
    );

    // Stop card header
    expect(screen.getByText("#1")).toBeTruthy();
    expect(screen.getByText(model.pins[0].titleVi)).toBeTruthy();
    expect(screen.getByText(model.pins[0].categoryLabelVi)).toBeTruthy();

    // Action button "Xem chi tiết địa điểm"
    const detailBtn = screen.getByRole("button", {
      name: `Xem chi tiết ${model.pins[0].titleVi}`
    });
    fireEvent.press(detailBtn);

    expect(onOpenDetail).toHaveBeenCalledWith(model.pins[0].poiId);
  });

  it("invokes onSelectPin when a pin is pressed", () => {
    const model = createTestModel();
    const onSelectPin = jest.fn();

    render(<TripMapView model={model} onSelectPin={onSelectPin} />);

    const pin2Btn = screen.getByRole("button", {
      name: `Điểm #2: ${model.pins[1].titleVi}`
    });
    fireEvent.press(pin2Btn);

    expect(onSelectPin).toHaveBeenCalledWith(model.pins[1].pinId);
  });

  it("invokes onSelectDay when day toggle chip is pressed", () => {
    const model = createTestModel();
    const onSelectDay = jest.fn();

    render(<TripMapView model={model} onSelectDay={onSelectDay} />);

    const day2Btn = screen.getByRole("button", { name: "Xem ngày 2" });
    fireEvent.press(day2Btn);

    expect(onSelectDay).toHaveBeenCalledWith(2);
  });

  it("displays unverified distance and travel time warning in bottom card when route is unverified", () => {
    const bundle = getScenarioBundle("da-lat", "route_unknown");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    // Select pin #2 which has unverified distance from prev
    render(
      <TripMapView
        model={model}
        selectedPinId={model.pins[1].pinId}
      />
    );

    expect(screen.getAllByText("Chưa xác minh di chuyển").length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText(/0 phút/)).toBeNull();
    expect(screen.queryByText(/Chưa xác minh km/)).toBeNull();
  });

  it("places unknown POI IDs in unverifiedStops without inventing fallback coordinates", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const withUnknownPoi = {
      ...bundle,
      days: [
        {
          ...bundle.days[0],
          slots: [
            bundle.days[0].slots[0],
            {
              ...bundle.days[0].slots[1],
              slot_id: "slot-unknown-poi",
              poi_id: "da-lat:poi:999"
            }
          ]
        }
      ]
    };

    const model = buildMapViewModel(withUnknownPoi, mockPoiCatalog, 1);

    expect(model.pins).toHaveLength(1);
    expect(model.unverifiedStops).toHaveLength(1);
    expect(model.unverifiedStops[0].poiId).toBe("da-lat:poi:999");

    render(<TripMapView model={model} />);
    expect(screen.getByLabelText("Các điểm chưa xác minh toạ độ")).toBeTruthy();
    expect(screen.getByText(/da-lat:poi:999/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Điểm #2/ })).toBeNull();
  });

  it("derives coastal_bay geographyHint for Nha Trang catalog POIs", () => {
    const bundle = getScenarioBundle("nha-trang", "valid");
    const nhaTrangBundle = {
      ...bundle,
      days: [
        {
          ...bundle.days[0],
          slots: [
            {
              ...bundle.days[0].slots[0],
              destination_id: "nha-trang" as const,
              poi_id: "nha-trang:poi:001"
            }
          ]
        }
      ]
    };

    const model = buildMapViewModel(nhaTrangBundle, mockPoiCatalog, 1);

    expect(model.destinationId).toBe("nha-trang");
    expect(model.geographyHint).toBe("coastal_bay");
    expect(model.pins).toHaveLength(1);
    expect(model.pins[0].coordinates).not.toBeNull();
  });
});

function assertTouchTargetAtLeast44(element: {
  props: { style?: StyleProp<ViewStyle>; hitSlop?: unknown; accessibilityRole?: unknown };
}): void {
  expect(element.props.accessibilityRole).toBe("button");
  const flatStyle = StyleSheet.flatten(element.props.style) as
    | { width?: number; minWidth?: number; height?: number; minHeight?: number }
    | undefined;
  const rawHitSlop = element.props.hitSlop;
  const hitSlop =
    typeof rawHitSlop === "number"
      ? { top: rawHitSlop, bottom: rawHitSlop, left: rawHitSlop, right: rawHitSlop }
      : (rawHitSlop as
          | { top?: number; bottom?: number; left?: number; right?: number }
          | undefined);

  const hitX = (hitSlop?.left ?? 0) + (hitSlop?.right ?? 0);
  const hitY = (hitSlop?.top ?? 0) + (hitSlop?.bottom ?? 0);
  const effectiveWidth = Math.max(flatStyle?.minWidth ?? 0, flatStyle?.width ?? 0) + hitX;
  const effectiveHeight = Math.max(flatStyle?.minHeight ?? 0, flatStyle?.height ?? 0) + hitY;

  expect(effectiveHeight).toBeGreaterThanOrEqual(44);
  if (flatStyle?.width !== undefined || flatStyle?.minWidth !== undefined) {
    expect(effectiveWidth).toBeGreaterThanOrEqual(44);
  }
}

describe("buildOsmMapHtml — Leaflet, Unverified Stops & OSM Attribution", () => {
  it("generates HTML with exact pin coordinates, active highlight, and OSM attribution", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    const html = buildOsmMapHtml(model, model.pins[0].pinId, "standard");

    expect(html).toContain("<!DOCTYPE html");
    expect(html).toContain("OpenStreetMap contributors");
    expect(html).not.toContain("Định tuyến: openrouteservice");

    for (const pin of model.pins) {
      expect(pin.coordinates).not.toBeNull();
      expect(html).toContain(String(pin.coordinates?.lat));
      expect(html).toContain(String(pin.coordinates?.lon));
      expect(html).toContain(pin.titleVi);
    }

    // Active selected pin uses #B22459 highlight token
    expect(html.toUpperCase()).toContain("#B22459");
  });

  it("preserves satellite imagery and falls back to streets for unsupported traffic", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    const standardHtml = buildOsmMapHtml(model, null, "standard");
    const satelliteHtml = buildOsmMapHtml(model, null, "satellite");
    const trafficHtml = buildOsmMapHtml(model, null, "traffic");

    expect(standardHtml).not.toBe(satelliteHtml);
    expect(standardHtml).toBe(trafficHtml);
    for (const variantHtml of [standardHtml, satelliteHtml, trafficHtml]) {
      expect(variantHtml).toContain("OpenStreetMap contributors");
    }
  });

  it("excludes unverifiedStops from plotted pins and renders dashed/unverified styling for route_unknown", () => {
    const bundle = getScenarioBundle("da-lat", "route_unknown");
    const withUnknownPoi = {
      ...bundle,
      days: [
        {
          ...bundle.days[0],
          slots: [
            ...bundle.days[0].slots,
            {
              ...bundle.days[0].slots[0],
              slot_id: "slot-unverified-coords",
              poi_id: "da-lat:poi:999"
            }
          ]
        }
      ]
    };
    const model = buildMapViewModel(withUnknownPoi, mockPoiCatalog, 1);

    expect(model.unverifiedStops.some((s) => s.poiId === "da-lat:poi:999")).toBe(true);
    const html = buildOsmMapHtml(model, null, "standard");

    expect(html).not.toContain('"poiId":"da-lat:poi:999"');
    expect(html).toMatch(/dasharray|dashed/i);
  });

  it("handles empty pins without throwing and remains bounded by destination bounds", () => {
    const bundle = getScenarioBundle("nha-trang", "valid");
    const emptyModel = buildMapViewModel({ ...bundle, days: [] }, mockPoiCatalog, 1);

    const html = buildOsmMapHtml(emptyModel, null, "standard");
    expect(html).toContain("<html");
    expect(html).toContain("OpenStreetMap contributors");
    const payload = html.match(/var payload = (.+);/)?.[1] ?? "";
    expect(JSON.parse(payload).pins).toEqual([]);
    expect(payload).not.toContain("NaN");
    expect(payload).not.toContain("undefined");
  });
});

describe("buildOsmMapHtml & buildMapViewModel — Metamorphic Invariants & Security", () => {
  it("is deterministic/idempotent for identical inputs", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    const first = buildOsmMapHtml(model, model.pins[1].pinId, "standard");
    const second = buildOsmMapHtml(model, model.pins[1].pinId, "standard");
    expect(first).toBe(second);
  });

  it("preserves pin conservation and bounds containment across days", () => {
    for (const dayNumber of [1, 2, 3]) {
      const bundle = getScenarioBundle("da-lat", "valid");
      const dayPlan = bundle.days.find((d) => d.day_number === dayNumber);
      if (!dayPlan) continue;

      const model = buildMapViewModel(bundle, mockPoiCatalog, dayNumber);
      expect(model.pins.length + model.unverifiedStops.length).toBe(dayPlan.slots.length);
      expect(model.segments.length).toBe(Math.max(0, model.pins.length - 1));
      expect(model.bounds.north).toBeGreaterThanOrEqual(model.bounds.south);
      expect(model.bounds.east).toBeGreaterThanOrEqual(model.bounds.west);

      for (const pin of model.pins) {
        expect(pin.coordinates).not.toBeNull();
        if (pin.coordinates) {
          expect(pin.coordinates.lat).toBeGreaterThanOrEqual(model.bounds.south);
          expect(pin.coordinates.lat).toBeLessThanOrEqual(model.bounds.north);
          expect(pin.coordinates.lon).toBeGreaterThanOrEqual(model.bounds.west);
          expect(pin.coordinates.lon).toBeLessThanOrEqual(model.bounds.east);
        }
      }
    }
  });

  it("never leaks backend provider secrets or calls routing/weather APIs directly in map HTML", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);
    const html = buildOsmMapHtml(model, null, "standard");

    expect(html).not.toContain("api.heigit.org");
    expect(html).not.toContain("open-meteo.com");
    expect(html).not.toContain("ORS_API_KEY");
    expect(html).not.toContain("AGENT_API_KEY");
    expect(html).not.toContain("GEMINI_API_KEY");
    expect(html).not.toContain("QDRANT_API_KEY");
  });

  it("escapes untrusted POI title strings to prevent script or HTML injection", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);
    const xssModel: MapViewModel = {
      ...model,
      pins: model.pins.map((pin, idx) =>
        idx === 0
          ? {
              ...pin,
              titleVi: '</script><img src=x onerror=alert("xss")>'
            }
          : pin
      )
    };

    const html = buildOsmMapHtml(xssModel, null, "standard");
    expect(html).not.toContain('</script><img src=x onerror=alert("xss")>');
  });
});

describe("TripMapView — Extended Surface (TripMapCanvas, Zoom/Fit, Expand/Collapse, Touch Targets)", () => {
  it("accepts MapViewModel via viewModel prop, renders TripMapCanvas, attribution testID, and zoom/fit controls", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);
    const onToggleExpand = jest.fn();
    const onSelectSlot = jest.fn();
    const onOpenSlotDetail = jest.fn();

    // Compile-time check for TripMapCanvas contract types
    const _canvasContractCheck: TripMapCanvasProps = {
      model,
      selectedPinId: model.pins[0].pinId,
      activeLayer: "standard" satisfies MapLayerFilter,
      onSelectPin: jest.fn(),
      variant: "inline",
      testID: "trip-map-canvas"
    };
    const _handleTypeCheck: TripMapCanvasHandle | null = null;
    expect(_canvasContractCheck.variant).toBe("inline");
    expect(_handleTypeCheck).toBeNull();

    render(
      <TripMapView
        viewModel={model}
        selectedSlotId={model.pins[0].slotId}
        onSelectSlot={onSelectSlot}
        onOpenSlotDetail={onOpenSlotDetail}
        variant="inline"
        onToggleExpand={onToggleExpand}
      />
    );

    expect(screen.getByTestId("trip-map-view")).toBeTruthy();
    expect(screen.getByTestId("trip-map-canvas")).toBeTruthy();
    expect(screen.queryByTestId("map-attribution-text")).toBeNull();
    expect(screen.queryByText(/OpenStreetMap contributors/i)).toBeNull();

    const zoomInBtn = screen.getByTestId("map-zoom-in-btn");
    const zoomOutBtn = screen.getByTestId("map-zoom-out-btn");
    const fitBoundsBtn = screen.getByTestId("map-fit-bounds-btn");
    const expandBtn = screen.getByTestId("map-expand-button");
    const layerPickerBtn = screen.getByTestId("map-layer-picker-btn");

    assertTouchTargetAtLeast44(zoomInBtn);
    assertTouchTargetAtLeast44(zoomOutBtn);
    assertTouchTargetAtLeast44(fitBoundsBtn);
    assertTouchTargetAtLeast44(expandBtn);
    assertTouchTargetAtLeast44(layerPickerBtn);

    fireEvent.press(zoomInBtn);
    fireEvent.press(zoomOutBtn);
    fireEvent.press(fitBoundsBtn);
    fireEvent.press(expandBtn);

    expect(screen.getByTestId("map-fullscreen-modal")).toBeTruthy();
    const collapseBtn = screen.getByTestId("map-collapse-button");
    assertTouchTargetAtLeast44(collapseBtn);
    fireEvent.press(collapseBtn);
    expect(screen.queryByTestId("map-fullscreen-modal")).toBeNull();
  });

  it("opens slot detail directly when a pin is pressed on TripMapView", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);
    const onSelectSlot = jest.fn();
    const onOpenSlotDetail = jest.fn();

    render(
      <TripMapView
        viewModel={model}
        selectedSlotId={model.pins[0].slotId}
        onSelectSlot={onSelectSlot}
        onOpenSlotDetail={onOpenSlotDetail}
      />
    );

    const pin2Btn = screen.getByRole("button", {
      name: `Điểm #2: ${model.pins[1].titleVi}`
    });
    fireEvent.press(pin2Btn);
    expect(onSelectSlot).toHaveBeenCalledWith(model.pins[1].slotId);
    expect(onOpenSlotDetail).toHaveBeenCalledWith(model.pins[1].slotId);
  });
});
