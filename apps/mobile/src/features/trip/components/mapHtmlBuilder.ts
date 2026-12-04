import type { MapLayerFilter, MapViewModel } from "../models/mapViewModel";
import { buildOsmMapHtml } from "./osmMapHtmlBuilder";

export { buildOsmMapHtml };

interface SerializedPin {
  pinId: string;
  slotId: string;
  poiId: string;
  orderNumber: number;
  titleVi: string;
  categoryLabelVi: string;
  timeWindow: string;
  lat: number;
  lon: number;
  hasErrorViolation: boolean;
  hasWarningViolation: boolean;
  legSummaryVi: string;
  isRouteUnverified: boolean;
}

interface SerializedSegment {
  segmentId: string;
  fromOrder: number;
  toOrder: number;
  fromPinId: string;
  toPinId: string;
  fromLat: number;
  fromLon: number;
  toLat: number;
  toLon: number;
  waypoints: Array<[number, number]>;
  hasRoadGeometry: boolean;
  summaryLabelVi: string;
  isUnverified: boolean;
}

interface GoogleLayerConfig {
  id: "standard" | "satellite" | "traffic";
  mapTypeId: "roadmap" | "hybrid";
  enableTraffic: boolean;
  canvasBg: string;
  gridColor: string;
  labelVi: string;
}

function resolveGoogleLayerConfig(activeLayer: MapLayerFilter): GoogleLayerConfig {
  switch (activeLayer) {
    case "satellite":
    case "terrain":
      return {
        id: "satellite",
        mapTypeId: "hybrid",
        enableTraffic: false,
        canvasBg: "#1E293B",
        gridColor: "rgba(148, 163, 184, 0.22)",
        labelVi: "Vệ tinh"
      };
    case "traffic":
    case "osm_detail":
      return {
        id: "traffic",
        mapTypeId: "roadmap",
        enableTraffic: true,
        canvasBg: "#EEF2F6",
        gridColor: "rgba(100, 116, 139, 0.2)",
        labelVi: "Giao thông"
      };
    case "standard":
    default:
      return {
        id: "standard",
        mapTypeId: "roadmap",
        enableTraffic: false,
        canvasBg: "#E6EFF9",
        gridColor: "rgba(148, 163, 184, 0.26)",
        labelVi: "Tiêu chuẩn"
      };
  }
}

