import type { components } from "../../../api/generated/schema";
import type { DestinationPoiSummary } from "../../../api/client/tourGuideApi";
import type { CatalogPoi } from "../data/poiCatalog";

// Re-export generated OpenAPI backend types
export type ItineraryResponse = components["schemas"]["ItineraryResponse"];
export type ItineraryDTO = components["schemas"]["ItineraryDTO"];
export type DayPlanDTO = components["schemas"]["DayPlanDTO"];
export type DayWeatherDTO = components["schemas"]["DayWeatherDTO"];
export type SlotDTO = components["schemas"]["SlotDTO"];
export type Violation = components["schemas"]["Violation"];
export type ValidationResult = components["schemas"]["ValidationResult"];
export type ValidationSummary = components["schemas"]["ValidationSummary"];
export type TripResponse = components["schemas"]["TripResponse"];
export type DestinationSummary = components["schemas"]["DestinationSummary"];

export type DestinationId = "da-lat" | "nha-trang";
export type RuleSeverity = "error" | "warning";
export type ValidationStatus = "valid" | "invalid" | "warning";
export type VerificationStatus = "verified" | "unverified";
export type ToolAvailabilityStatus = "ok" | "cache_fallback" | "unavailable";

export type ProgressStage =
  | "gather_facts"
  | "draft_itinerary"
  | "enrich_slots"
  | "validate_draft"
  | "completed";

export type ProgressStatus = "running" | "completed" | "warning" | "failed";

export type ItineraryProgressEvent = {
  stage: ProgressStage;
  round: number;
  status: ProgressStatus;
  destination_id: string;
  message?: string | null;
};

export type ItineraryScenarioId =
  | "valid"
  | "violations"
  | "null_prices"
  | "route_unknown"
  | "weather_unavailable"
  | "max_rounds_exhausted";

export type SlotCategory =
  | "sightseeing"
  | "restaurant"
  | "accommodation"
  | "nature"
  | "culture"
  | "food"
  | "beach"
  | string;

export interface ViolationContract {
  rule: string;
  severity: RuleSeverity;
  slot_ref: string | null;
  message: string;
  suggestion: string | null;
}

export interface SlotContract {
  slot_role?: SlotDTO["slot_role"];
  slot_id: string;
  poi_id: string;
  poi_name?: string | null;
  destination_id: DestinationId;
  start_time: string; // "HH:MM"
  end_time: string; // "HH:MM"
  travel_minutes_from_prev: number | null;
  walking_distance_m_from_prev: number | null;
  travel_distance_m_from_prev?: number | null;
  travel_mode?: "car" | "motorcycle" | "walking";
  route_status?: VerificationStatus;
  route_source?: string | null;
  route_verified_at?: string | null;
  cost_vnd: number | null;
  cost_source: string | null;
  price_status: VerificationStatus;
  is_outdoor: boolean;
  opening_hours: string | null;
  opening_hours_status: VerificationStatus;
  note: string | null;
}

export interface WeatherDayInfo {
  status: ToolAvailabilityStatus;
  temp_c: number | null;
  condition_vi: string;
  humidity_pct: number | null;
  precipitation_mm_3h: number | null;
  source: string;
  verified_at: string | null;
  error_detail?: string | null;
  next_action_vi?: string | null;
}

export interface DayPlanContract {
  day_number: number;
  date: string; // "YYYY-MM-DD"
  theme_vi: string;
  weather: WeatherDayInfo;
  slots: SlotContract[];
}

export interface ValidationSummaryContract {
  total_cost_vnd: number;
  has_incomplete_budget: boolean;
  budget_limit_vnd: number | null;
  total_activity_minutes: Record<number, number>;
  total_walking_distance_m: Record<number, number>;
  unverified_walking_legs: number;
}

export interface RoutingNoticeContract {
  status: ToolAvailabilityStatus;
  source: string;
  verified_at: string | null;
  message_vi: string | null;
  next_action_vi: string | null;
}

export interface ItineraryBundleContract {
  trip_id: string;
  destination_id: DestinationId;
  title_vi: string;
  days: DayPlanContract[];
  validation_status: ValidationStatus;
  is_valid: boolean;
  planner_rounds_used: number;
  max_rounds_limit: number;
  max_rounds_exhausted: boolean;
  violations: ViolationContract[];
  summary: ValidationSummaryContract;
  routing_notice: RoutingNoticeContract;
}

export type PoiImageStatus = "verified" | "unverified" | "unavailable";

