import type { components } from "../../../api/generated/schema";

export type DestinationId = "da-lat" | "nha-trang";
export type RuleSeverity = "error" | "warning";
export type ValidationStatus = "valid" | "invalid" | "warning";
export type VerificationStatus = "verified" | "unverified";
export type ToolAvailabilityStatus = "ok" | "cache_fallback" | "unavailable";

export type DestinationSummary = components["schemas"]["DestinationSummary"];

export type ItineraryScenarioId =
  | "valid"
  | "violations"
  | "null_prices"
  | "route_unknown"
  | "weather_unavailable"
  | "max_rounds_exhausted";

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
    default:
      return "Điểm đến";
  }
}