function escapeHtmlText(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function serializeForInlineScript(payload: unknown): string {
  return JSON.stringify(payload)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

function safeFinite(value: number | null | undefined, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

/**
 * Generates an interactive Google Maps JS API HTML document for WebView/iframe,
 * falling back cleanly to an interactive offline SVG renderer when the client key is unset or offline.
 */
export function buildGoogleMapHtml(
  model: MapViewModel,
  selectedPinId: string | null,
  activeLayer: MapLayerFilter,
  googleMapsApiKey?: string
): string {
  const verifiedPins: SerializedPin[] = [];
  const pinByOrder = new Map<number, SerializedPin>();

  for (const pin of model.pins) {
    if (
      !pin.coordinates ||
      !Number.isFinite(pin.coordinates.lat) ||
      !Number.isFinite(pin.coordinates.lon)
    ) {
      continue;
    }
    const serialized: SerializedPin = {
      pinId: pin.pinId,
      slotId: pin.slotId,
      poiId: pin.poiId,
      orderNumber: pin.orderNumber,
      titleVi: pin.titleVi,
      categoryLabelVi: pin.categoryLabelVi,
      timeWindow: pin.timeWindow,
      lat: pin.coordinates.lat,
      lon: pin.coordinates.lon,
      hasErrorViolation: Boolean(pin.hasErrorViolation),
      hasWarningViolation: Boolean(pin.hasWarningViolation),
      legSummaryVi: pin.legSummaryVi,
      isRouteUnverified: Boolean(pin.isRouteUnverified)
    };
    verifiedPins.push(serialized);
    pinByOrder.set(pin.orderNumber, serialized);
  }

  const serializedSegments: SerializedSegment[] = [];
  for (const seg of model.segments) {
    const fromPin = pinByOrder.get(seg.fromOrder);
    const toPin = pinByOrder.get(seg.toOrder);
    if (!fromPin || !toPin) continue;

    const isUnverified = Boolean(seg.isUnverified);
    const verifiedWaypoints: Array<[number, number]> =
      !isUnverified && seg.hasRoadGeometry && Array.isArray(seg.waypoints)
        ? seg.waypoints
            .filter(
              (pt) =>
                pt != null &&
                Number.isFinite(pt.lat) &&
                Number.isFinite(pt.lon)
            )
            .map((pt) => [pt.lat, pt.lon])
        : [];
    const hasRoadGeometry = !isUnverified && verifiedWaypoints.length >= 2;

    serializedSegments.push({
      segmentId: seg.segmentId,
      fromOrder: seg.fromOrder,
      toOrder: seg.toOrder,
      fromPinId: fromPin.pinId,
      toPinId: toPin.pinId,
      fromLat: fromPin.lat,
      fromLon: fromPin.lon,
      toLat: toPin.lat,
      toLon: toPin.lon,
      waypoints: hasRoadGeometry ? verifiedWaypoints : [],
      hasRoadGeometry,
      summaryLabelVi: seg.summaryLabelVi,
      isUnverified
    });
  }

  const safeBounds = {
    north: safeFinite(model.bounds?.north, 12.1),
    south: safeFinite(model.bounds?.south, 11.65),
    east: safeFinite(model.bounds?.east, 108.55),
    west: safeFinite(model.bounds?.west, 108.2)
  };
  const centerLat = safeFinite(
    model.center?.lat,
    Math.round(((safeBounds.north + safeBounds.south) / 2) * 100000) / 100000
  );
  const centerLon = safeFinite(
    model.center?.lon,
    Math.round(((safeBounds.east + safeBounds.west) / 2) * 100000) / 100000
  );
  const zoomHint = safeFinite(model.zoomHint, 13);

  const layerConfig = resolveGoogleLayerConfig(activeLayer);
  const trimmedKey = typeof googleMapsApiKey === "string" ? googleMapsApiKey.trim() : "";
  const hasGoogleKey = trimmedKey.length > 0;

  const serializedRestrictedAreas = (model.restrictedAreas ?? [])
    .filter((area) => {
      if (area.geometryType === "circle") {
        return (
          area.center != null &&
          Number.isFinite(area.center.lat) &&
          Number.isFinite(area.center.lon) &&
          typeof area.radiusMeters === "number" &&
          Number.isFinite(area.radiusMeters) &&
          area.radiusMeters > 0
        );
      }
      return (
        area.geometryType === "polygon" &&
        Array.isArray(area.polygon) &&
        area.polygon.length >= 3 &&
        area.polygon.every((pt) => Number.isFinite(pt.lat) && Number.isFinite(pt.lon))
      );
    })
    .map((area) => ({
      areaId: area.areaId,
      name: area.name,
      warningLevel: area.warningLevel,
      warningDescription: area.warningDescription,
      geometryType: area.geometryType,
      center: area.center ? { lat: area.center.lat, lon: area.center.lon } : null,
      radiusMeters: area.radiusMeters,
      polygon: area.polygon ? area.polygon.map((pt) => [pt.lat, pt.lon]) : null,
      effectiveUntil: area.effectiveUntil
    }));

  const payload = {
    destinationNameVi: model.destinationNameVi,
    activeDayNumber: model.activeDayNumber,
    bounds: safeBounds,
    center: { lat: centerLat, lon: centerLon },
    zoomHint,
    selectedPinId: selectedPinId ?? null,
    layer: layerConfig,
    pins: verifiedPins,
    segments: serializedSegments,
    restrictedAreas: serializedRestrictedAreas
  };

  const serializedPayload = serializeForInlineScript(payload);
  const googleMapsScriptTag = hasGoogleKey
    ? `<script async defer src="https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(
        trimmedKey
      )}&callback=__initGoogleMap" onerror="window.__activateOfflineFallback && window.__activateOfflineFallback()"></script>`
    : "";

  return `<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>${escapeHtmlText(model.destinationNameVi)} — Google Maps</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
    html, body {
      width: 100%;
      height: 100%;
      overflow: hidden;
      background: ${layerConfig.canvasBg};
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      user-select: none;
    }
    #map-root {
      position: relative;
      width: 100%;
      height: 100%;
      background: ${layerConfig.canvasBg};
      touch-action: none;
    }
    #google-map-canvas {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      display: none;
    }
    #offline-map-canvas {
      position: relative;
      width: 100%;
      height: 100%;
      overflow: hidden;
      background: ${layerConfig.canvasBg};
    }
    #offline-svg {
      width: 100%;
      height: 100%;
      display: block;
    }
    #offline-pins-layer {
      position: absolute;
      inset: 0;
      pointer-events: none;
    }
    .pin-marker-wrap {
      position: absolute;
      transform: translate(-50%, -82%);
      pointer-events: auto;
    }
    .pin-btn {
      position: relative;
      min-width: 44px;
      min-height: 44px;
      border: 0;
      background: transparent;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: flex-start;
      cursor: pointer;
      padding: 0;
      outline: none;
    }
    .pin-teardrop {
      width: 30px;
      height: 30px;
      border-radius: 8px;
      background: #FFFFFF;
      border: 1.5px solid #16201B;
      transform: none;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 3px 10px rgba(17, 21, 39, 0.34);
      transition: transform 0.16s ease, background-color 0.16s ease, box-shadow 0.16s ease;
      margin-top: 2px;
      flex-shrink: 0;
    }
    .pin-teardrop.is-error {
      border-color: #D64545;
    }
    .pin-teardrop.is-selected {
      background: #2F6B45;
      border-color: #2F6B45;
      transform: scale(1.08);
      box-shadow: 0 0 0 4px rgba(47, 107, 69, 0.22), 0 5px 14px rgba(22, 32, 27, 0.25);
    }
    .pin-teardrop.is-selected .pin-num { color: #FFFFFF; }
    .pin-num {
      transform: none;
      color: #16201B;
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 13px;
      font-weight: 600;
      line-height: 1;
    }
    .pin-label {
      margin-top: 5px;
      max-width: 112px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      background: rgba(255, 255, 255, 0.96);
      color: #171B30;
      font-size: 10px;
      font-weight: 700;
      padding: 2px 6px;
      border-radius: 999px;
      border: 1px solid #D9DDEC;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.16);
    }
    .pin-btn.is-selected .pin-label {
      background: #B22459;
      color: #FFFFFF;
      border-color: #B22459;
    }
    .seg-pill-wrap {
      position: absolute;
      transform: translate(-50%, -50%);
      pointer-events: auto;
    }
    .seg-pill {
      display: inline-block;
      background: rgba(255, 255, 255, 0.96);
      border: 1px solid #D9DDEC;
      border-radius: 999px;
      padding: 2px 7px;
      font-size: 9px;
      font-weight: 700;
      color: #1F2937;
      white-space: nowrap;
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.16);
      cursor: pointer;
    }
    .seg-pill.is-unverified {
      color: #92400E;
      border-color: #FCD34D;
      background: #FEF3C7;
    }
    .offline-line-unverified {
      stroke: #F59E0B;
      stroke-width: 3.5;
      stroke-dasharray: 6, 8;
      stroke-linecap: round;
      fill: none;
    }
    #layer-badge {
      position: absolute;
      left: 10px;
      top: 10px;
      z-index: 650;
      background: rgba(255, 255, 255, 0.92);
      color: #171B30;
      border: 1px solid #D9DDEC;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 11px;
      font-weight: 700;
      pointer-events: none;
    }
    #empty-banner {
      position: absolute;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
      background: rgba(255, 255, 255, 0.94);
      border: 1px solid #D9DDEC;
      border-radius: 12px;
      padding: 10px 14px;
      font-size: 12px;
      font-weight: 600;
      color: #4B5563;
      z-index: 650;
      display: none;
      pointer-events: none;
    }
  </style>
</head>
<body>
  <div id="map-root" role="region" aria-label="Bản đồ tương tác Google Maps" data-layer="${escapeHtmlText(
    layerConfig.id
  )}" data-map-type="${escapeHtmlText(layerConfig.mapTypeId)}">
    <div id="google-map-canvas"></div>
    <div id="offline-map-canvas">
      <svg id="offline-svg" xmlns="http://www.w3.org/2000/svg"></svg>
      <div id="offline-pins-layer"></div>
    </div>
    <div id="layer-badge">${escapeHtmlText(layerConfig.labelVi)}</div>
    <div id="empty-banner">Chưa có điểm có toạ độ xác minh</div>
  </div>
  ${googleMapsScriptTag}
  <script>
    (function() {
      var payload = ${serializedPayload};
      var state = {
        selectedPinId: payload.selectedPinId,
        zoomFactor: 1,
        panX: 0,
        panY: 0,
        googleReady: false,
        gMap: null,
        gMarkers: [],
        gPolylines: [],
        trafficLayer: null
      };

      var emptyBanner = document.getElementById("empty-banner");
      emptyBanner.style.display = payload.pins.length === 0 ? "block" : "none";

      function postToHost(messageObj) {
        var serialized = JSON.stringify(messageObj);
        if (window.ReactNativeWebView != null && typeof window.ReactNativeWebView.postMessage === "function") {
          window.ReactNativeWebView.postMessage(serialized);
        }
        if (window.parent != null && window.parent !== window && typeof window.parent.postMessage === "function") {
          window.parent.postMessage(serialized, "*");
        }
      }

      function escapeText(value) {
        return String(value)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }

      function findPinById(pinId) {
        for (var i = 0; i < payload.pins.length; i++) {
          if (payload.pins[i].pinId === pinId || payload.pins[i].slotId === pinId) {
            return payload.pins[i];
          }
        }
        return null;
      }

      function projectPoint(lat, lon, width, height) {
        var latSpan = Math.max(payload.bounds.north - payload.bounds.south, 0.005);
        var lonSpan = Math.max(payload.bounds.east - payload.bounds.west, 0.005);
        var padX = width * 0.14;
        var padY = height * 0.16;
        var baseX = padX + ((lon - payload.bounds.west) / lonSpan) * (width - padX * 2);
        var baseY = padY + ((payload.bounds.north - lat) / latSpan) * (height - padY * 2);
        var cx = width / 2;
        var cy = height / 2;
        return {
          x: cx + (baseX - cx) * state.zoomFactor + state.panX,
          y: cy + (baseY - cy) * state.zoomFactor + state.panY
        };
      }

      function midpointOnPoints(pts) {
        if (!pts || pts.length === 0) return { x: 0, y: 0 };
        if (pts.length === 1) return pts[0];
        var total = 0;
        var segLens = [];
        for (var i = 0; i < pts.length - 1; i++) {
          var dx = pts[i + 1].x - pts[i].x;
          var dy = pts[i + 1].y - pts[i].y;
          var len = Math.sqrt(dx * dx + dy * dy);
          segLens.push(len);
          total += len;
        }
        if (total <= 0) return pts[Math.floor(pts.length / 2)];
        var half = total / 2;
        var acc = 0;
        for (var j = 0; j < segLens.length; j++) {
          if (acc + segLens[j] >= half && segLens[j] > 0) {
            var r = (half - acc) / segLens[j];
            return {
              x: pts[j].x + (pts[j + 1].x - pts[j].x) * r,
              y: pts[j].y + (pts[j + 1].y - pts[j].y) * r
            };
          }
          acc += segLens[j];
        }
        return pts[Math.floor(pts.length / 2)];
      }

      function renderOfflineCanvas() {
        var container = document.getElementById("offline-map-canvas");
        var svg = document.getElementById("offline-svg");
        var pinsLayer = document.getElementById("offline-pins-layer");
        if (!container || !svg || !pinsLayer) return;

        var width = container.clientWidth || 360;
        var height = container.clientHeight || 232;
        svg.setAttribute("viewBox", "0 0 " + width + " " + height);

        var svgMarkup = [];
        for (var gx = 40; gx < width; gx += 48) {
          svgMarkup.push('<line x1="' + gx + '" y1="0" x2="' + gx + '" y2="' + height + '" stroke="' + payload.layer.gridColor + '" stroke-width="1" />');
        }
        for (var gy = 40; gy < height; gy += 48) {
          svgMarkup.push('<line x1="0" y1="' + gy + '" x2="' + width + '" y2="' + gy + '" stroke="' + payload.layer.gridColor + '" stroke-width="1" />');
        }

        var overlaysHtml = [];
        for (var s = 0; s < payload.segments.length; s++) {
          var seg = payload.segments[s];
          if (seg.isUnverified || !seg.hasRoadGeometry || !seg.waypoints || seg.waypoints.length < 2) {
            continue;
          }
          var rawPts = seg.waypoints;
          var screenPts = [];
          var pathParts = [];
          for (var k = 0; k < rawPts.length; k++) {
            var p = projectPoint(rawPts[k][0], rawPts[k][1], width, height);
            screenPts.push(p);
            pathParts.push((k === 0 ? "M " : "L ") + p.x.toFixed(1) + " " + p.y.toFixed(1));
          }
          var dAttr = pathParts.join(" ");
          var isHighlighted = state.selectedPinId != null && (seg.fromPinId === state.selectedPinId || seg.toPinId === state.selectedPinId);

          svgMarkup.push('<path d="' + dAttr + '" stroke="#FFFFFF" stroke-width="' + (isHighlighted ? 8 : 6) + '" stroke-linecap="round" stroke-linejoin="round" fill="none" opacity="0.9" />');
          svgMarkup.push('<path d="' + dAttr + '" stroke="#C45A32" stroke-dasharray="6 6" stroke-width="' + (isHighlighted ? 4 : 3) + '" stroke-linecap="round" stroke-linejoin="round" fill="none" />');

          var mid = midpointOnPoints(screenPts);
          overlaysHtml.push(
            '<div class="seg-pill-wrap" style="left:' + mid.x.toFixed(1) + 'px;top:' + mid.y.toFixed(1) + 'px;">' +
              '<button type="button" class="seg-pill" data-target-pin="' + escapeText(seg.toPinId) + '">' + escapeText(seg.summaryLabelVi) + '</button>' +
            '</div>'
          );
        }

        svg.innerHTML = svgMarkup.join("");

        for (var i = 0; i < payload.pins.length; i++) {
          var pin = payload.pins[i];
          var pt = projectPoint(pin.lat, pin.lon, width, height);
          var isSelected = state.selectedPinId === pin.pinId;
          var btnCls = isSelected ? "pin-btn is-selected" : "pin-btn";
          var dropCls = "pin-teardrop" + (isSelected ? " is-selected" : "") + (pin.hasErrorViolation ? " is-error" : "");
          overlaysHtml.push(
            '<div class="pin-marker-wrap" style="left:' + pt.x.toFixed(1) + 'px;top:' + pt.y.toFixed(1) + 'px;z-index:' + (isSelected ? 500 : 100 + i) + ';">' +
              '<button type="button" class="' + btnCls + '" data-pin-id="' + escapeText(pin.pinId) + '" aria-label="' + escapeText("Điểm #" + pin.orderNumber + ": " + pin.titleVi) + '">' +
                '<span class="' + dropCls + '"><span class="pin-num">' + String(pin.orderNumber) + '</span></span>' +
                '<span class="pin-label">' + escapeText(pin.titleVi) + '</span>' +
              '</button>' +
            '</div>'
          );
        }

        pinsLayer.innerHTML = overlaysHtml.join("");

        var pinButtons = pinsLayer.querySelectorAll("[data-pin-id]");
        for (var b = 0; b < pinButtons.length; b++) {
          pinButtons[b].addEventListener("click", function(ev) {
            var pid = ev.currentTarget.getAttribute("data-pin-id");
            if (pid) selectPin(pid, true, false);
          });
        }
        var pillButtons = pinsLayer.querySelectorAll("[data-target-pin]");
        for (var c = 0; c < pillButtons.length; c++) {
          pillButtons[c].addEventListener("click", function(ev) {
            var pid = ev.currentTarget.getAttribute("data-target-pin");
            if (pid) selectPin(pid, true, true);
          });
        }
      }

      function clearGoogleOverlays() {
        for (var i = 0; i < state.gMarkers.length; i++) {
          state.gMarkers[i].setMap(null);
        }
        state.gMarkers = [];
        for (var j = 0; j < state.gPolylines.length; j++) {
          state.gPolylines[j].setMap(null);
        }
        state.gPolylines = [];
      }

      function renderGoogleOverlays() {
        if (!state.googleReady || !state.gMap || !window.google || !window.google.maps) return;
        clearGoogleOverlays();

        var areas = Array.isArray(payload.restrictedAreas) ? payload.restrictedAreas : [];
        for (var r = 0; r < areas.length; r++) {
          var area = areas[r];
          var overlay = null;
          if (area.geometryType === "circle" && area.center && area.radiusMeters > 0) {
            overlay = new window.google.maps.Circle({
              map: state.gMap,
              center: { lat: area.center.lat, lng: area.center.lon },
              radius: area.radiusMeters,
              strokeColor: "#DC2626",
              strokeOpacity: 0.9,
              strokeWeight: 2,
              fillColor: "#EF4444",
              fillOpacity: 0.18
            });
          } else if (area.geometryType === "polygon" && Array.isArray(area.polygon) && area.polygon.length >= 3) {
            var polyPath = [];
            for (var vp = 0; vp < area.polygon.length; vp++) {
              polyPath.push({ lat: area.polygon[vp][0], lng: area.polygon[vp][1] });
            }
            overlay = new window.google.maps.Polygon({
              map: state.gMap,
              paths: polyPath,
              strokeColor: "#DC2626",
              strokeOpacity: 0.9,
              strokeWeight: 2,
              fillColor: "#EF4444",
              fillOpacity: 0.18
            });
          }
          if (overlay) {
            state.gPolylines.push(overlay);
          }
        }

        for (var s = 0; s < payload.segments.length; s++) {
          var seg = payload.segments[s];
          if (seg.isUnverified || !seg.hasRoadGeometry || !seg.waypoints || seg.waypoints.length < 2) {
            continue;
          }
          var rawPts = seg.waypoints;
          var path = [];
          for (var k = 0; k < rawPts.length; k++) {
            path.push({ lat: rawPts[k][0], lng: rawPts[k][1] });
          }
          var isHighlighted = state.selectedPinId != null && (seg.fromPinId === state.selectedPinId || seg.toPinId === state.selectedPinId);
          var polyline = new window.google.maps.Polyline({
            path: path,
            map: state.gMap,
            strokeColor: "#C45A32",
            strokeOpacity: 0.96,
            strokeWeight: isHighlighted ? 5.5 : 4.5,
            icons: []
          });
          state.gPolylines.push(polyline);
        }

        for (var i = 0; i < payload.pins.length; i++) {
          var pin = payload.pins[i];
          var isSelected = state.selectedPinId === pin.pinId;
          var fillColor = isSelected ? "#2F6B45" : (pin.hasErrorViolation ? "#D64545" : "#16201B");
          var marker = new window.google.maps.Marker({
            position: { lat: pin.lat, lng: pin.lon },
            map: state.gMap,
            title: pin.titleVi,
            label: {
              text: String(pin.orderNumber),
              color: "#FFFFFF",
              fontWeight: "800",
              fontSize: "12px"
            },
            icon: {
              path: window.google.maps.SymbolPath.CIRCLE,
              scale: isSelected ? 16 : 14,
              fillColor: fillColor,
              fillOpacity: 1,
              strokeColor: "#FFFFFF",
              strokeWeight: 2.5
            },
            zIndex: isSelected ? 1000 : 100 + i
          });
          marker.addListener("click", (function(targetPinId) {
            return function() {
              selectPin(targetPinId, true, false);
            };
          })(pin.pinId));
          state.gMarkers.push(marker);
        }
      }

      function fitGoogleBounds() {
        if (!state.googleReady || !state.gMap || !window.google || !window.google.maps) return;
        if (payload.pins.length === 0) {
          state.gMap.setCenter({ lat: payload.center.lat, lng: payload.center.lon });
          state.gMap.setZoom(payload.zoomHint);
          return;
        }
        if (payload.pins.length === 1 && payload.segments.length === 0) {
          state.gMap.setCenter({ lat: payload.pins[0].lat, lng: payload.pins[0].lon });
          state.gMap.setZoom(14);
          return;
        }
        var bounds = new window.google.maps.LatLngBounds();
        for (var i = 0; i < payload.pins.length; i++) {
          bounds.extend({ lat: payload.pins[i].lat, lng: payload.pins[i].lon });
        }
        for (var j = 0; j < payload.segments.length; j++) {
          var seg = payload.segments[j];
          for (var k = 0; k < seg.waypoints.length; k++) {
            bounds.extend({ lat: seg.waypoints[k][0], lng: seg.waypoints[k][1] });
          }
        }
        state.gMap.fitBounds(bounds, 44);
      }

      window.__activateOfflineFallback = function() {
        state.googleReady = false;
        var gCanvas = document.getElementById("google-map-canvas");
        var oCanvas = document.getElementById("offline-map-canvas");
        if (gCanvas) gCanvas.style.display = "none";
        if (oCanvas) oCanvas.style.display = "block";
        renderOfflineCanvas();
      };

      window.__initGoogleMap = function() {
        if (!window.google || !window.google.maps) {
          window.__activateOfflineFallback();
          return;
        }
        var gCanvas = document.getElementById("google-map-canvas");
        var oCanvas = document.getElementById("offline-map-canvas");
        if (gCanvas) gCanvas.style.display = "block";
        if (oCanvas) oCanvas.style.display = "none";

        state.gMap = new window.google.maps.Map(gCanvas, {
          center: { lat: payload.center.lat, lng: payload.center.lon },
          zoom: payload.zoomHint,
          mapTypeId: payload.layer.mapTypeId,
          disableDefaultUI: true,
          zoomControl: false,
          mapTypeControl: false,
          streetViewControl: false,
          fullscreenControl: false
        });
        if (payload.layer.enableTraffic && window.google.maps.TrafficLayer) {
          state.trafficLayer = new window.google.maps.TrafficLayer();
          state.trafficLayer.setMap(state.gMap);
        }
        state.googleReady = true;
        fitGoogleBounds();
        renderGoogleOverlays();
      };

      function selectPin(pinId, notifyHost, shouldPan) {
        var matched = findPinById(pinId);
        state.selectedPinId = matched ? matched.pinId : pinId;
        if (state.googleReady && state.gMap) {
          renderGoogleOverlays();
          if (matched && shouldPan) {
            state.gMap.panTo({ lat: matched.lat, lng: matched.lon });
          }
        } else {
          renderOfflineCanvas();
        }
        if (matched && notifyHost) {
          postToHost({
            type: "PIN_SELECTED",
            pinId: matched.pinId,
            slotId: matched.slotId
          });
        }
      }

      function handleCommand(cmd) {
        if (!cmd || typeof cmd.type !== "string") return;
        if (cmd.type === "SELECT_PIN" && typeof cmd.pinId === "string") {
          selectPin(cmd.pinId, false, true);
        } else if (cmd.type === "ZOOM_IN") {
          if (state.googleReady && state.gMap) {
            state.gMap.setZoom((state.gMap.getZoom() || payload.zoomHint) + 1);
          } else {
            state.zoomFactor = Math.min(3.5, state.zoomFactor * 1.25);
            renderOfflineCanvas();
          }
        } else if (cmd.type === "ZOOM_OUT") {
          if (state.googleReady && state.gMap) {
            state.gMap.setZoom(Math.max(3, (state.gMap.getZoom() || payload.zoomHint) - 1));
          } else {
            state.zoomFactor = Math.max(0.6, state.zoomFactor / 1.25);
            renderOfflineCanvas();
          }
        } else if (cmd.type === "FIT_BOUNDS") {
          if (state.googleReady && state.gMap) {
            fitGoogleBounds();
          } else {
            state.zoomFactor = 1;
            state.panX = 0;
            state.panY = 0;
            renderOfflineCanvas();
          }
        }
      }

      window.__mapBridge = handleCommand;
      window.addEventListener("message", function(event) {
        try {
          var parsed = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
          handleCommand(parsed);
        } catch (_err) {
          // Ignore malformed postMessage payloads
        }
      });

      window.addEventListener("resize", function() {
        if (state.googleReady && state.gMap && window.google && window.google.maps) {
          window.google.maps.event.trigger(state.gMap, "resize");
          fitGoogleBounds();
        } else {
          renderOfflineCanvas();
        }
      });

      renderOfflineCanvas();
    })();
  </script>
</body>
</html>`;
}

/**
 * Use the keyless Leaflet renderer unless a Google Maps client key is configured.
 */
export function buildTripMapHtml(
  model: MapViewModel,
  selectedPinId: string | null,
  activeLayer: MapLayerFilter,
  googleMapsApiKey?: string
): string {
  return googleMapsApiKey?.trim()
    ? buildGoogleMapHtml(model, selectedPinId, activeLayer, googleMapsApiKey)
    : buildOsmMapHtml(model, selectedPinId, activeLayer);
}