export interface PoiMetadata {
  poi_id: string;
  destination_id: DestinationId;
  name_vi: string;
  name_en: string;
  category: "sightseeing" | "restaurant" | "accommodation" | string;
  lat: number;
  lon: number;
  opening_hours: string | null;
  opening_hours_status: VerificationStatus;
  opening_hours_scope?: string | null;
  last_entry_time?: string | null;
  reception_hours?: string | null;
  check_in_time?: string | null;
  check_out_time?: string | null;
  ticket_price_vnd: number | null;
  price_status: VerificationStatus;
  avg_visit_minutes: number | null;
  visit_duration_range_minutes?: components["schemas"]["DestinationDurationRange"] | null;
  tags: string[];
  source_url: string | null;
  license: string | null;
  verified_at: string;
  ticket_prices?: components["schemas"]["DestinationTicketPriceRule"][];
  price_range_vnd?: components["schemas"]["DestinationPriceRange"] | null;
  ticket_price_range_vnd?: components["schemas"]["DestinationPriceRange"] | null;
  ticket_price_scope?: string | null;
  ticket_price_note?: string | null;
  access_status?: string | null;
  operating_rule_note?: string | null;
  mass_schedule?: components["schemas"]["DestinationMassSchedule"] | null;
  highlight_note?: string;
  best_time_to_visit?: string;
  imageUrl?: string | null;
  imageStatus?: PoiImageStatus;
  imageCaptionVi?: string | null;
  imageSourceUrl?: string | null;
  imageLicense?: string | null;
}

export type PoiDisplayInfo = PoiMetadata | CatalogPoi;

export function mergeDestinationPoiSummary(
  destinationId: DestinationId,
  item: DestinationPoiSummary,
  fallback: PoiDisplayInfo | null = null
): PoiMetadata {
  const primaryImage = item.primary_image ?? null;
  const imageStatus: PoiImageStatus = primaryImage?.image_status ?? "unavailable";
  const verifiedUrl =
    imageStatus === "verified" &&
    typeof primaryImage?.image_url === "string" &&
    primaryImage.image_url.trim().length > 0
      ? primaryImage.image_url.trim()
      : null;

  return {
    poi_id: item.poi_id,
    destination_id: toDestinationId(item.destination_id || destinationId),
    name_vi: item.name_vi || fallback?.name_vi || item.poi_id,
    name_en: item.name_en || fallback?.name_en || item.poi_id,
    category: item.category || fallback?.category || "sightseeing",
    lat: item.lat,
    lon: item.lon,
    opening_hours: item.opening_hours_status === "verified" ? item.opening_hours ?? null : null,
    opening_hours_status: item.opening_hours_status,
    opening_hours_scope: item.opening_hours_scope ?? null,
    last_entry_time: item.last_entry_time ?? null,
    reception_hours: item.reception_hours ?? null,
    check_in_time: item.check_in_time ?? null,
    check_out_time: item.check_out_time ?? null,
    ticket_price_vnd: item.price_status === "verified" ? item.ticket_price_vnd ?? null : null,
    price_status: item.price_status,
    ticket_prices: (item.ticket_prices ?? []).filter((price) => price.price_status === "verified"),
    price_range_vnd:
      item.price_range_vnd?.price_status === "verified" ? item.price_range_vnd : null,
    ticket_price_range_vnd:
      item.ticket_price_range_vnd?.price_status === "verified"
        ? item.ticket_price_range_vnd
        : null,
    ticket_price_scope: item.ticket_price_scope ?? null,
    ticket_price_note: item.ticket_price_note ?? null,
    avg_visit_minutes: item.avg_visit_minutes ?? fallback?.avg_visit_minutes ?? null,
    visit_duration_range_minutes: item.visit_duration_range_minutes ?? null,
    access_status: item.access_status ?? null,
    operating_rule_note: item.operating_rule_note ?? null,
    mass_schedule: item.mass_schedule ?? null,
    tags: item.tags ?? fallback?.tags ?? [],
    source_url: item.source_url ?? fallback?.source_url ?? null,
    license: item.license ?? fallback?.license ?? null,
    verified_at: item.verified_at || fallback?.verified_at || "",
    highlight_note: fallback?.highlight_note,
    best_time_to_visit: fallback?.best_time_to_visit,
    imageUrl: verifiedUrl,
    imageStatus,
    imageCaptionVi: primaryImage?.caption_vi ?? null,
    imageSourceUrl: primaryImage?.source_url ?? primaryImage?.attribution ?? null,
    imageLicense: primaryImage?.license ?? null
  };
}

