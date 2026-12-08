import {
  CalendarMinus,
  CalendarRange,
  CircleHelp,
  CloudOff,
  CopyX,
  ListPlus,
  ListX,
  Lock,
  type LucideIcon
} from "lucide-react-native";

import { ruleIcons } from "../../../theme/icons";

export type RuleCopy = { title: string; hint: string; Icon: LucideIcon };
export type RuleTone = "danger" | "warning" | "info";

/**
 * Vietnamese copy for validator/reviewer rules. Raw backend `message`/`suggestion`
 * strings are developer-facing English (they embed POI and slot ids), so the UI
 * shows only this mapped copy; unknown rules still surface with a generic line.
 */
const ruleCopy: Record<string, Omit<RuleCopy, "Icon">> = {
  lodging_missing_accommodation: { title: "Thiếu chỗ nghỉ", hint: "Chọn chỗ nghỉ từ danh mục cho chuyến đi" },
  lodging_inconsistent_accommodation: { title: "Chỗ nghỉ chưa thống nhất", hint: "Dùng cùng một chỗ nghỉ trong cả chuyến đi" },
  lodging_selected_mismatch: { title: "Chưa dùng chỗ nghỉ đã chọn", hint: "Giữ chỗ nghỉ bạn đã xác nhận" },
  lodging_poi_category_invalid: { title: "Địa điểm không phải chỗ nghỉ", hint: "Chọn cơ sở lưu trú từ danh mục" },
  lodging_missing_arrival: { title: "Thiếu bước đến chỗ nghỉ", hint: "Thêm nhận phòng hoặc gửi hành lý ngày đầu" },
  lodging_arrival_order_invalid: { title: "Cần ghé chỗ nghỉ trước", hint: "Ghé chỗ nghỉ trước khi tham quan ngày đầu" },
  lodging_missing_return: { title: "Thiếu lượt về chỗ nghỉ", hint: "Kết thúc ngày nghỉ đêm tại chỗ nghỉ" },
  lodging_missing_departure: { title: "Thiếu lượt xuất phát từ chỗ nghỉ", hint: "Bắt đầu ngày tại chỗ nghỉ" },
  lodging_missing_checkout: { title: "Thiếu bước trả phòng", hint: "Thêm trả phòng vào ngày cuối" },
  lodging_return_after_checkout: { title: "Lượt về sau khi trả phòng", hint: "Bỏ lượt về chỗ nghỉ sau khi trả phòng" },
  lodging_hours_unverified: { title: "Giờ nhận / trả phòng chưa xác minh", hint: "Xác nhận giờ trực tiếp với chỗ nghỉ" },
  lodging_luggage_dropoff_unverified: { title: "Dịch vụ gửi hành lý chưa xác minh", hint: "Hỏi chỗ nghỉ trước khi gửi hành lý" },
  lodging_checkin_before_verified_time: { title: "Nhận phòng quá sớm", hint: "Dời đến giờ nhận phòng đã xác minh" },
  lodging_checkout_after_verified_time: { title: "Trả phòng quá muộn", hint: "Trả phòng trước hạn đã xác minh" },
  opening_hours_unverified: { title: "Giờ mở cửa chưa xác minh", hint: "Nên kiểm tra trước khi đi" },
  outside_opening_hours: { title: "Ngoài giờ mở cửa", hint: "Đổi giờ hoặc chọn địa điểm khác" },
  weather_hazard_rain: { title: "Dự báo mưa lớn", hint: "Cân nhắc hoạt động trong nhà" },
  weather_hazard_thunderstorm: { title: "Dự báo có dông", hint: "Tránh hoạt động ngoài trời" },
  weather_unavailable: { title: "Chưa có dự báo thời tiết", hint: "Mang theo áo mưa dự phòng" },
  active_restriction: { title: "Khu vực đang hạn chế", hint: "Chọn một điểm dừng khác hoặc kiểm tra quy định trước khi ghé" },
  age_suitability: { title: "Hoạt động có giới hạn độ tuổi", hint: "Kiểm tra điều kiện độ tuổi hoặc chọn hoạt động phù hợp hơn cho đoàn" },
  child_safety: { title: "Hoạt động có thể không phù hợp với trẻ nhỏ", hint: "Cân nhắc đổi sang địa điểm an toàn hơn cho trẻ nhỏ" },
  elderly_safety: { title: "Hoạt động có thể quá sức với người lớn tuổi", hint: "Cân nhắc đổi sang địa điểm dễ di chuyển hơn" },
  child_mobility_and_rain_safety: { title: "Hoạt động ngoài trời có thể không phù hợp với trẻ nhỏ khi trời mưa", hint: "Cân nhắc hoạt động trong nhà" },
  child_steep_terrain_safety: { title: "Địa hình dốc có thể không phù hợp với trẻ nhỏ", hint: "Chọn hoạt động phù hợp hơn với khả năng di chuyển" },
  restricted_area_active: { title: "Khu vực đang hạn chế", hint: "Chọn một điểm dừng ngoài khu vực hạn chế" },
  restricted_area_unknown: { title: "Chưa rõ tình trạng khu vực", hint: "Nên kiểm tra trước khi đi" },
  invalid_time_window: { title: "Khung giờ chưa hợp lệ", hint: "Chỉnh lại giờ bắt đầu và kết thúc" },
  invalid_slot_time: { title: "Khung giờ chưa hợp lệ", hint: "Chỉnh lại giờ bắt đầu và kết thúc" },
  slot_overlap: { title: "Trùng giờ với hoạt động khác", hint: "Dời một trong hai hoạt động" },
  travel_time_unverified: { title: "Thời gian di chuyển chưa xác minh", hint: "Dự phòng thêm thời gian" },
  insufficient_travel_time: { title: "Không đủ thời gian di chuyển", hint: "Nới khoảng cách giữa hai điểm" },
  walking_distance_unverified: { title: "Quãng đường đi bộ chưa xác minh", hint: "Cân nhắc phương tiện khác" },
  pace_time_exceeded: { title: "Lịch trong ngày quá dày", hint: "Bớt một hoạt động để thoải mái hơn" },
  pace_distance_exceeded: { title: "Đi bộ quá nhiều trong ngày", hint: "Cân nhắc đi xe giữa các điểm" },
  budget_exceeded: { title: "Vượt ngân sách", hint: "Đổi sang lựa chọn tiết kiệm hơn" },
  budget_incomplete: { title: "Chi phí chưa đầy đủ", hint: "Một số giá chưa được xác minh" },
  cost_unverified: { title: "Chi phí của điểm dừng chưa xác minh", hint: "Kiểm tra giá trước khi quyết định" },
  mobility_unverified: { title: "Chưa xác minh điều kiện di chuyển", hint: "Hỏi nơi cung cấp dịch vụ về điều kiện tiếp cận trước khi đi" },
  route_backtracking: { title: "Tuyến đi có đoạn quay ngược", hint: "Cân nhắc đổi thứ tự các điểm dừng" },
  destination_mismatch: { title: "Địa điểm không thuộc điểm đến", hint: "Thay bằng địa điểm khác" },
  poi_namespace_invalid: { title: "Địa điểm không hợp lệ", hint: "Thay bằng địa điểm khác" },
  duplicate_day: { title: "Ngày bị lặp lại", hint: "Tạo lại lịch trình cho ngày này" },
  day_without_stops: { title: "Có ngày chưa có hoạt động", hint: "Thêm ít nhất một điểm dừng" },
  day_out_of_range: { title: "Ngày nằm ngoài chuyến đi", hint: "Kiểm tra lại ngày đi và ngày về" },
  completed_slot_modified: { title: "Hoạt động đã hoàn tất bị thay đổi", hint: "Giữ nguyên các điểm đã đi" },
  must_include_missing: { title: "Thiếu địa điểm bạn muốn đến", hint: "Thêm lại địa điểm đã chọn" },
  must_exclude_present: { title: "Có địa điểm bạn muốn tránh", hint: "Thay bằng địa điểm khác" }
};

