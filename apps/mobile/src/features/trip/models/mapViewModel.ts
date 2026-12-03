import {
  getDestinationBounds,
  getGeographyHint,
  lookupCatalogPoi,
  type GeographyHint
} from "../data/poiCatalog";
import type {
  DayPlanContract,
  DayPlanDTO,
  ItineraryBundleContract,
  ItineraryResponse,
  PoiDisplayInfo,
  SlotContract,
  SlotDTO,
  Violation,
  ViolationContract
} from "./itineraryContracts";
import {
  formatVnd,
  getCategoryLabelVi,
  isPoiImageVerified,
  UNVERIFIED_TRAVEL_LABEL_VI
} from "./itineraryContracts";

export type MapLayerFilter = "standard" | "satellite" | "traffic" | "terrain" | "osm_detail" | string;

export interface MapPinViewModel {
  pinId: string;
  slotId: string;
  poiId: string;
  orderNumber: number;
  titleVi: string;
  titleEn: string;
  category: string;
  categoryLabelVi: string;
  timeWindow: string;
  coordinates: { lat: number; lon: number } | null;
  hasVerifiedCoordinates: boolean;
  normalizedPosition: { xPercent: number; yPercent: number };
  distanceFromPrevKm: number | null;
  travelMinutesFromPrev: number | null;
  /** Per-leg summary shown to users; never contains a fabricated 0. */
  legSummaryVi: string;
  isRouteUnverified: boolean;
  costLabelVi: string;
  isCostUnverified: boolean;
  openingHoursLabelVi: string;
  isHoursUnverified: boolean;
  sourceLabelVi: string;
  licenseLabelVi?: string;
  verifiedAtLabelVi: string;
  hasErrorViolation: boolean;
  hasWarningViolation: boolean;
  restrictionNoticeVi: string | null;
  imageUrl?: string | null;
}

export interface MapRouteSegmentViewModel {
  segmentId: string;
  fromOrder: number;
  toOrder: number;
  fromPos: { xPercent: number; yPercent: number };
  toPos: { xPercent: number; yPercent: number };
  waypoints: Array<{ lat: number; lon: number }>;
  hasRoadGeometry: boolean;
  distanceLabelVi: string;
  durationLabelVi: string;
  summaryLabelVi: string;
  isUnverified: boolean;
}

export interface HydratedRouteLeg {
  waypoints: Array<{ lat: number; lon: number }>;
  distanceMeters?: number | null;
  durationMinutes?: number | null;
  source?: string | null;
  calculatedAt?: string | null;
}

export type RoutePathsOverride = Record<
  string,
  Array<{ lat: number; lon: number }> | HydratedRouteLeg
>;

export interface UnverifiedStopViewModel {
  slotId: string;
  poiId: string;
  orderNumber: number;
  titleVi: string;
  reason: string;
}

export interface MapRestrictedAreaViewModel {
  areaId: string;
  name: string;
  warningLevel: string | null;
  warningDescription: string | null;
  geometryType: "circle" | "polygon";
  center: { lat: number; lon: number } | null;
  radiusMeters: number | null;
  polygon: Array<{ lat: number; lon: number }> | null;
  effectiveUntil: string | null;
}

export interface MapViewModel {
  destinationId: string;
  destinationNameVi: string;
  geographyHint: GeographyHint;
  activeDayNumber: number;
  activeDateLabel: string;
  availableDays: Array<{ dayNumber: number; dateLabel: string }>;
  bounds: { north: number; south: number; east: number; west: number };
  center: { lat: number; lon: number };
  zoomHint: number;
  activeLayer: MapLayerFilter;
  pins: MapPinViewModel[];
  segments: MapRouteSegmentViewModel[];
  unverifiedStops: UnverifiedStopViewModel[];
  restrictedAreas?: MapRestrictedAreaViewModel[];
  attribution: {
    tiles: string;
    routing: string;
  };
}

const DESTINATION_NAMES: Record<string, string> = {
  "da-lat": "Đà Lạt",
  "nha-trang": "Nha Trang"
};

export type MapInputItinerary = ItineraryResponse | ItineraryBundleContract;
type AnyDayPlan = DayPlanDTO | DayPlanContract;
type AnySlot = SlotDTO | SlotContract;
type AnyViolation = Violation | ViolationContract;

