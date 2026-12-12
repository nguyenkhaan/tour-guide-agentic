import React from "react";
import { render } from "@testing-library/react-native";
import { buildOsmMapHtml, buildTripMapHtml } from "../src/features/trip/components/mapHtmlBuilder";
import { TripMapCanvas } from "../src/features/trip/components/TripMapCanvas.native";
import { getScenarioBundle } from "../src/features/trip/fixtures/itineraryFixtures";
import { mockPoiCatalog } from "../src/features/trip/data/poiCatalog";
import { buildMapViewModel } from "../src/features/trip/models/mapViewModel";
import { getLatestMockWebViewProps } from "./mocks/reactNativeWebview";
import { getApiBaseUrl } from "../src/config/environment";

const model = () => buildMapViewModel(getScenarioBundle("da-lat", "valid"), mockPoiCatalog, 1);

// Run the renderer controller against the Leaflet boundary, including bridge and tile events.
function mountRenderer(html: string) {
  type Handler = (...args: unknown[]) => void;
  const nodes = new Map<string, { style: Record<string, string>; addEventListener: jest.Mock }>();
  const document = { getElementById: (id: string) => {
    if (!nodes.has(id)) nodes.set(id, { style: {}, addEventListener: jest.fn() });
    return nodes.get(id)!;
  } };
  const tileHandlers: Record<string, Handler> = {};
  const markers: Array<{ options: { icon: { className: string } }; handlers: Record<string, Handler> }> = [];
  const circles: Array<{ center: unknown; options: unknown; popup?: string }> = [];
  const polygons: Array<{ points: unknown; options: unknown; popup?: string }> = [];
  const lines: unknown[] = [];
  const layer = () => ({ addTo: jest.fn().mockReturnThis(), clearLayers: jest.fn(), on: jest.fn() });
  const tileLayer = { ...layer(), redraw: jest.fn(), on: jest.fn((event: string, handler: Handler) => { tileHandlers[event] = handler; }) };
  const map = {
    fitBounds: jest.fn(), setView: jest.fn(), on: jest.fn(),
    getSize: () => ({ x: 390, y: 600 }),
    latLngToContainerPoint: () => ({ x: 150, y: 150 }),
    panTo: jest.fn(), zoomIn: jest.fn(), zoomOut: jest.fn(), invalidateSize: jest.fn()
  };
  const L = {
    map: () => map, tileLayer: () => tileLayer, layerGroup: layer,
    latLngBounds: jest.fn(), polyline: (points: unknown) => { lines.push(points); return layer(); }, divIcon: (options: unknown) => options,
    circle: (center: unknown, options: unknown) => {
      const entry: { center: unknown; options: unknown; popup?: string } = { center, options };
      circles.push(entry);
      return { ...layer(), bindPopup: (html: string) => { entry.popup = html; } };
    },
    polygon: (points: unknown, options: unknown) => {
      const entry: { points: unknown; options: unknown; popup?: string } = { points, options };
      polygons.push(entry);
      return { ...layer(), bindPopup: (html: string) => { entry.popup = html; } };
    },
    marker: (_point: unknown, options: { icon: { className: string } }) => {
      const handlers: Record<string, Handler> = {};
      markers.push({ options, handlers });
      return { ...layer(), on: (event: string, handler: Handler) => { handlers[event] = handler; } };
    },
    DomEvent: { disableClickPropagation: jest.fn() }
  };
  const postMessage = jest.fn();
  const window = { addEventListener: jest.fn(), ReactNativeWebView: { postMessage }, __mapBridge: undefined as unknown as (command: unknown) => void };
  const script = html.slice(html.lastIndexOf("<script>") + "<script>".length, html.lastIndexOf("</script>"));
  new Function("L", "document", "window", script)(L, document, window);
  return { document, tileHandlers, tileLayer, markers, circles, polygons, lines, window, map, postMessage };
}

