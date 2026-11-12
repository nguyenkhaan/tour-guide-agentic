import type { components } from "../../../api/generated/schema";
import type { CatalogPoi } from "../data/poiCatalog";

// Re-export generated OpenAPI backend types
export type ItineraryResponse = components["schemas"]["ItineraryResponse"];
export type ItineraryDTO = components["schemas"]["ItineraryDTO"];
export type DayPlanDTO = components["schemas"]["DayPlanDTO"];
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
  slot_id: string;
  poi_id: string;
  destination_id: DestinationId;
  start_time: string; // "HH:MM"
  end_time: string; // "HH:MM"
  travel_minutes_from_prev: number;
  walking_distance_m_from_prev: number | null;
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
  ticket_price_vnd: number | null;
  price_status: VerificationStatus;
  avg_visit_minutes: number | null;
  tags: string[];
  source_url: string;
  license: string;
  verified_at: string;
  highlight_note?: string;
  best_time_to_visit?: string;
}

export type PoiDisplayInfo = PoiMetadata | CatalogPoi;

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

export function getCategoryLabelVi(category: string): string {
  switch (category) {
    case "sightseeing":
      return "Tham quan";
    case "restaurant":
      return "Ẩm thực";
    case "accommodation":
      return "Lưu trú";
    case "nature":
      return "Cảnh quan";
    case "culture":
      return "Văn hóa";
    case "food":
      return "Ẩm thực";
    case "beach":
      return "Bãi biển";
    default:
      return "Điểm đến";
  }
}

export function tripResponseToItineraryResponse(trip: TripResponse): ItineraryResponse | null {
  if (!trip.itinerary || !trip.validation) {
    return null;
  }
  return {
    trip_id: trip.trip_id,
    destination_id: trip.destination_id ?? "da-lat",
    status: trip.status === "planned" || trip.status === "draft" ? trip.status : "planned",
    run_id: trip.trip_id,
    version: trip.version,
    validation_status: trip.validation.status,
    planner_rounds: trip.planner_rounds ?? 1,
    weather_status: trip.weather_status ?? {},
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