export function buildMapViewModel(
  itineraryInput: MapInputItinerary,
  arg2?: number | Record<string, PoiDisplayInfo>,
  arg3?: number | MapLayerFilter,
  arg4?: Record<string, PoiDisplayInfo> | MapLayerFilter,
  arg5?: Record<string, PoiDisplayInfo>,
  routePathsOverride?: RoutePathsOverride,
  restrictedAreas?: MapRestrictedAreaViewModel[]
): MapViewModel {
  // Support both:
  // 1) (itinerary, selectedDayNumber, activeLayer?, poiCatalogOverride?, _unused?, routePathsOverride?)
  // 2) (bundle, poiCatalog, activeDayNumber?, activeLayer?, poiCatalogOverride?, routePathsOverride?)
  let activeDayNumber = 1;
  let activeLayer: MapLayerFilter = "standard";
  let legacyCatalog: Record<string, PoiDisplayInfo> | undefined;
  let poiCatalogOverride: Record<string, PoiDisplayInfo> | undefined;

  if (typeof arg2 === "number") {
    activeDayNumber = arg2;
    if (typeof arg3 === "string") {
      activeLayer = arg3;
    }
    if (arg4 && typeof arg4 === "object") {
      poiCatalogOverride = arg4;
    } else if (arg5 && typeof arg5 === "object") {
      poiCatalogOverride = arg5;
    }
  } else if (arg2 && typeof arg2 === "object") {
    legacyCatalog = arg2;
    if (typeof arg3 === "number") {
      activeDayNumber = arg3;
    }
    if (typeof arg4 === "string") {
      activeLayer = arg4;
    }
    if (arg5 && typeof arg5 === "object") {
      poiCatalogOverride = arg5;
    }
  }

  const isBundle = (
    input: MapInputItinerary
  ): input is ItineraryBundleContract => {
    return "days" in input && Array.isArray(input.days);
  };

  const isInputBundle = isBundle(itineraryInput);

  // Extract destinationId
  const destinationId: string = isInputBundle
    ? itineraryInput.destination_id
    : itineraryInput.itinerary?.destination_id || "da-lat";
  const destinationNameVi =
    DESTINATION_NAMES[destinationId] || destinationId;
  const geographyHint = getGeographyHint(destinationId);

  // Extract days list
  const days: AnyDayPlan[] = isInputBundle
    ? itineraryInput.days
    : itineraryInput.itinerary?.days || [];

  const availableDays = days.map((d: AnyDayPlan) => ({
    dayNumber: d.day_number,
    dateLabel: `Ngày ${d.day_number} (${formatDateShort(d.date)})`
  }));

  const dayPlan: AnyDayPlan | undefined =
    days.find((d: AnyDayPlan) => d.day_number === activeDayNumber) ||
    days[0];

  const defaultBounds = getDestinationBounds(destinationId) || {
    north: 12.1,
    south: 11.65,
    east: 108.55,
    west: 108.2
  };

  if (!dayPlan || !dayPlan.slots || dayPlan.slots.length === 0) {
    const emptyViewport = computeCenterAndZoom(defaultBounds);
    return {
      destinationId,
      destinationNameVi,
      geographyHint,
      activeDayNumber,
      activeDateLabel: dayPlan ? formatDateShort(dayPlan.date) : "",
      availableDays,
      bounds: defaultBounds,
      center: emptyViewport.center,
      zoomHint: emptyViewport.zoomHint,
      activeLayer,
      pins: [],
      segments: [],
      unverifiedStops: [],
      attribution: {
        tiles: "",
        routing: ""
      }
    };
  }

  // Extract violations
  const violations: AnyViolation[] = isInputBundle
    ? itineraryInput.violations
    : itineraryInput.validation?.violations || [];

  const routingNoticeStatus = isInputBundle
    ? itineraryInput.routing_notice.status
    : ((itineraryInput.validation?.summary?.unverified_walking_legs ?? 0) > 0
      ? "unavailable"
      : "ok");

  // Inspect each slot and check coordinates
  const unverifiedStops: UnverifiedStopViewModel[] = [];
  type SlotItem = {
    slot: AnySlot;
    poi: PoiDisplayInfo;
    orderNumber: number;
    hasVerifiedCoordinates: boolean;
    lat: number;
    lon: number;
  };

  const processedSlots: SlotItem[] = [];

  dayPlan.slots.forEach((slot: AnySlot, index: number) => {
    const orderNumber = index + 1;
    const overridePoi = poiCatalogOverride?.[slot.poi_id];
    const catalogPoi = lookupCatalogPoi(destinationId, slot.poi_id);
    const poi: PoiDisplayInfo | null =
      overridePoi || catalogPoi || (legacyCatalog ? legacyCatalog[slot.poi_id] : null);

    const slotTitle =
      "poi_name" in slot && typeof slot.poi_name === "string"
        ? slot.poi_name
        : slot.poi_id;
    const titleVi = poi?.name_vi || slotTitle;

    if (!poi || poi.lat == null || poi.lon == null) {
      unverifiedStops.push({
        slotId: slot.slot_id,
        poiId: slot.poi_id,
        orderNumber,
        titleVi,
        reason: "Vị trí chưa được xác minh trên bản đồ"
      });
      return;
    }

    processedSlots.push({
      slot,
      poi,
      orderNumber,
      hasVerifiedCoordinates: true,
      lat: poi.lat,
      lon: poi.lon
    });
  });

  // Calculate dynamic bounding box with margin
  let bounds = defaultBounds;
  if (processedSlots.length > 0) {
    const lats = processedSlots.map((s) => s.lat);
    const lons = processedSlots.map((s) => s.lon);
    let minLat = Math.min(...lats);
    let maxLat = Math.max(...lats);
    let minLon = Math.min(...lons);
    let maxLon = Math.max(...lons);

    const minSpan = 0.025;
    if (maxLat - minLat < minSpan) {
      const mid = (maxLat + minLat) / 2;
      minLat = mid - minSpan / 2;
      maxLat = mid + minSpan / 2;
    }
    if (maxLon - minLon < minSpan) {
      const mid = (maxLon + minLon) / 2;
      minLon = mid - minSpan / 2;
      maxLon = mid + minSpan / 2;
    }

    const latSpan = maxLat - minLat;
    const lonSpan = maxLon - minLon;
    bounds = {
      north: maxLat + latSpan * 0.05,
      south: minLat - latSpan * 0.05,
      east: maxLon + lonSpan * 0.05,
      west: minLon - lonSpan * 0.05
    };
  }

  const effectiveLatSpan = Math.max(bounds.north - bounds.south, 0.001);
  const effectiveLonSpan = Math.max(bounds.east - bounds.west, 0.001);

  // Build pins for verified stops
  const pins: MapPinViewModel[] = processedSlots.map(
    ({ slot, poi, orderNumber, lat, lon }, index) => {
      const normX = (lon - bounds.west) / effectiveLonSpan;
      const normY = (bounds.north - lat) / effectiveLatSpan;

      const xPercent = Math.max(0, Math.min(100, Math.round((12 + normX * 76) * 10) / 10));
      const yPercent = Math.max(0, Math.min(100, Math.round((12 + normY * 76) * 10) / 10));

      const slotViolations = violations.filter(
        (v: AnyViolation) => v.slot_ref === slot.slot_id
      );
      const hasErrorViolation = slotViolations.some(
        (v: AnyViolation) => v.severity === "error"
      );
      const hasWarningViolation = slotViolations.some(
        (v: AnyViolation) => v.severity === "warning"
      );
      const restrictionNoticeVi = slotViolations.some((v) => v.rule === "restricted_area_active")
        ? "Khu vực đang hạn chế"
        : slotViolations.some((v) => v.rule === "restricted_area_unknown")
          ? "Chưa rõ tình trạng khu vực"
          : null;

      const prevSlot = index > 0 ? processedSlots[index - 1].slot : null;
      const slotRouteMode = resolveRouteMode(slot);
      const hydratedFromPrev = prevSlot
        ? parseRoutePathOverride(
            routePathsOverride?.[`${prevSlot.poi_id}->${slot.poi_id}:${slotRouteMode}`] ??
              routePathsOverride?.[`${prevSlot.poi_id}->${slot.poi_id}`]
          )
        : null;
      const hasHydratedLeg = hydratedFromPrev !== null;

      const slotDistanceM =
        ("travel_distance_m_from_prev" in slot && slot.travel_distance_m_from_prev != null
          ? slot.travel_distance_m_from_prev
          : slot.walking_distance_m_from_prev) ?? null;
      const resolvedDistanceM = slotDistanceM ?? hydratedFromPrev?.distanceMeters ?? null;
      const distanceFromPrevKm =
        resolvedDistanceM !== null
          ? Math.round((resolvedDistanceM / 1000) * 10) / 10
          : null;

      const travelMinutes =
        slot.travel_minutes_from_prev ?? hydratedFromPrev?.durationMinutes ?? null;
      const isLegUnverified =
        travelMinutes === null ||
        (!hasHydratedLeg &&
          (("route_status" in slot && slot.route_status === "unverified") ||
            ("travel_status" in slot && slot.travel_status === "unverified")));
      const isRouteUnverified =
        isLegUnverified || (!hasHydratedLeg && routingNoticeStatus === "unavailable");

      const costVnd = slot.cost_vnd ?? null;
      const isCostUnverified =
        slot.price_status === "unverified" || costVnd === null;

      const isHoursUnverified =
        slot.opening_hours_status === "unverified" ||
        slot.opening_hours === null;

      const legSummaryVi = isLegUnverified
        ? UNVERIFIED_TRAVEL_LABEL_VI
        : distanceFromPrevKm !== null
          ? `${distanceFromPrevKm} km (${travelMinutes} phút)`
          : `${travelMinutes} phút (Chưa xác minh km)`;

      const slotTitle =
        "poi_name" in slot && typeof slot.poi_name === "string"
          ? slot.poi_name
          : slot.poi_id;

      return {
        pinId: `pin-${slot.slot_id}`,
        slotId: slot.slot_id,
        poiId: slot.poi_id,
        orderNumber,
        titleVi: poi.name_vi || slotTitle,
        titleEn: poi.name_en || "",
        category: poi.category || "sightseeing",
        categoryLabelVi: getCategoryLabelVi(poi.category || "sightseeing"),
        timeWindow: `${formatTimeWindow(slot.start_time, slot.end_time)}`,
        coordinates: { lat, lon },
        hasVerifiedCoordinates: true,
        normalizedPosition: { xPercent, yPercent },
        distanceFromPrevKm,
        travelMinutesFromPrev: travelMinutes,
        legSummaryVi,
        isRouteUnverified,
        costLabelVi: isCostUnverified ? "Chưa xác minh giá" : formatVnd(costVnd),
        isCostUnverified,
        openingHoursLabelVi: isHoursUnverified
          ? "Giờ mở cửa chưa xác minh"
          : slot.opening_hours || poi.opening_hours || "Chưa xác minh",
        isHoursUnverified,
        sourceLabelVi: poi.source_url || slot.cost_source || "data/destinations",
        licenseLabelVi: poi.license || "CC BY-SA 4.0",
        verifiedAtLabelVi: poi.verified_at || "Chưa xác minh",
        hasErrorViolation,
        hasWarningViolation,
        restrictionNoticeVi,
        imageUrl: isPoiImageVerified(poi) ? poi.imageUrl : null
      };
    }
  );

  // Connect adjacent verified pins with route segments
  const segments: MapRouteSegmentViewModel[] = [];
  for (let i = 0; i < pins.length - 1; i++) {
    const fromPin = pins[i];
    const toPin = pins[i + 1];
    const fromSlot = processedSlots[i].slot;
    const toSlot = processedSlots[i + 1].slot;

    const segmentMode = resolveRouteMode(toSlot);
    const routeKeyWithMode = `${fromSlot.poi_id}->${toSlot.poi_id}:${segmentMode}`;
    const routeKey = `${fromSlot.poi_id}->${toSlot.poi_id}`;
    const hydrated = parseRoutePathOverride(
      routePathsOverride?.[routeKeyWithMode] ?? routePathsOverride?.[routeKey]
    );
    const verifiedWaypoints = hydrated?.waypoints ?? [];
    const hasRoadGeometry = verifiedWaypoints.length >= 2;
    const hasHydratedMetrics =
      hydrated !== null &&
      (hasRoadGeometry ||
        hydrated.distanceMeters !== null ||
        hydrated.durationMinutes !== null);

    const toSlotDistanceM =
      ("travel_distance_m_from_prev" in toSlot && toSlot.travel_distance_m_from_prev != null
        ? toSlot.travel_distance_m_from_prev
        : toSlot.walking_distance_m_from_prev) ?? null;
    const resolvedDistanceM = toSlotDistanceM ?? hydrated?.distanceMeters ?? null;
    const resolvedDistanceKm =
      resolvedDistanceM !== null
        ? Math.round((resolvedDistanceM / 1000) * 10) / 10
        : toPin.distanceFromPrevKm;
    const resolvedTravelMinutes =
      toSlot.travel_minutes_from_prev ?? hydrated?.durationMinutes ?? toPin.travelMinutesFromPrev;

    const isUnverified =
      !hasHydratedMetrics &&
      (("route_status" in toSlot && toSlot.route_status === "unverified") ||
        ("travel_status" in toSlot && toSlot.travel_status === "unverified") ||
        toSlot.travel_minutes_from_prev === null ||
        routingNoticeStatus === "unavailable");

    const isLegUnknown = resolvedTravelMinutes === null;
    const distLabel = isLegUnknown
      ? UNVERIFIED_TRAVEL_LABEL_VI
      : resolvedDistanceKm !== null
        ? `${resolvedDistanceKm} km`
        : "Chưa xác minh km";
    const durLabel = isLegUnknown
      ? UNVERIFIED_TRAVEL_LABEL_VI
      : `${resolvedTravelMinutes} phút`;

    segments.push({
      segmentId: `segment-${fromPin.orderNumber}-${toPin.orderNumber}`,
      fromOrder: fromPin.orderNumber,
      toOrder: toPin.orderNumber,
      fromPos: fromPin.normalizedPosition,
      toPos: toPin.normalizedPosition,
      waypoints: hasRoadGeometry ? verifiedWaypoints : [],
      hasRoadGeometry,
      distanceLabelVi: distLabel,
      durationLabelVi: durLabel,
      summaryLabelVi: isLegUnknown ? UNVERIFIED_TRAVEL_LABEL_VI : `${distLabel} • ${durLabel}`,
      isUnverified
    });
  }

  const viewport = computeCenterAndZoom(bounds);

  return {
    destinationId,
    destinationNameVi,
    geographyHint,
    activeDayNumber: dayPlan.day_number,
    activeDateLabel: `Ngày ${dayPlan.day_number} (${formatDateShort(dayPlan.date)})`,
    availableDays,
    bounds,
    center: viewport.center,
    zoomHint: viewport.zoomHint,
    activeLayer,
    pins,
    segments,
    unverifiedStops,
    restrictedAreas: restrictedAreas ?? [],
    attribution: {
      tiles: "",
      routing: [...new Set(Object.values(routePathsOverride ?? {})
        .filter((leg): leg is HydratedRouteLeg => !Array.isArray(leg))
        .map((leg) => leg.source)
        .filter((source): source is string => Boolean(source)))].join(" · ")
    }
  };
}