describe("Keyless Leaflet map", () => {
  it("uses Voyager with attribution when a public CARTO key is configured", () => {
    const html = buildOsmMapHtml(model(), null, "standard", "synthetic-public-key");
    expect(html).toContain("basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png?key=synthetic-public-key");
    expect(html).toContain("https://carto.com/attribution/");
    expect(html).toContain("OpenStreetMap contributors");
    expect(html).toContain("https://tile.openstreetmap.org/{z}/{x}/{y}.png");
    expect(buildOsmMapHtml(model(), null, "satellite", "synthetic-public-key")).toContain("World_Imagery");
  });

  it("draws verified road geometry over Voyager and omits unavailable routes", () => {
    const data = buildMapViewModel(getScenarioBundle("da-lat", "valid"), mockPoiCatalog, 1, "standard", undefined, {
      "da-lat:poi:001->da-lat:poi:002": [{ lat: 11.9028, lon: 108.4489 }, { lat: 11.9417, lon: 108.4549 }]
    });
    const runtime = mountRenderer(buildOsmMapHtml(data, null, "standard", "synthetic-public-key"));
    expect(runtime.lines).toEqual([[[11.9028, 108.4489], [11.9417, 108.4549]], [[11.9028, 108.4489], [11.9417, 108.4549]]]);
  });

  it.each([undefined, "", "   "])("uses real OSM tiles without a Google key (%s)", (key) => {
    const html = buildTripMapHtml(model(), null, "standard", key);
    expect(html).toContain("https://tile.openstreetmap.org/{z}/{x}/{y}.png");
    expect(html).toContain("https://www.openstreetmap.org/copyright");
    expect(html).toContain("OpenStreetMap contributors");
    expect(html).not.toContain("maps.googleapis.com");
    expect(html).toContain('L.map("map-root"');
  });

  it("retains the optional Google renderer when a public key is explicitly supplied", () => {
    expect(buildTripMapHtml(model(), null, "standard", "test-public-key")).toContain("maps.googleapis.com/maps/api/js");
  });

  it("mounts the native canvas with Leaflet and preserves the POI selection bridge", () => {
    const selected = jest.fn();
    const data = model();
    render(<TripMapCanvas model={data} selectedPinId={data.pins[0].pinId} activeLayer="standard" onSelectPin={selected} variant="inline" googleMapsApiKey="" />);
    const props = getLatestMockWebViewProps();
    expect(props?.source?.html).toContain("tile.openstreetmap.org");
    expect(props?.source?.baseUrl === `${getApiBaseUrl()}/`).toBe(true);
    props?.onMessage?.({ nativeEvent: { data: JSON.stringify({ type: "PIN_SELECTED", pinId: data.pins[1].pinId }) } });
    expect(selected).toHaveBeenCalledWith(data.pins[1].pinId);
  });

  it("runs zoom, fit, selection and tile retry without losing markers", () => {
    const data = model();
    const runtime = mountRenderer(buildOsmMapHtml(data, null, "standard"));
    runtime.window.__mapBridge({ type: "ZOOM_IN" });
    runtime.window.__mapBridge({ type: "ZOOM_OUT" });
    runtime.window.__mapBridge({ type: "FIT_BOUNDS" });
    expect(runtime.map.zoomIn).toHaveBeenCalledTimes(1);
    expect(runtime.map.zoomOut).toHaveBeenCalledTimes(1);
    expect(runtime.map.fitBounds).toHaveBeenCalledTimes(2);

    const pin = runtime.markers.find((marker) => marker.options.icon.className === "pin-marker-icon");
    pin?.handlers.click();
    expect(runtime.postMessage).toHaveBeenCalledWith(JSON.stringify({ type: "PIN_SELECTED", pinId: data.pins[0].pinId, slotId: data.pins[0].slotId }));
    runtime.postMessage.mockClear();
    runtime.window.__mapBridge({ type: "SELECT_PIN", pinId: data.pins[1].pinId });
    expect(runtime.postMessage).not.toHaveBeenCalled();

    const markerCount = runtime.markers.length;
    runtime.tileHandlers.tileerror({ tile: { dataset: {} } });
    expect(runtime.document.getElementById("tile-error").style.display).toBe("block");
    const retry = runtime.document.getElementById("retry-tiles").addEventListener.mock.calls[0][1];
    retry();
    expect(runtime.tileLayer.redraw).toHaveBeenCalledTimes(1);
    expect(runtime.markers).toHaveLength(markerCount);
  });

  it("bundles syntactically valid Leaflet and map controller scripts", () => {
    const html = buildOsmMapHtml(model(), null, "standard");
    const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
    expect(scripts).toHaveLength(2);
    for (const [, script] of scripts) expect(() => new Function(script)).not.toThrow();
  });

  it("clears the tile warning only after all failed visible tiles recover or leave the view", () => {
    const runtime = mountRenderer(buildOsmMapHtml(model(), null, "standard"));
    const firstTile = { dataset: {} };
    const secondTile = { dataset: {} };
    runtime.tileHandlers.tileerror({ tile: firstTile });
    runtime.tileHandlers.tileerror({ tile: secondTile });
    runtime.tileHandlers.tileload({ tile: firstTile });
    expect(runtime.document.getElementById("tile-error").style.display).toBe("block");
    runtime.tileHandlers.tileload({ tile: secondTile });
    expect(runtime.document.getElementById("tile-error").style.display).toBe("none");
    runtime.tileHandlers.tileerror({ tile: firstTile });
    runtime.tileHandlers.tileunload({ tile: firstTile });
    expect(runtime.document.getElementById("tile-error").style.display).toBe("none");
  });

  it("renders active circle and polygon restricted areas on the OSM map with popups", () => {
    const viewModel = buildMapViewModel(
      getScenarioBundle("da-lat", "valid"),
      mockPoiCatalog,
      1,
      undefined,
      undefined,
      undefined,
      [
        {
          areaId: "da-lat:hazard:deo-prenn",
          name: "Đèo Prenn — nguy cơ sạt lở mùa mưa",
          warningLevel: "high",
          warningDescription: "Nguy cơ sạt lở taluy khi mưa lớn.",
          geometryType: "circle",
          center: { lat: 11.905358, lon: 108.448124 },
          radiusMeters: 450,
          polygon: null,
          effectiveUntil: "2027-12-31T23:59:59+07:00"
        },
        {
          areaId: "da-lat:hazard:ho-tuyen-lam",
          name: "Hồ Tuyền Lâm — vùng nước sâu",
          warningLevel: "high",
          warningDescription: "Cảnh báo đuối nước.",
          geometryType: "polygon",
          center: { lat: 11.88333, lon: 108.41667 },
          radiusMeters: null,
          polygon: [
            { lat: 11.886, lon: 108.4135 },
            { lat: 11.886, lon: 108.4198 },
            { lat: 11.8806, lon: 108.4198 },
            { lat: 11.8806, lon: 108.4135 }
          ],
          effectiveUntil: "2027-12-31T23:59:59+07:00"
        }
      ]
    );
    const runtime = mountRenderer(buildOsmMapHtml(viewModel, null, "standard"));
    expect(runtime.circles).toHaveLength(1);
    expect(runtime.circles[0].popup).toContain("Đèo Prenn");
    expect(runtime.polygons).toHaveLength(1);
    expect(runtime.polygons[0].popup).toContain("Hồ Tuyền Lâm");
  });
});
