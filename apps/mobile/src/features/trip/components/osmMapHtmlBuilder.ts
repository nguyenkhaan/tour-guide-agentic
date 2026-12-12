import type { MapLayerFilter, MapViewModel } from "../models/mapViewModel";
import { CARTO_MAPS_API_KEY } from "../../../config/environment";
import { LEAFLET_CSS, LEAFLET_JS } from "./vendor/leafletAsset";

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

interface TileLayerConfig {
  id: string;
  template: string;
  fallbackTemplate: string;
  canvasBg: string;
  tileFilter: string;
  attributionHtml: string;
}

const OSM_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>';

function resolveTileLayerConfig(activeLayer: MapLayerFilter, cartoKey: string): TileLayerConfig {
  switch (activeLayer) {
    case "satellite":
    case "terrain":
      return {
        id: "satellite",
        template:
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        fallbackTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        canvasBg: "#1E293B",
        tileFilter: "contrast(1.04) saturate(1.08)",
        attributionHtml: '<a href="https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer" target="_blank" rel="noopener noreferrer">Esri World Imagery &amp; contributors</a> · ' + OSM_ATTRIBUTION
      };
    case "osm_detail":
      return {
        id: "osm_detail",
        template: "https://tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
        fallbackTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        canvasBg: "#F2EFE9",
        tileFilter: "contrast(1.06) saturate(1.15)",
        attributionHtml: OSM_ATTRIBUTION + ' · <a href="https://www.hotosm.org/" target="_blank" rel="noopener noreferrer">HOT</a>, tiles OpenStreetMap France'
      };
    case "standard":
    default:
      return {
        id: "standard",
        template: cartoKey ? `https://basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png?key=${encodeURIComponent(cartoKey)}` : "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        fallbackTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        canvasBg: "#E6EFF9",
        tileFilter: "none",
        attributionHtml: cartoKey ? OSM_ATTRIBUTION + ' · &copy; <a href="https://carto.com/attribution/" target="_blank" rel="noopener noreferrer">CARTO</a>' : OSM_ATTRIBUTION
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
 * Generates a self-contained Leaflet 1.9.4 interactive OpenStreetMap navigation document.
 * Driven strictly by the normalized MapViewModel boundary (never raw backend payloads or secrets).
 */
export function buildOsmMapHtml(
  model: MapViewModel,
  selectedPinId: string | null,
  activeLayer: MapLayerFilter,
  cartoKey = CARTO_MAPS_API_KEY.trim()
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

  const layerConfig = resolveTileLayerConfig(activeLayer, cartoKey);
  const routingAttribution = model.attribution.routing
    ? ` · ${escapeHtmlText(model.attribution.routing).replace(/openrouteservice/g, '<a href="https://openrouteservice.org/" target="_blank" rel="noopener noreferrer">openrouteservice</a>')}`
    : "";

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

  return `<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>${escapeHtmlText(model.destinationNameVi)} — OpenStreetMap</title>
  <style>${LEAFLET_CSS}</style>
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
    .leaflet-container {
      width: 100%;
      height: 100%;
      background: ${layerConfig.canvasBg};
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    .leaflet-tile-pane {
      filter: ${layerConfig.tileFilter};
    }
    .pin-marker-icon {
      background: transparent;
      border: 0;
    }
    .pin-btn {
      position: relative;
      width: 120px;
      height: 58px;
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
      border: 1.5px solid #1E293B;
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
      background: #2563EB;
      border-color: #2563EB;
      transform: scale(1.08);
      box-shadow: 0 0 0 4px rgba(47, 107, 69, 0.22), 0 5px 14px rgba(22, 32, 27, 0.25);
    }
    .pin-teardrop.is-selected .pin-num { color: #FFFFFF; }
    .pin-num {
      transform: none;
      color: #1E293B;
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
    .seg-pill-icon {
      background: transparent;
      border: 0;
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
      transform: translate(-50%, -50%);
      cursor: pointer;
    }
    .seg-pill.is-unverified {
      color: #92400E;
      border-color: #FCD34D;
      background: #FEF3C7;
    }
    .seg-chevron-icon {
      background: transparent;
      border: 0;
      pointer-events: none;
    }
    #map-attribution a { color: #374151; }
    #tile-error {
      display: none;
      position: absolute;
      top: 8px;
      left: 8px;
      right: 64px;
      z-index: 700;
      background: #FFFBEB;
      color: #92400E;
      border: 1px solid #FCD34D;
      border-radius: 8px;
      padding: 6px 8px;
      font-size: 11px;
    }
    #retry-tiles {
      display: block;
      min-height: 44px;
      padding: 6px 10px;
      border: 0;
      background: transparent;
      color: #1D4ED8;
      font-weight: 700;
    }
    .seg-chevron {
      width: 14px;
      height: 14px;
      display: flex;
      align-items: center;
      justify-content: center;
      filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.35));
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
    #map-attribution {
      position: absolute;
      right: 8px;
      bottom: 6px;
      z-index: 650;
      background: rgba(255, 255, 255, 0.9);
      color: #4B5563;
      font-size: 9px;
      font-weight: 600;
      padding: 2px 6px;
      border-radius: 6px;
      border: 1px solid rgba(209, 213, 219, 0.85);
      max-width: calc(100% - 16px);
    }
  </style>
</head>
<body>
  <div id="map-root" role="region" aria-label="Bản đồ tương tác OpenStreetMap">
    <div id="empty-banner">Chưa có điểm có toạ độ xác minh</div>
    <div id="map-attribution">${layerConfig.attributionHtml}${routingAttribution}</div>
    <div id="tile-error" role="status">Không kết nối được máy chủ bản đồ. Kiểm tra Internet hoặc DNS.
      <button id="retry-tiles" type="button">Thử lại</button>
    </div>
  </div>
  <script>${LEAFLET_JS}</script>
  <script>
    (function() {
      var payload = ${serializedPayload};
      var state = {
        selectedPinId: payload.selectedPinId
      };

      var emptyBanner = document.getElementById("empty-banner");
      if (payload.pins.length === 0) {
        emptyBanner.style.display = "block";
      } else {
        emptyBanner.style.display = "none";
      }

      var map = L.map("map-root", {
        zoomControl: false,
        attributionControl: false,
        preferCanvas: false,
        tapTolerance: 18
      });

      function buildTileUrl(template, coords) {
        return template
          .replace("{z}", String(coords.z))
          .replace("{x}", String(coords.x))
          .replace("{y}", String(coords.y));
      }

      var tileLayer = L.tileLayer(payload.layer.template, {
        maxZoom: 19,
        referrerPolicy: "strict-origin-when-cross-origin"
      });
      var tileError = document.getElementById("tile-error");
      var retryTiles = document.getElementById("retry-tiles");
      var failedTiles = new Set();
      function updateTileError() {
        tileError.style.display = failedTiles.size > 0 ? "block" : "none";
      }
      L.DomEvent.disableClickPropagation(tileError);
      L.DomEvent.disableClickPropagation(document.getElementById("map-attribution"));
      tileLayer.on("tileerror", function(ev) {
        var tile = ev && ev.tile;
        if (!tile) return;
        failedTiles.add(tile);
        updateTileError();
        if (!tile.dataset.fallbackApplied && payload.layer.fallbackTemplate !== payload.layer.template && ev.coords) {
          tile.dataset.fallbackApplied = "1";
          tile.src = buildTileUrl(payload.layer.fallbackTemplate, ev.coords);
        }
      });
      tileLayer.on("tileload", function(ev) {
        failedTiles.delete(ev.tile);
        updateTileError();
      });
      tileLayer.on("tileunload", function(ev) {
        failedTiles.delete(ev.tile);
        updateTileError();
      });
      retryTiles.addEventListener("click", function() {
        failedTiles.clear();
        updateTileError();
        tileLayer.redraw();
      });
      tileLayer.addTo(map);

      var restrictionLayerGroup = L.layerGroup().addTo(map);
      var routeLayerGroup = L.layerGroup().addTo(map);
      var chevronLayerGroup = L.layerGroup().addTo(map);
      var pillLayerGroup = L.layerGroup().addTo(map);
      var pinLayerGroup = L.layerGroup().addTo(map);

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

      function computeFullBounds() {
        var points = [];
        for (var i = 0; i < payload.pins.length; i++) {
          points.push([payload.pins[i].lat, payload.pins[i].lon]);
        }
        for (var j = 0; j < payload.segments.length; j++) {
          var seg = payload.segments[j];
          if (!seg.isUnverified && seg.hasRoadGeometry && seg.waypoints.length >= 2) {
            for (var k = 0; k < seg.waypoints.length; k++) {
              points.push(seg.waypoints[k]);
            }
          }
        }
        if (points.length === 0) {
          return L.latLngBounds(
            [payload.bounds.south, payload.bounds.west],
            [payload.bounds.north, payload.bounds.east]
          );
        }
        return L.latLngBounds(points);
      }

      function fitAllBounds(animate) {
        var bounds = computeFullBounds();
        if (payload.pins.length === 1 && payload.segments.length === 0) {
          map.setView([payload.pins[0].lat, payload.pins[0].lon], 14, { animate: Boolean(animate) });
          return;
        }
        map.fitBounds(bounds, {
          paddingTopLeft: [44, 52],
          paddingBottomRight: [68, 52],
          maxZoom: 16,
          animate: Boolean(animate)
        });
      }

      function createPinIcon(pin, isSelected) {
        var btnCls = isSelected ? "pin-btn is-selected" : "pin-btn";
        var dropCls = "pin-teardrop" + (isSelected ? " is-selected" : "") + (pin.hasErrorViolation ? " is-error" : "");
        var html =
          '<button type="button" class="' + btnCls + '" data-pin-id="' + escapeText(pin.pinId) + '" aria-label="' + escapeText("Điểm #" + pin.orderNumber + ": " + pin.titleVi) + '">' +
            '<span class="' + dropCls + '"><span class="pin-num">' + String(pin.orderNumber) + '</span></span>' +
            '<span class="pin-label">' + escapeText(pin.titleVi) + '</span>' +
          '</button>';
        return L.divIcon({
          className: "pin-marker-icon",
          html: html,
          iconSize: [120, 58],
          iconAnchor: [60, 36]
        });
      }

      function rectsOverlap(a, b) {
        return !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom);
      }

      function midpointOnPolyline(pts) {
        if (!pts || pts.length === 0) return [0, 0];
        if (pts.length === 1) return pts[0];
        if (pts.length === 2) {
          return [(pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2];
        }
        var total = 0;
        var segLens = [];
        for (var i = 0; i < pts.length - 1; i++) {
          var dLat = pts[i + 1][0] - pts[i][0];
          var dLon = pts[i + 1][1] - pts[i][1];
          var len = Math.sqrt(dLat * dLat + dLon * dLon);
          segLens.push(len);
          total += len;
        }
        if (total <= 0) {
          return pts[Math.floor(pts.length / 2)];
        }
        var half = total / 2;
        var acc = 0;
        for (var j = 0; j < segLens.length; j++) {
          if (acc + segLens[j] >= half && segLens[j] > 0) {
            var ratio = (half - acc) / segLens[j];
            return [
              pts[j][0] + (pts[j + 1][0] - pts[j][0]) * ratio,
              pts[j][1] + (pts[j + 1][1] - pts[j][1]) * ratio
            ];
          }
          acc += segLens[j];
        }
        return pts[Math.floor(pts.length / 2)];
      }

      function renderRestrictedAreas() {
        restrictionLayerGroup.clearLayers();
        var areas = Array.isArray(payload.restrictedAreas) ? payload.restrictedAreas : [];
        for (var i = 0; i < areas.length; i++) {
          var area = areas[i];
          var popupHtml =
            '<div style="font-size:12px;line-height:1.4;max-width:220px;">' +
              '<div style="font-weight:800;color:#B91C1C;margin-bottom:2px;">Khu vực đang hạn chế</div>' +
              '<div style="font-weight:700;color:#0F172A;">' + escapeText(area.name) + '</div>' +
              (area.warningDescription
                ? '<div style="color:#475569;margin-top:3px;">' + escapeText(area.warningDescription) + '</div>'
                : "") +
            '</div>';
          var shapeOptions = {
            color: "#DC2626",
            weight: 2,
            dashArray: "6 4",
            fillColor: "#EF4444",
            fillOpacity: 0.18
          };
          var layer = null;
          if (area.geometryType === "circle" && area.center && area.radiusMeters > 0) {
            layer = L.circle([area.center.lat, area.center.lon], Object.assign({ radius: area.radiusMeters }, shapeOptions));
          } else if (area.geometryType === "polygon" && Array.isArray(area.polygon) && area.polygon.length >= 3) {
            layer = L.polygon(area.polygon, shapeOptions);
          }
          if (layer) {
            layer.bindPopup(popupHtml);
            layer.addTo(restrictionLayerGroup);
          }
        }
      }

      function renderRoutes() {
        routeLayerGroup.clearLayers();
        chevronLayerGroup.clearLayers();

        for (var i = 0; i < payload.segments.length; i++) {
          var seg = payload.segments[i];
          if (seg.isUnverified || !seg.hasRoadGeometry || !seg.waypoints || seg.waypoints.length < 2) {
            continue;
          }
          var points = seg.waypoints;

          var isHighlighted =
            state.selectedPinId != null &&
            (seg.fromPinId === state.selectedPinId || seg.toPinId === state.selectedPinId);

          L.polyline(points, {
            color: "#FFFFFF",
            weight: isHighlighted ? 9 : 7,
            opacity: 0.95,
            lineCap: "round",
            lineJoin: "round",
            interactive: false
          }).addTo(routeLayerGroup);

          var innerLine = L.polyline(points, {
            color: "#2563EB",
            weight: isHighlighted ? 4 : 3,
            opacity: 0.96,
            dashArray: "6 6",
            lineCap: "round",
            lineJoin: "round"
          });
          innerLine.on("click", (function(targetPinId) {
            return function() {
              selectPin(targetPinId, true, true);
            };
          })(seg.toPinId));
          innerLine.addTo(routeLayerGroup);

          if (points.length >= 2) {
            var midIdx = Math.max(0, Math.min(points.length - 2, Math.floor((points.length - 1) / 2)));
            var a = map.latLngToContainerPoint(points[midIdx]);
            var b = map.latLngToContainerPoint(points[midIdx + 1]);
            var angleDeg = Math.atan2(b.y - a.y, b.x - a.x) * (180 / Math.PI);
            var midPt = [
              (points[midIdx][0] + points[midIdx + 1][0]) / 2,
              (points[midIdx][1] + points[midIdx + 1][1]) / 2
            ];
            var arrowIcon = L.divIcon({
              className: "seg-chevron-icon",
              iconSize: [14, 14],
              iconAnchor: [7, 7],
              html:
                '<div class="seg-chevron" style="transform: rotate(' + Math.round(angleDeg) + 'deg);">' +
                  '<svg width="12" height="12" viewBox="0 0 12 12" xmlns="http://www.w3.org/2000/svg">' +
                    '<path d="M2 2 L10 6 L2 10 L4.5 6 Z" fill="#FFFFFF" stroke="#2563EB" stroke-width="1"/>' +
                  '</svg>' +
                '</div>'
            });
            L.marker(midPt, { icon: arrowIcon, interactive: false, zIndexOffset: 200 }).addTo(chevronLayerGroup);
          }
        }
      }

      function renderPills() {
        pillLayerGroup.clearLayers();
        var size = map.getSize();
        var obstacles = [
          { left: size.x - 64, right: size.x, top: 0, bottom: 210 },
          { left: size.x - 270, right: size.x, top: size.y - 30, bottom: size.y }
        ];

        for (var j = 0; j < payload.pins.length; j++) {
          var p = payload.pins[j];
          var pt = map.latLngToContainerPoint([p.lat, p.lon]);
          obstacles.push({
            left: pt.x - 56,
            right: pt.x + 56,
            top: pt.y - 36,
            bottom: pt.y + 24
          });
        }

        for (var i = 0; i < payload.segments.length; i++) {
          var seg = payload.segments[i];
          if (seg.isUnverified || !seg.hasRoadGeometry || !seg.waypoints || seg.waypoints.length < 2) {
            continue;
          }
          var p1 = map.latLngToContainerPoint([seg.fromLat, seg.fromLon]);
          var p2 = map.latLngToContainerPoint([seg.toLat, seg.toLon]);
          var distPx = Math.sqrt((p2.x - p1.x) * (p2.x - p1.x) + (p2.y - p1.y) * (p2.y - p1.y));
          if (distPx < 44) continue;

          var points = seg.waypoints;
          var midLatLng = midpointOnPolyline(points);
          var midPx = map.latLngToContainerPoint(midLatLng);
          var pillW = Math.min(148, Math.max(66, seg.summaryLabelVi.length * 5.8 + 18));
          var pillH = 22;
          var box = {
            left: midPx.x - pillW / 2,
            right: midPx.x + pillW / 2,
            top: midPx.y - pillH / 2,
            bottom: midPx.y + pillH / 2
          };

          var overlaps = false;
          for (var oi = 0; oi < obstacles.length; oi++) {
            if (rectsOverlap(box, obstacles[oi])) {
              overlaps = true;
              break;
            }
          }
          if (overlaps) continue;
          obstacles.push(box);

          var pillCls = seg.isUnverified ? "seg-pill is-unverified" : "seg-pill";
          var pillIcon = L.divIcon({
            className: "seg-pill-icon",
            iconSize: [0, 0],
            iconAnchor: [0, 0],
            html: '<div class="' + pillCls + '">' + escapeText(seg.summaryLabelVi) + '</div>'
          });
          var pillMarker = L.marker(midLatLng, { icon: pillIcon, zIndexOffset: 300 });
          pillMarker.on("click", (function(targetPinId) {
            return function() {
              selectPin(targetPinId, true, true);
            };
          })(seg.toPinId));
          pillMarker.addTo(pillLayerGroup);
        }
      }

      function renderPins() {
        pinLayerGroup.clearLayers();
        for (var i = 0; i < payload.pins.length; i++) {
          var pin = payload.pins[i];
          var isSelected = state.selectedPinId === pin.pinId;
          var marker = L.marker([pin.lat, pin.lon], {
            icon: createPinIcon(pin, isSelected),
            zIndexOffset: isSelected ? 1000 : 100
          });
          marker.on("click", (function(selectedPin) {
            return function() {
              selectPin(selectedPin.pinId, true, false);
            };
          })(pin));
          marker.addTo(pinLayerGroup);
        }
      }

      function selectPin(pinId, notifyHost, shouldPan) {
        state.selectedPinId = pinId;
        renderRoutes();
        renderPins();
        var targetPin = null;
        for (var i = 0; i < payload.pins.length; i++) {
          if (payload.pins[i].pinId === pinId) {
            targetPin = payload.pins[i];
            break;
          }
        }
        if (targetPin && shouldPan) {
          var pt = map.latLngToContainerPoint([targetPin.lat, targetPin.lon]);
          var sz = map.getSize();
          if (pt.x < 44 || pt.x > sz.x - 68 || pt.y < 52 || pt.y > sz.y - 52) {
            map.panTo([targetPin.lat, targetPin.lon], { animate: true, duration: 0.35 });
          }
        }
        if (targetPin && notifyHost) {
          postToHost({
            type: "PIN_SELECTED",
            pinId: targetPin.pinId,
            slotId: targetPin.slotId
          });
        }
      }

      function handleCommand(cmd) {
        if (!cmd || typeof cmd.type !== "string") return;
        if (cmd.type === "SELECT_PIN" && typeof cmd.pinId === "string") {
          selectPin(cmd.pinId, false, true);
        } else if (cmd.type === "ZOOM_IN") {
          map.zoomIn();
        } else if (cmd.type === "ZOOM_OUT") {
          map.zoomOut();
        } else if (cmd.type === "FIT_BOUNDS") {
          fitAllBounds(true);
        }
      }

      window.__mapBridge = handleCommand;
      window.addEventListener("message", function(event) {
        try {
          var parsed = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
          handleCommand(parsed);
        } catch (_err) {
          // Ignore malformed external postMessage payloads
        }
      });

      map.on("zoomend moveend", function() {
        renderRoutes();
        renderPills();
      });

      window.addEventListener("resize", function() {
        map.invalidateSize({ animate: false });
        fitAllBounds(false);
      });

      fitAllBounds(false);
      renderRestrictedAreas();
      renderRoutes();
      renderPins();
      renderPills();
    })();
  </script>
</body>
</html>`;
}