function resolveRouteMode(slot: SlotDTO | SlotContract): "walking" | "driving" {
  if (!("travel_mode" in slot)) return "walking";
  return slot.travel_mode === "driving-car" ||
    slot.travel_mode === "car" ||
    slot.travel_mode === "motorcycle"
    ? "driving"
    : "walking";
}

function parseRoutePathOverride(
  entry: Array<{ lat: number; lon: number }> | HydratedRouteLeg | undefined
): {
  waypoints: Array<{ lat: number; lon: number }>;
  distanceMeters: number | null;
  durationMinutes: number | null;
} | null {
  if (!entry) return null;
  const rawPoints = Array.isArray(entry) ? entry : entry.waypoints;
  const waypoints = Array.isArray(rawPoints)
    ? rawPoints
        .filter(
          (pt) =>
            pt != null &&
            typeof pt.lat === "number" &&
            typeof pt.lon === "number" &&
            Number.isFinite(pt.lat) &&
            Number.isFinite(pt.lon)
        )
        .map((pt) => ({ lat: pt.lat, lon: pt.lon }))
    : [];
  const distanceMeters =
    !Array.isArray(entry) &&
    typeof entry.distanceMeters === "number" &&
    Number.isFinite(entry.distanceMeters)
      ? entry.distanceMeters
      : null;
  const durationMinutes =
    !Array.isArray(entry) &&
    typeof entry.durationMinutes === "number" &&
    Number.isFinite(entry.durationMinutes)
      ? entry.durationMinutes
      : null;
  if (waypoints.length < 2 && distanceMeters === null && durationMinutes === null) {
    return null;
  }
  return { waypoints, distanceMeters, durationMinutes };
}

function computeCenterAndZoom(bounds: {
  north: number;
  south: number;
  east: number;
  west: number;
}): { center: { lat: number; lon: number }; zoomHint: number } {
  const center = {
    lat: Math.round(((bounds.north + bounds.south) / 2) * 100000) / 100000,
    lon: Math.round(((bounds.east + bounds.west) / 2) * 100000) / 100000
  };
  const latSpan = Math.max(bounds.north - bounds.south, 0.005);
  const lonSpan = Math.max(bounds.east - bounds.west, 0.005);
  const maxSpan = Math.max(latSpan, lonSpan);
  const rawZoom = Math.floor(Math.log2(360 / maxSpan)) - 1;
  const zoomHint = Math.max(10, Math.min(16, Number.isFinite(rawZoom) ? rawZoom : 13));
  return { center, zoomHint };
}

function formatDateShort(isoDate: string): string {
  if (!isoDate) return "";
  const parts = isoDate.split("-");
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}`;
  }
  return isoDate;
}

function formatTimeWindow(startTime: string, endTime: string): string {
  const s = startTime?.slice(0, 5) || startTime || "";
  const e = endTime?.slice(0, 5) || endTime || "";
  return `${s} - ${e}`;
}