export function formatTicketPriceRuleLabel(
  rule: components["schemas"]["DestinationTicketPriceRule"]
): string {
  const minH = rule.min_height_cm;
  const maxH = rule.max_height_cm_exclusive;
  if (minH != null && maxH != null) {
    return `${rule.label_vn} (${minH}–<${maxH} cm)`;
  }
  if (minH != null) {
    return `${rule.label_vn} (≥ ${minH} cm)`;
  }
  if (maxH != null) {
    return `${rule.label_vn} (< ${maxH} cm)`;
  }
  return rule.label_vn;
}

export function formatAccessStatusVi(accessStatus: string | null | undefined, language: "vi" | "en" = "vi"): string | null {
  const trimmed = accessStatus?.trim();
  if (!trimmed) return null;
  const en = language === "en";
  switch (trimmed.toLowerCase()) {
    case "open":
    case "available":
      return en ? "Open now" : "Đang mở cửa";
    case "closed":
    case "temporarily_closed":
    case "temporary_closed":
      return en ? "Temporarily closed" : "Tạm đóng cửa";
    case "seasonal":
      return en ? "Seasonal opening" : "Mở theo mùa";
    case "limited":
    case "restricted":
      return en ? "Restricted access" : "Hạn chế tiếp cận";
    case "free_access":
      return en ? "Free access" : "Vào tự do";
    default:
      return trimmed;
  }
}

export function formatVisitDurationVi(poi: PoiDisplayInfo, language: "vi" | "en" = "vi"): string | null {
  const unit = language === "en" ? "min" : "phút";
  const range =
    "visit_duration_range_minutes" in poi ? poi.visit_duration_range_minutes : null;
  if (range && typeof range.min === "number" && typeof range.max === "number") {
    return range.min === range.max
      ? `${range.min} ${unit}`
      : `${range.min}–${range.max} ${unit}`;
  }
  if (typeof poi.avg_visit_minutes === "number" && Number.isFinite(poi.avg_visit_minutes)) {
    return language === "en" ? `About ${poi.avg_visit_minutes} ${unit}` : `Khoảng ${poi.avg_visit_minutes} ${unit}`;
  }
  return null;
}

export function formatPoiPriceSummaryVi(poi: PoiDisplayInfo): string {
  const verifiedPrices = (poi.ticket_prices ?? []).filter(
    (price) => price.price_status === "verified"
  );
  const verifiedRange =
    poi.price_range_vnd?.price_status === "verified"
      ? poi.price_range_vnd
      : poi.ticket_price_range_vnd?.price_status === "verified"
        ? poi.ticket_price_range_vnd
        : null;
  const isPriceVerified =
    poi.price_status === "verified" &&
    (poi.ticket_price_vnd !== null || verifiedPrices.length > 0 || verifiedRange !== null);
  if (!isPriceVerified) {
    return "Chưa xác minh giá";
  }
  if (poi.ticket_price_vnd !== null) {
    return formatVnd(poi.ticket_price_vnd);
  }
  if (verifiedPrices.length > 0) {
    const first = verifiedPrices[0];
    return verifiedPrices.length === 1
      ? `${formatTicketPriceRuleLabel(first)}: ${formatVnd(first.price_vnd)}`
      : `${formatTicketPriceRuleLabel(first)}: ${formatVnd(first.price_vnd)} (+${verifiedPrices.length - 1} mức)`;
  }
  if (verifiedRange) {
    return `${formatVnd(verifiedRange.min)} – ${formatVnd(verifiedRange.max)}`;
  }
  return "Chưa xác minh giá";
}

export function isPoiImageVerified(
  poi?: PoiDisplayInfo | null
): poi is PoiDisplayInfo & { imageUrl: string; imageStatus: "verified" } {
  return Boolean(
    poi &&
      poi.imageStatus === "verified" &&
      typeof poi.imageUrl === "string" &&
      poi.imageUrl.trim().length > 0
  );
}

export function toDestinationId(id?: string | null): DestinationId {
  return id === "nha-trang" ? "nha-trang" : "da-lat";
}

export interface EnrichedSlotViewModel {
  slot: SlotDTO;
  catalogPoi: CatalogPoi | null;
  violations: Violation[];
  hasErrorViolation: boolean;
  hasWarningViolation: boolean;
  isPriceUnverified: boolean;
  isHoursUnverified: boolean;
  isRouteUnverified: boolean;
  costLabelVi: string;
  categoryLabelVi: string;
}

