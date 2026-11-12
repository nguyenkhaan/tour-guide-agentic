import type {
  DestinationId,
  ItineraryBundleContract,
  PoiMetadata
} from "./itineraryContracts";
import { formatVnd, getCategoryLabelVi } from "./itineraryContracts";

export interface MapPinViewModel {
  pinId: string;
  slotId: string;
  poiId: string;
  orderNumber: number;
  titleVi: string;
  titleEn: string;
  categoryLabelVi: string;
  timeWindow: string;
  coordinates: { lat: number; lon: number };
  normalizedPosition: { xPercent: number; yPercent: number };
  distanceFromPrevKm: number | null;
  travelMinutesFromPrev: number;
  isRouteUnverified: boolean;
  costLabelVi: string;
  isCostUnverified: boolean;
  openingHoursLabelVi: string;
  isHoursUnverified: boolean;
  sourceLabelVi: string;
  verifiedAtLabelVi: string;
  hasErrorViolation: boolean;
  hasWarningViolation: boolean;
}

export interface MapRouteSegmentViewModel {
  segmentId: string;
  fromOrder: number;
  toOrder: number;
  fromPos: { xPercent: number; yPercent: number };
  toPos: { xPercent: number; yPercent: number };
  distanceLabelVi: string;
  durationLabelVi: string;
  isUnverified: boolean;
}

export interface MapViewModel {
  destinationId: DestinationId;
  destinationNameVi: string;
  activeDayNumber: number;
  activeDateLabel: string;
  availableDays: Array<{ dayNumber: number; dateLabel: string }>;
  bounds: { north: number; south: number; east: number; west: number };
  pins: MapPinViewModel[];
  segments: MapRouteSegmentViewModel[];
  attribution: {
    tiles: string;
    routing: string;
  };
}

const DESTINATION_NAMES: Record<DestinationId, string> = {
  "da-lat": "Đà Lạt",
  "nha-trang": "Nha Trang"
};

const DESTINATION_DEFAULT_BOUNDS: Record<
  DestinationId,
  { north: number; south: number; east: number; west: number }
> = {
  "da-lat": { north: 12.1, south: 11.65, east: 108.55, west: 108.2 },
  "nha-trang": { north: 12.65, south: 12.0, east: 109.35, west: 109.1 }
};

