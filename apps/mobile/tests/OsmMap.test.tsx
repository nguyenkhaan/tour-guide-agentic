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
    latLngBounds: jest.fn(), polyline: layer, divIcon: (options: unknown) => options,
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
  return { document, tileHandlers, tileLayer, markers, window, map, postMessage };
}

describe("Keyless Leaflet map", () => {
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
});