export function formatVnd(amount: number | null | undefined): string {
  if (amount === null || amount === undefined) {
    return "Chưa xác minh giá";
  }
  if (amount === 0) {
    return "Miễn phí (0 VNĐ)";
  }
  return `${amount.toLocaleString("vi-VN")} VNĐ`;
}

export const UNVERIFIED_TRAVEL_LABEL_VI = "Chưa xác minh di chuyển";
export const UNVERIFIED_LABEL_VI = "Chưa xác minh";

/**
 * Walking total for one day. Never turns missing/unverified data into a bare 0:
 * returns null when nothing is known, otherwise the known meters and whether
 * the figure is only a lower bound.
 */
export function resolveWalkingTotal(
  meters: number | null | undefined,
  unverifiedWalkingLegs: number
): { meters: number | null; isPartial: boolean } {
  const hasUnverified = unverifiedWalkingLegs > 0;
  if (meters === null || meters === undefined) {
    return { meters: null, isPartial: true };
  }
  if (hasUnverified && meters === 0) {
    return { meters: null, isPartial: true };
  }
  return { meters, isPartial: hasUnverified };
}

export function formatWalkingKmLabel(
  meters: number | null | undefined,
  unverifiedWalkingLegs: number
): string {
  const walking = resolveWalkingTotal(meters, unverifiedWalkingLegs);
  if (walking.meters === null) return UNVERIFIED_LABEL_VI;
  const km = Math.round((walking.meters / 1000) * 10) / 10;
  return walking.isPartial ? `≥ ${km} km` : `${km} km`;
}

export function formatWalkingMetersLabel(
  meters: number | null | undefined,
  unverifiedWalkingLegs: number
): string {
  const walking = resolveWalkingTotal(meters, unverifiedWalkingLegs);
  if (walking.meters === null) return `Đi bộ: ${UNVERIFIED_LABEL_VI}`;
  return walking.isPartial
    ? `Đi bộ: ≥ ${walking.meters} m (chưa đủ dữ liệu)`
    : `Đi bộ: ${walking.meters} m`;
}

/** Aggregate known cost; "free" is only claimed for a verified complete budget. */
export function formatKnownTotalVnd(totalKnownCostVnd: number, hasIncompleteBudget: boolean): string {
  if (!hasIncompleteBudget) return formatVnd(totalKnownCostVnd);
  if (totalKnownCostVnd === 0) return "Chưa có khoản nào được xác minh";
  return `${totalKnownCostVnd.toLocaleString("vi-VN")} VNĐ (chưa đầy đủ)`;
}

export function formatKnownTotalShort(totalKnownCostVnd: number, hasIncompleteBudget: boolean): string {
  if (hasIncompleteBudget && totalKnownCostVnd === 0) return "Chưa rõ";
  const short = `${Math.round(totalKnownCostVnd / 1000)}k`;
  return hasIncompleteBudget ? `≥ ${short}` : short;
}

export function formatTravelMinutes(minutes: number | null | undefined): string | null {
  return minutes === null || minutes === undefined ? null : `${minutes} phút`;
}

const TAG_HIGHLIGHT_PREFIX = "Điểm nổi bật theo gợi ý AI: đặc trưng ";
const UNCONFIRMED_OPEN_LICENSE_VI = "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai.";

/**
 * Catalog highlight notes built from tags ("Điểm nổi bật theo gợi ý AI: đặc trưng a, b.") are shown
 * as "Đặc trưng: a, b." / "Features: a, b." — the card title already says they are AI highlights.
 * Hand-written notes are returned unchanged.
 */
export function formatPoiHighlightNote(note: string | null | undefined, language: "vi" | "en" = "vi"): string | null {
  if (!note) return null;
  if (!note.startsWith(TAG_HIGHLIGHT_PREFIX)) return note;
  return `${language === "en" ? "Features" : "Đặc trưng"}: ${note.slice(TAG_HIGHLIGHT_PREFIX.length)}`;
}

/** Translates the catalog's fixed "no open license confirmed" note; other license values are returned as-is. */
export function formatPoiLicense(license: string | null | undefined, language: "vi" | "en" = "vi"): string | null {
  if (!license) return null;
  if (language === "en" && license === UNCONFIRMED_OPEN_LICENSE_VI) {
    return "No open license confirmed; used only to cross-check public facts.";
  }
  return license;
}