export function buildMapViewModel(
  itinerary: ItineraryBundleContract,
  poiCatalog: Record<string, PoiMetadata>,
  activeDayNumber: number
): MapViewModel {
  const dayPlan =
    itinerary.days.find((d) => d.day_number === activeDayNumber) ||
    itinerary.days[0];

  const destinationId = itinerary.destination_id;
  const destinationNameVi =
    DESTINATION_NAMES[destinationId] || itinerary.destination_id;

  const availableDays = itinerary.days.map((d) => ({
    dayNumber: d.day_number,
    dateLabel: `Ngày ${d.day_number} (${formatDateShort(d.date)})`
  }));

  if (!dayPlan || dayPlan.slots.length === 0) {
    return {
      destinationId,
      destinationNameVi,
      activeDayNumber,
      activeDateLabel: dayPlan ? formatDateShort(dayPlan.date) : "",
      availableDays,
      bounds: DESTINATION_DEFAULT_BOUNDS[destinationId],
      pins: [],
      segments: [],
      attribution: {
        tiles: "© OpenStreetMap contributors",
        routing: "Định tuyến: openrouteservice"
      }
    };
  }

  // Gather coordinates for all slots in the day
  const slotsWithPoi = dayPlan.slots.map((slot, index) => {
    const poi = poiCatalog[slot.poi_id];
    const lat = poi?.lat ?? 11.94;
    const lon = poi?.lon ?? 108.43;
    return { slot, poi, lat, lon, orderNumber: index + 1 };
  });

  // Calculate bounding box with padding
  const lats = slotsWithPoi.map((s) => s.lat);
  const lons = slotsWithPoi.map((s) => s.lon);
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

  // Add 10% margin on bounds
  const latSpan = maxLat - minLat;
  const lonSpan = maxLon - minLon;
  const bounds = {
    north: maxLat + latSpan * 0.05,
    south: minLat - latSpan * 0.05,
    east: maxLon + lonSpan * 0.05,
    west: minLon - lonSpan * 0.05
  };

  const effectiveLatSpan = bounds.north - bounds.south;
  const effectiveLonSpan = bounds.east - bounds.west;

  // Build pins
  const pins: MapPinViewModel[] = slotsWithPoi.map(
    ({ slot, poi, lat, lon, orderNumber }) => {
      // Screen coordinates: north (high lat) is at yPercent ~ 12%, south (low lat) is at ~ 88%
      const normX = (lon - bounds.west) / effectiveLonSpan;
      const normY = (bounds.north - lat) / effectiveLatSpan;

      const xPercent = Math.round((12 + normX * 76) * 10) / 10;
      const yPercent = Math.round((12 + normY * 76) * 10) / 10;

      const slotViolations = itinerary.violations.filter(
        (v) => v.slot_ref === slot.slot_id
      );
      const hasErrorViolation = slotViolations.some((v) => v.severity === "error");
      const hasWarningViolation = slotViolations.some(
        (v) => v.severity === "warning"
      );

      const isRouteUnverified =
        slot.route_status === "unverified" ||
        itinerary.routing_notice.status === "unavailable";

      const isCostUnverified =
        slot.price_status === "unverified" || slot.cost_vnd === null;

      const isHoursUnverified =
        slot.opening_hours_status === "unverified" ||
        slot.opening_hours === null;

      const distanceFromPrevKm =
        slot.walking_distance_m_from_prev !== null
          ? Math.round((slot.walking_distance_m_from_prev / 1000) * 10) / 10
          : null;

      return {
        pinId: `pin-${slot.slot_id}`,
        slotId: slot.slot_id,
        poiId: slot.poi_id,
        orderNumber,
        titleVi: poi?.name_vi || slot.poi_id,
        titleEn: poi?.name_en || "",
        categoryLabelVi: getCategoryLabelVi(poi?.category || "sightseeing"),
        timeWindow: `${slot.start_time} - ${slot.end_time}`,
        coordinates: { lat, lon },
        normalizedPosition: { xPercent, yPercent },
        distanceFromPrevKm,
        travelMinutesFromPrev: slot.travel_minutes_from_prev,
        isRouteUnverified,
        costLabelVi: formatVnd(slot.cost_vnd),
        isCostUnverified,
        openingHoursLabelVi: slot.opening_hours || "Chưa xác minh",
        isHoursUnverified,
        sourceLabelVi: poi?.source_url || slot.cost_source || "data/destinations",
        verifiedAtLabelVi: poi?.verified_at || "01/11/2026",
        hasErrorViolation,
        hasWarningViolation
      };
    }
  );

  // Build route segments connecting pins
  const segments: MapRouteSegmentViewModel[] = [];
  for (let i = 0; i < pins.length - 1; i++) {
    const fromPin = pins[i];
    const toPin = pins[i + 1];
    const toSlot = dayPlan.slots[i + 1];

    const isUnverified =
      toSlot.route_status === "unverified" ||
      itinerary.routing_notice.status === "unavailable";

    const distLabel =
      toPin.distanceFromPrevKm !== null
        ? `${toPin.distanceFromPrevKm} km`
        : "Chưa xác minh km";
    const durLabel = `${toPin.travelMinutesFromPrev} phút`;

    segments.push({
      segmentId: `segment-${fromPin.orderNumber}-${toPin.orderNumber}`,
      fromOrder: fromPin.orderNumber,
      toOrder: toPin.orderNumber,
      fromPos: fromPin.normalizedPosition,
      toPos: toPin.normalizedPosition,
      distanceLabelVi: distLabel,
      durationLabelVi: durLabel,
      isUnverified
    });
  }

  return {
    destinationId,
    destinationNameVi,
    activeDayNumber: dayPlan.day_number,
    activeDateLabel: `Ngày ${dayPlan.day_number} (${formatDateShort(dayPlan.date)})`,
    availableDays,
    bounds,
    pins,
    segments,
    attribution: {
      tiles: "© OpenStreetMap contributors",
      routing: "Định tuyến: openrouteservice"
    }
  };
}

function formatDateShort(isoDate: string): string {
  if (!isoDate) return "";
  const parts = isoDate.split("-");
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}`;
  }
  return isoDate;
}