/** Icons for rules that the shared `ruleIcons` vocabulary does not cover yet. */
const extraRuleIcons: Record<string, LucideIcon> = {
  weather_unavailable: CloudOff,
  invalid_slot_time: CalendarRange,
  duplicate_day: CopyX,
  day_without_stops: CalendarMinus,
  day_out_of_range: CalendarRange,
  completed_slot_modified: Lock,
  must_include_missing: ListPlus,
  must_exclude_present: ListX
};

export function lookupRuleCopy(rule: string): RuleCopy | null {
  if (!Object.prototype.hasOwnProperty.call(ruleCopy, rule)) return null;
  return { ...ruleCopy[rule], Icon: ruleIcons[rule] ?? extraRuleIcons[rule] ?? CircleHelp };
}

export function describeRule(rule: string): RuleCopy {
  return lookupRuleCopy(rule) ?? {
    title: "Cần kiểm tra lại hoạt động này", hint: "Xem chi tiết hoạt động trong lịch trình", Icon: CircleHelp
  };
}

export function severityLabel(severity: string | null | undefined): string {
  if (severity === "error" || severity === "high" || severity === "critical") return "Cần xử lý";
  if (severity === "warning" || severity === "medium") return "Lưu ý";
  return "Thông tin";
}

export function severityTone(severity: string | null | undefined): RuleTone {
  if (severity === "error" || severity === "high" || severity === "critical") return "danger";
  if (severity === "warning" || severity === "medium") return "warning";
  return "info";
}

const toneRank: Record<RuleTone, number> = { danger: 0, warning: 1, info: 2 };

export type RuleGroup = {
  rule: string;
  copy: RuleCopy;
  tone: RuleTone;
  /** Number of findings for this rule (one per affected activity or day). */
  count: number;
  /** Slot ids the findings point at, deduplicated, in first-seen order. */
  slotRefs: string[];
};

type RuleLike = { rule: string; severity?: string | null; slot_ref?: string | null };

/**
 * Collapse validator/reviewer findings into one row per rule, keeping the most severe
 * tone and the affected slots, so the UI shows "Giờ mở cửa chưa xác minh · 3 hoạt động"
 * instead of one developer string per finding.
 */
export function groupByRule(items: readonly RuleLike[]): RuleGroup[] {
  const groups = new Map<string, RuleGroup>();
  for (const item of items) {
    const tone = severityTone(item.severity);
    const existing = groups.get(item.rule);
    if (!existing) {
      groups.set(item.rule, { rule: item.rule, copy: describeRule(item.rule), tone, count: 1, slotRefs: item.slot_ref ? [item.slot_ref] : [] });
      continue;
    }
    existing.count += 1;
    if (toneRank[tone] < toneRank[existing.tone]) existing.tone = tone;
    if (item.slot_ref && !existing.slotRefs.includes(item.slot_ref)) existing.slotRefs.push(item.slot_ref);
  }
  return [...groups.values()].sort((a, b) => toneRank[a.tone] - toneRank[b.tone]);
}

export function affectedCountLabel(group: RuleGroup): string | null {
  const count = Math.max(group.slotRefs.length, group.count);
  return count > 1 ? `${count} hoạt động` : null;
}
