import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";

import {
  buildMapViewModel,
  type MapViewModel
} from "../src/features/trip/models/mapViewModel";
import { TripMapView } from "../src/features/trip/components/TripMapView";
import { getScenarioBundle } from "../src/features/trip/fixtures/itineraryFixtures";
import { mockPoiCatalog } from "../src/features/trip/data/poiCatalog";

describe("buildMapViewModel", () => {
  it("builds a normalized MapViewModel for Day 1 with correct pins and segments", () => {
    const bundle = getScenarioBundle("da-lat", "valid");
    const model = buildMapViewModel(bundle, mockPoiCatalog, 1);

    expect(model.destinationId).toBe("da-lat");
    expect(model.destinationNameVi).toBe("Đà Lạt");
    expect(model.activeDayNumber).toBe(1);
    expect(model.availableDays.length).toBe(bundle.days.length);
    expect(model.pins.length).toBe(bundle.days[0].slots.length);
    expect(model.segments.length).toBe(bundle.days[0].slots.length - 1);

    // Verify mandatory attribution
    expect(model.attribution.tiles).toBe("© OpenStreetMap contributors");
    expect(model.attribution.routing).toBe("Định tuyến: openrouteservice");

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
    expect(model.attribution.tiles).toBe("© OpenStreetMap contributors");
  });
});

describe("TripMapView Component", () => {
  const createTestModel = (): MapViewModel => {
    const bundle = getScenarioBundle("da-lat", "valid");
    return buildMapViewModel(bundle, mockPoiCatalog, 1);
  };

  it("renders pins, segments, layer toggles, and mandatory OpenStreetMap attribution", () => {
    const model = createTestModel();
    render(<TripMapView model={model} />);

    // Pins rendered with order numbers
    expect(screen.getByText("1")).toBeTruthy();
    expect(screen.getByText("2")).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy();

    // Map layer controls
    expect(screen.getByText("Tiêu chuẩn")).toBeTruthy();
    expect(screen.getByText("Vệ tinh")).toBeTruthy();
    expect(screen.getByText("Giao thông")).toBeTruthy();

    // Attribution footer (mandatory AC 6)
    expect(
      screen.getByText("© OpenStreetMap contributors · Định tuyến: openrouteservice")
    ).toBeTruthy();
  });

  it("switches map layer when layer chip is pressed", () => {
    const model = createTestModel();
    render(<TripMapView model={model} />);

    const satelliteBtn = screen.getByRole("button", { name: "Vệ tinh" });
    fireEvent.press(satelliteBtn);

    expect(satelliteBtn.props.accessibilityState.selected).toBe(true);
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