export function getCategoryLabelVi(category: string, language: "vi" | "en" = "vi"): string {
  const en = language === "en";
  switch (category) {
    case "sightseeing":
      return en ? "Sightseeing" : "Tham quan";
    case "restaurant":
    case "food":
      return en ? "Food" : "Ẩm thực";
    case "accommodation":
      return en ? "Stay" : "Lưu trú";
    case "nature":
      return en ? "Nature" : "Cảnh quan";
    case "culture":
      return en ? "Culture" : "Văn hóa";
    case "beach":
      return en ? "Beach" : "Bãi biển";
    default:
      return en ? "Place" : "Điểm đến";
  }
}

export function tripResponseToItineraryResponse(trip: TripResponse): ItineraryResponse | null {
  if (!trip.itinerary || !trip.validation) {
    return null;
  }
  const dailyWeather: Record<string, DayWeatherDTO> = {};
  for (const day of trip.itinerary.days ?? []) {
    if (day.weather && day.date) {
      dailyWeather[day.date] = day.weather;
    }
  }
  const resolvedStatus: ItineraryResponse["status"] =
    trip.itinerary_confirmation === "draft"
      ? "draft"
      : trip.itinerary_confirmation === "confirmed"
        ? "planned"
        : trip.status === "planned" || trip.status === "draft"
          ? trip.status
          : "planned";

  return {
    trip_id: trip.trip_id,
    destination_id: trip.destination_id ?? "da-lat",
    status: resolvedStatus,
    run_id: trip.trip_id,
    version: trip.version,
    validation_status: trip.validation.status,
    planning_profile: trip.planning_profile,
    memory_context: trip.memory_context,
    planner_rounds: trip.planner_rounds ?? 1,
    weather_status: trip.weather_status ?? {},
    review_round: 0,
    review_complete: false,
    requires_user_attention: true,
    has_high_findings: false,
    ...(Object.keys(dailyWeather).length > 0 ? { daily_weather: dailyWeather } : {}),
    itinerary: trip.itinerary,
    validation: trip.validation
  };
}

export function getActiveViolationsForSlot(
  violations: Violation[] | undefined,
  slotId: string
): Violation[] {
  if (!violations) return [];
  return violations.filter((v) => v.slot_ref === slotId);
}

export function getItinerarySlotLabels(days: readonly DayPlanDTO[]): ReadonlyMap<string, string> {
  return new Map(days.flatMap((day) => day.slots.map((slot, index) => [
    slot.slot_id,
    `Ngày ${day.day_number} · ${slot.start_time.slice(0, 5)} · ${slot.poi_name || `Điểm dừng ${index + 1}`}`
  ] as const)));
}

export type ToolHealthReport = {
  hasWeatherIssue: boolean;
  unavailableWeatherDays: string[];
  hasRoutingIssue: boolean;
  unverifiedWalkingLegs: number;
  messageVi?: string;
  nextActionVi?: string;
};

export function buildToolHealthReport(itinerary: ItineraryResponse): ToolHealthReport {
  const weatherStatus = itinerary.weather_status ?? {};
  const unavailableDays = Object.entries(weatherStatus)
    .filter(([_, status]) => status === "unavailable")
    .map(([date]) => date);
  const unverifiedLegs = itinerary.validation?.summary?.unverified_walking_legs ?? 0;
  const hasWeatherIssue = unavailableDays.length > 0;
  const hasRoutingIssue = unverifiedLegs > 0;

  let messageVi: string | undefined;
  let nextActionVi: string | undefined;

  if (hasWeatherIssue && hasRoutingIssue) {
    messageVi = "Dữ liệu thời tiết theo ngày và thời gian di chuyển chưa thể xác minh đầy đủ.";
    nextActionVi = "Kiểm tra dự báo thời tiết địa phương và xem lại lộ trình trước khi khởi hành.";
  } else if (hasWeatherIssue) {
    messageVi = `Dự báo thời tiết tạm thời chưa khả dụng cho ngày (${unavailableDays.join(", ")}).`;
    nextActionVi = "Thử tải lại hoặc chuẩn bị trang phục dự phòng khi ra ngoài.";
  } else if (hasRoutingIssue) {
    messageVi = `Có ${unverifiedLegs} chặng di chuyển chưa thể tính toán quãng đường/thời gian chính xác.`;
    nextActionVi = "Mở chi tiết chặng để kiểm tra lộ trình thực tế.";
  }

  return {
    hasWeatherIssue,
    unavailableWeatherDays: unavailableDays,
    hasRoutingIssue,
    unverifiedWalkingLegs: unverifiedLegs,
    messageVi,
    nextActionVi
  };
}
