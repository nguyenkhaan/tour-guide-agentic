import type { MapLayerFilter, MapViewModel } from "../models/mapViewModel";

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
  fromLat: number;
  fromLon: number;
  toLat: number;
  toLon: number;
  summaryLabelVi: string;
  isUnverified: boolean;
}

interface TileLayerConfig {
  id: string;
  template: string;
  fallbackTemplate: string;
  canvasBg: string;
  tileFilter: string;
}

function resolveTileLayerConfig(activeLayer: MapLayerFilter): TileLayerConfig {
  switch (activeLayer) {
    case "satellite":
    case "terrain":
      return {
        id: "satellite",
        template: "https://tile.opentopomap.org/{z}/{x}/{y}.png",
        fallbackTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        canvasBg: "#D7E4D8",
        tileFilter: "contrast(1.04) saturate(1.1)"
      };
    case "traffic":
    case "osm_detail":
      return {
        id: "traffic",
        template: "https://tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
        fallbackTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        canvasBg: "#F2EFE9",
        tileFilter: "contrast(1.06) saturate(1.15)"
      };
    case "standard":
    default:
      return {
        id: "standard",
        template: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        fallbackTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        canvasBg: "#E6EFF9",
        tileFilter: "none"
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
 * Generates a self-contained Web Mercator OpenStreetMap Slippy-Tile + SVG interactive map HTML document.
 * Driven strictly by the normalized MapViewModel boundary (never raw backend payloads or secrets).
 */
export function buildOsmMapHtml(
  model: MapViewModel,
  selectedPinId: string | null,
  activeLayer: MapLayerFilter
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
    serializedSegments.push({
      segmentId: seg.segmentId,
      fromOrder: seg.fromOrder,
      toOrder: seg.toOrder,
      fromLat: fromPin.lat,
      fromLon: fromPin.lon,
      toLat: toPin.lat,
      toLon: toPin.lon,
      summaryLabelVi: seg.summaryLabelVi,
      isUnverified: Boolean(seg.isUnverified)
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

  const layerConfig = resolveTileLayerConfig(activeLayer);
  const attributionText = `${model.attribution.tiles} · ${model.attribution.routing}`;

  const payload = {
    destinationNameVi: model.destinationNameVi,
    activeDayNumber: model.activeDayNumber,
    bounds: safeBounds,
    center: { lat: centerLat, lon: centerLon },
    zoomHint,
    selectedPinId: selectedPinId ?? null,
    layer: layerConfig,
    pins: verifiedPins,
    segments: serializedSegments
  };

  const serializedPayload = serializeForInlineScript(payload);

  return `<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>${escapeHtmlText(model.destinationNameVi)} — OpenStreetMap</title>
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
      overflow: hidden;
      cursor: grab;
      touch-action: none;
      background:
        linear-gradient(to right, rgba(68, 88, 197, 0.06) 1px, transparent 1px) 0 0 / 48px 48px,
        linear-gradient(to bottom, rgba(68, 88, 197, 0.06) 1px, transparent 1px) 0 0 / 48px 48px,
        ${layerConfig.canvasBg};
    }
    #map-root.is-dragging { cursor: grabbing; }
    #tile-layer, #route-svg, #pin-layer {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
    }
    #tile-layer {
      pointer-events: none;
      filter: ${layerConfig.tileFilter};
    }
    .osm-tile {
      position: absolute;
      border: 0;
      display: block;
      opacity: 0.96;
      pointer-events: none;
    }
    #route-svg {
      pointer-events: none;
      z-index: 4;
    }
    .seg-halo {
      fill: none;
      stroke: rgba(255, 255, 255, 0.9);
      stroke-width: 6;
      stroke-linecap: round;
    }
    .seg-line {
      fill: none;
      stroke: #3F52B4;
      stroke-width: 3.5;
      stroke-linecap: round;
    }
    .seg-line.is-unverified {
      stroke: #D97706;
      stroke-dasharray: 6, 6;
    }
    #pin-layer {
      z-index: 8;
      pointer-events: none;
    }
    .pin-btn {
      position: absolute;
      transform: translate(-50%, -50%);
      pointer-events: auto;
      border: 0;
      background: transparent;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 2px;
      cursor: pointer;
      padding: 4px;
      min-width: 44px;
      min-height: 44px;
      justify-content: center;
      z-index: 9;
    }
    .pin-btn.is-selected {
      z-index: 11;
    }
    .pin-dot {
      width: 28px;
      height: 28px;
      border-radius: 999px;
      background: #3F52B4;
      border: 2.5px solid #FFFFFF;
      color: #FFFFFF;
      font-size: 12px;
      font-weight: 800;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 3px 8px rgba(17, 21, 39, 0.3);
      transition: transform 0.16s ease, background-color 0.16s ease;
    }
    .pin-dot.is-error {
      background: #DC2626;
    }
    .pin-dot.is-selected {
      background: #B22459;
      transform: scale(1.16);
      box-shadow: 0 0 0 4px rgba(178, 36, 89, 0.24), 0 4px 12px rgba(17, 21, 39, 0.35);
    }
    .pin-label {
      max-width: 104px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      background: rgba(255, 255, 255, 0.95);
      color: #171B30;
      font-size: 10px;
      font-weight: 700;
      padding: 2px 6px;
      border-radius: 999px;
      border: 1px solid #D9DDEC;
      box-shadow: 0 1px 3px rgba(0,0,0,0.12);
    }
    .pin-btn.is-selected .pin-label {
      background: #B22459;
      color: #FFFFFF;
      border-color: #B22459;
    }
    .seg-pill {
      position: absolute;
      transform: translate(-50%, -50%);
      background: rgba(255, 255, 255, 0.95);
      border: 1px solid #D9DDEC;
      border-radius: 999px;
      padding: 2px 7px;
      font-size: 9px;
      font-weight: 700;
      color: #374151;
      pointer-events: none;
      white-space: nowrap;
      box-shadow: 0 1px 3px rgba(0,0,0,0.1);
      z-index: 6;
    }
    .seg-pill.is-unverified {
      color: #92400E;
      border-color: #FCD34D;
      background: #FEF3C7;
    }
    #empty-banner {
      position: absolute;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
      background: rgba(255,255,255,0.92);
      border: 1px solid #D9DDEC;
      border-radius: 12px;
      padding: 10px 14px;
      font-size: 12px;
      font-weight: 600;
      color: #4B5563;
      z-index: 9;
      display: none;
    }
    #attribution-pill {
      position: absolute;
      right: 8px;
      bottom: 6px;
      z-index: 12;
      background: rgba(255, 255, 255, 0.88);
      color: #4B5563;
      font-size: 9px;
      font-weight: 600;
      padding: 2px 6px;
      border-radius: 6px;
      border: 1px solid rgba(209, 213, 219, 0.8);
      pointer-events: none;
    }
  </style>
</head>
<body>
  <div id="map-root" role="region" aria-label="Bản đồ tương tác OpenStreetMap">
    <div id="tile-layer"></div>
    <svg id="route-svg" xmlns="http://www.w3.org/2000/svg"></svg>
    <div id="pin-layer"></div>
    <div id="empty-banner">Chưa có điểm có toạ độ xác minh</div>
    <div id="attribution-pill">${escapeHtmlText(attributionText)}</div>
  </div>
  <script>
    (function() {
      var TILE_SIZE = 256;
      var payload = ${serializedPayload};
      var state = {
        centerLat: payload.center.lat,
        centerLon: payload.center.lon,
        zoom: payload.zoomHint,
        selectedPinId: payload.selectedPinId,
        layer: payload.layer
      };

      var root = document.getElementById("map-root");
      var tileLayer = document.getElementById("tile-layer");
      var routeSvg = document.getElementById("route-svg");
      var pinLayer = document.getElementById("pin-layer");
      var emptyBanner = document.getElementById("empty-banner");

      function clampLat(lat) {
        return Math.max(-85.0511, Math.min(85.0511, lat));
      }

      function lonToWorldX(lon, zoom) {
        return ((lon + 180) / 360) * Math.pow(2, zoom) * TILE_SIZE;
      }

      function latToWorldY(lat, zoom) {
        var rad = (clampLat(lat) * Math.PI) / 180;
        var merc = Math.log(Math.tan(Math.PI / 4 + rad / 2));
        return ((1 - merc / Math.PI) / 2) * Math.pow(2, zoom) * TILE_SIZE;
      }

      function worldXToLon(wx, zoom) {
        return (wx / (Math.pow(2, zoom) * TILE_SIZE)) * 360 - 180;
      }

      function worldYToLat(wy, zoom) {
        var n = Math.PI - (2 * Math.PI * wy) / (Math.pow(2, zoom) * TILE_SIZE);
        return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
      }

      function getViewportSize() {
        var w = root.clientWidth || window.innerWidth || 360;
        var h = root.clientHeight || window.innerHeight || 232;
        return { width: Math.max(120, w), height: Math.max(120, h) };
      }

      function getSafePadding(vp) {
        return {
          top: Math.min(56, Math.max(52, Math.floor(vp.height * 0.24))),
          bottom: Math.min(58, Math.max(52, Math.floor(vp.height * 0.24))),
          left: Math.min(62, Math.max(52, Math.floor(vp.width * 0.18))),
          right: Math.min(84, Math.max(72, Math.floor(vp.width * 0.25)))
        };
      }

      function computePinBounds() {
        if (payload.pins.length === 0) {
          return payload.bounds;
        }
        var minLat = payload.pins[0].lat;
        var maxLat = payload.pins[0].lat;
        var minLon = payload.pins[0].lon;
        var maxLon = payload.pins[0].lon;
        for (var i = 1; i < payload.pins.length; i++) {
          var p = payload.pins[i];
          if (p.lat < minLat) minLat = p.lat;
          if (p.lat > maxLat) maxLat = p.lat;
          if (p.lon < minLon) minLon = p.lon;
          if (p.lon > maxLon) maxLon = p.lon;
        }
        return { north: maxLat, south: minLat, east: maxLon, west: minLon };
      }

      function fitBounds() {
        var vp = getViewportSize();
        var pad = getSafePadding(vp);
        var availW = Math.max(40, vp.width - pad.left - pad.right);
        var availH = Math.max(40, vp.height - pad.top - pad.bottom);
        var b = computePinBounds();

        var zoom = 13.5;
        if (payload.pins.length === 1) {
          zoom = 14;
        } else {
          var wx1 = lonToWorldX(b.west, 0);
          var wx2 = lonToWorldX(b.east, 0);
          var wy1 = latToWorldY(b.north, 0);
          var wy2 = latToWorldY(b.south, 0);
          var spanX0 = Math.max(Math.abs(wx2 - wx1), 0.00001);
          var spanY0 = Math.max(Math.abs(wy2 - wy1), 0.00001);
          var zoomX = Math.log(availW / spanX0) / Math.LN2;
          var zoomY = Math.log(availH / spanY0) / Math.LN2;
          zoom = Math.max(8, Math.min(16, Math.min(zoomX, zoomY)));
        }

        state.zoom = zoom;
        var midWorldX = (lonToWorldX(b.west, zoom) + lonToWorldX(b.east, zoom)) / 2;
        var midWorldY = (latToWorldY(b.north, zoom) + latToWorldY(b.south, zoom)) / 2;
        var targetScreenX = pad.left + availW / 2;
        var targetScreenY = pad.top + availH / 2;
        var centerWorldX = midWorldX + (vp.width / 2 - targetScreenX);
        var centerWorldY = midWorldY + (vp.height / 2 - targetScreenY);

        state.centerLon = worldXToLon(centerWorldX, zoom);
        state.centerLat = clampLat(worldYToLat(centerWorldY, zoom));
        renderMap();
      }

      function projectPoint(lat, lon, vp, centerWorldX, centerWorldY) {
        var wx = lonToWorldX(lon, state.zoom);
        var wy = latToWorldY(lat, state.zoom);
        return {
          x: vp.width / 2 + (wx - centerWorldX),
          y: vp.height / 2 + (wy - centerWorldY)
        };
      }

      function postToHost(messageObj) {
        var serialized = JSON.stringify(messageObj);
        if (window.ReactNativeWebView != null && typeof window.ReactNativeWebView.postMessage === "function") {
          window.ReactNativeWebView.postMessage(serialized);
        }
        if (window.parent != null && window.parent !== window && typeof window.parent.postMessage === "function") {
          window.parent.postMessage(serialized, "*");
        }
      }

      function buildTileUrl(template, z, x, y) {
        return template
          .replace("{z}", String(z))
          .replace("{x}", String(x))
          .replace("{y}", String(y));
      }

      function renderTiles(vp, centerWorldX, centerWorldY) {
        tileLayer.textContent = "";
        var tileZoom = Math.max(1, Math.min(18, Math.floor(state.zoom)));
        var tileScale = Math.pow(2, state.zoom - tileZoom);
        var scaledTileSize = TILE_SIZE * tileScale;
        var maxTile = Math.pow(2, tileZoom);
        var topLeftX = centerWorldX - vp.width / 2;
        var topLeftY = centerWorldY - vp.height / 2;
        var startTileX = Math.floor(topLeftX / scaledTileSize);
        var endTileX = Math.floor((topLeftX + vp.width) / scaledTileSize);
        var startTileY = Math.floor(topLeftY / scaledTileSize);
        var endTileY = Math.floor((topLeftY + vp.height) / scaledTileSize);

        for (var ty = startTileY; ty <= endTileY; ty++) {
          if (ty < 0 || ty >= maxTile) continue;
          for (var tx = startTileX; tx <= endTileX; tx++) {
            var wrappedX = ((tx % maxTile) + maxTile) % maxTile;
            var img = document.createElement("img");
            img.className = "osm-tile";
            img.alt = "";
            img.draggable = false;
            img.style.width = Math.ceil(scaledTileSize) + 1 + "px";
            img.style.height = Math.ceil(scaledTileSize) + 1 + "px";
            img.style.left = Math.round(tx * scaledTileSize - topLeftX) + "px";
            img.style.top = Math.round(ty * scaledTileSize - topLeftY) + "px";
            img.src = buildTileUrl(state.layer.template, tileZoom, wrappedX, ty);
            img.onerror = (function(tileEl, tz, twx, tty) {
              return function() {
                if (!tileEl.dataset.fallbackApplied && state.layer.fallbackTemplate !== state.layer.template) {
                  tileEl.dataset.fallbackApplied = "1";
                  tileEl.src = buildTileUrl(state.layer.fallbackTemplate, tz, twx, tty);
                } else {
                  tileEl.style.display = "none";
                }
              };
            })(img, tileZoom, wrappedX, ty);
            tileLayer.appendChild(img);
          }
        }
      }

      function rectsOverlap(a, b) {
        return !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom);
      }

      function isBoxClear(box, obstacles, vp) {
        if (box.left < 6 || box.top < 6 || box.right > vp.width - 6 || box.bottom > vp.height - 24) {
          return false;
        }
        for (var i = 0; i < obstacles.length; i++) {
          if (rectsOverlap(box, obstacles[i])) {
            return false;
          }
        }
        return true;
      }

      function renderMap() {
        var vp = getViewportSize();
        var centerWorldX = lonToWorldX(state.centerLon, state.zoom);
        var centerWorldY = latToWorldY(state.centerLat, state.zoom);

        renderTiles(vp, centerWorldX, centerWorldY);

        routeSvg.setAttribute("viewBox", "0 0 " + vp.width + " " + vp.height);
        routeSvg.textContent = "";
        pinLayer.textContent = "";

        if (payload.pins.length === 0) {
          emptyBanner.style.display = "block";
        } else {
          emptyBanner.style.display = "none";
        }

        var obstacles = [
          { left: vp.width - 60, right: vp.width, top: 4, bottom: 204 },
          { left: vp.width - 260, right: vp.width, top: vp.height - 26, bottom: vp.height }
        ];

        var projectedPins = [];
        for (var j = 0; j < payload.pins.length; j++) {
          var pin = payload.pins[j];
          var pt = projectPoint(pin.lat, pin.lon, vp, centerWorldX, centerWorldY);
          projectedPins.push({ pin: pin, pt: pt });
          obstacles.push({
            left: pt.x - 56,
            right: pt.x + 56,
            top: pt.y - 28,
            bottom: pt.y + 32
          });
        }

        for (var i = 0; i < payload.segments.length; i++) {
          var seg = payload.segments[i];
          var p1 = projectPoint(seg.fromLat, seg.fromLon, vp, centerWorldX, centerWorldY);
          var p2 = projectPoint(seg.toLat, seg.toLon, vp, centerWorldX, centerWorldY);

          var halo = document.createElementNS("http://www.w3.org/2000/svg", "line");
          halo.setAttribute("x1", String(Math.round(p1.x)));
          halo.setAttribute("y1", String(Math.round(p1.y)));
          halo.setAttribute("x2", String(Math.round(p2.x)));
          halo.setAttribute("y2", String(Math.round(p2.y)));
          halo.setAttribute("class", "seg-halo");
          routeSvg.appendChild(halo);

          var line = document.createElementNS("http://www.w3.org/2000/svg", "line");
          line.setAttribute("x1", String(Math.round(p1.x)));
          line.setAttribute("y1", String(Math.round(p1.y)));
          line.setAttribute("x2", String(Math.round(p2.x)));
          line.setAttribute("y2", String(Math.round(p2.y)));
          line.setAttribute("class", seg.isUnverified ? "seg-line is-unverified" : "seg-line");
          if (seg.isUnverified) {
            line.setAttribute("stroke-dasharray", "6,6");
          }
          routeSvg.appendChild(line);

          var dx = p2.x - p1.x;
          var dy = p2.y - p1.y;
          var segLen = Math.sqrt(dx * dx + dy * dy);
          if (segLen >= 42) {
            var pillW = Math.min(136, Math.max(60, seg.summaryLabelVi.length * 5.8 + 16));
            var pillH = 20;
            var nx = -dy / segLen;
            var ny = dx / segLen;
            var tValues = [0.5, 0.36, 0.64];
            var offsets = [0, 18, -18, 28, -28, 38, -38];
            var placedPos = null;

            for (var ti = 0; ti < tValues.length && !placedPos; ti++) {
              var t = tValues[ti];
              var bx = p1.x + dx * t;
              var by = p1.y + dy * t;
              for (var oi = 0; oi < offsets.length; oi++) {
                var off = offsets[oi];
                var cx = bx + nx * off;
                var cy = by + ny * off;
                var box = {
                  left: cx - pillW / 2,
                  right: cx + pillW / 2,
                  top: cy - pillH / 2,
                  bottom: cy + pillH / 2
                };
                if (isBoxClear(box, obstacles, vp)) {
                  placedPos = { cx: cx, cy: cy, box: box };
                  obstacles.push(box);
                  break;
                }
              }
            }

            if (placedPos) {
              var pill = document.createElement("div");
              pill.className = seg.isUnverified ? "seg-pill is-unverified" : "seg-pill";
              pill.style.left = Math.round(placedPos.cx) + "px";
              pill.style.top = Math.round(placedPos.cy) + "px";
              pill.textContent = seg.summaryLabelVi;
              pinLayer.appendChild(pill);
            }
          }
        }

        for (var k = 0; k < projectedPins.length; k++) {
          var item = projectedPins[k];
          var pinItem = item.pin;
          var pinPt = item.pt;
          var isSelected = state.selectedPinId === pinItem.pinId;

          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = isSelected ? "pin-btn is-selected" : "pin-btn";
          btn.style.left = Math.round(pinPt.x) + "px";
          btn.style.top = Math.round(pinPt.y) + "px";
          btn.setAttribute("aria-label", "Điểm #" + pinItem.orderNumber + ": " + pinItem.titleVi);
          btn.setAttribute("data-pin-id", pinItem.pinId);

          var dot = document.createElement("span");
          dot.className = "pin-dot" + (isSelected ? " is-selected" : "") + (pinItem.hasErrorViolation ? " is-error" : "");
          dot.textContent = String(pinItem.orderNumber);

          var label = document.createElement("span");
          label.className = "pin-label";
          label.textContent = pinItem.titleVi;

          btn.appendChild(dot);
          btn.appendChild(label);

          btn.addEventListener("click", (function(selectedPin) {
            return function(ev) {
              ev.stopPropagation();
              state.selectedPinId = selectedPin.pinId;
              renderMap();
              postToHost({
                type: "PIN_SELECTED",
                pinId: selectedPin.pinId,
                slotId: selectedPin.slotId
              });
            };
          })(pinItem));

          pinLayer.appendChild(btn);
        }
      }

      function handleCommand(cmd) {
        if (!cmd || typeof cmd.type !== "string") return;
        if (cmd.type === "SELECT_PIN" && typeof cmd.pinId === "string") {
          state.selectedPinId = cmd.pinId;
          var vp = getViewportSize();
          var pad = getSafePadding(vp);
          var centerWorldX = lonToWorldX(state.centerLon, state.zoom);
          var centerWorldY = latToWorldY(state.centerLat, state.zoom);
          for (var i = 0; i < payload.pins.length; i++) {
            if (payload.pins[i].pinId === cmd.pinId) {
              var pt = projectPoint(payload.pins[i].lat, payload.pins[i].lon, vp, centerWorldX, centerWorldY);
              if (pt.x < pad.left || pt.x > vp.width - pad.right || pt.y < pad.top || pt.y > vp.height - pad.bottom) {
                state.centerLat = payload.pins[i].lat;
                state.centerLon = payload.pins[i].lon;
              }
              break;
            }
          }
          renderMap();
        } else if (cmd.type === "ZOOM_IN") {
          state.zoom = Math.min(18, state.zoom + 1);
          renderMap();
        } else if (cmd.type === "ZOOM_OUT") {
          state.zoom = Math.max(5, state.zoom - 1);
          renderMap();
        } else if (cmd.type === "FIT_BOUNDS") {
          fitBounds();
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

      // Drag to pan
      var dragging = false;
      var dragStartX = 0;
      var dragStartY = 0;
      var startWorldX = 0;
      var startWorldY = 0;

      root.addEventListener("pointerdown", function(e) {
        if (e.target && e.target.closest && e.target.closest(".pin-btn")) return;
        dragging = true;
        dragStartX = e.clientX;
        dragStartY = e.clientY;
        startWorldX = lonToWorldX(state.centerLon, state.zoom);
        startWorldY = latToWorldY(state.centerLat, state.zoom);
        root.classList.add("is-dragging");
      });

      window.addEventListener("pointermove", function(e) {
        if (!dragging) return;
        var dx = e.clientX - dragStartX;
        var dy = e.clientY - dragStartY;
        state.centerLon = worldXToLon(startWorldX - dx, state.zoom);
        state.centerLat = clampLat(worldYToLat(startWorldY - dy, state.zoom));
        renderMap();
      });

      window.addEventListener("pointerup", function() {
        if (!dragging) return;
        dragging = false;
        root.classList.remove("is-dragging");
      });

      window.addEventListener("resize", fitBounds);
      fitBounds();
    })();
  </script>
</body>
</html>`;
}
