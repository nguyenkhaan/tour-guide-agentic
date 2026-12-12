import {
  Bell,
  CalendarCheck,
  CalendarClock,
  CircleCheck,
  CircleX,
  Clock,
  CloudLightning,
  CloudRain,
  Construction,
  FilePen,
  Landmark,
  Navigation,
  Route,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Wallet,
  type LucideIcon
} from "lucide-react-native";

import type { ApiErrorKind } from "../../../api/client/errors";
import type { IconTone } from "../../../components/IconBadge";
import type { UiLanguage } from "../../../config/uiLanguage";

export type AlertCopy = { title: string; hint: string; Icon: LucideIcon };

/**
 * `trip_alerts.alert_type` is a free-form varchar(64) on the backend (weather, restricted
 * area, itinerary). Known families map to localized copy; the raw code and message are
 * never shown.
 */
const alertFamilies: Array<{ match: RegExp; vi: AlertCopy; en: AlertCopy }> = [
  { match: /thunder|storm/, vi: { title: "Cảnh báo dông", hint: "Tránh hoạt động ngoài trời", Icon: CloudLightning }, en: { title: "Thunderstorm alert", hint: "Avoid outdoor activities", Icon: CloudLightning } },
  { match: /rain|weather/, vi: { title: "Cảnh báo thời tiết", hint: "Cân nhắc hoạt động trong nhà", Icon: CloudRain }, en: { title: "Weather alert", hint: "Consider indoor activities", Icon: CloudRain } },
  { match: /restrict|closure|closed|area/, vi: { title: "Khu vực bị hạn chế", hint: "Đổi sang địa điểm khác", Icon: ShieldAlert }, en: { title: "Restricted area", hint: "Switch to another place", Icon: ShieldAlert } },
  { match: /opening|hours/, vi: { title: "Giờ mở cửa thay đổi", hint: "Kiểm tra lại trước khi đi", Icon: Clock }, en: { title: "Opening hours changed", hint: "Check again before going", Icon: Clock } },
  { match: /route|traffic|road|travel/, vi: { title: "Đường đi bị ảnh hưởng", hint: "Dự phòng thêm thời gian di chuyển", Icon: Route }, en: { title: "Route affected", hint: "Allow extra travel time", Icon: Route } },
  { match: /construction|maintenance/, vi: { title: "Địa điểm đang sửa chữa", hint: "Đổi sang địa điểm khác", Icon: Construction }, en: { title: "Place under maintenance", hint: "Switch to another place", Icon: Construction } },
  { match: /budget|price|cost/, vi: { title: "Chi phí thay đổi", hint: "Xem lại ngân sách chuyến đi", Icon: Wallet }, en: { title: "Cost changed", hint: "Review your trip budget", Icon: Wallet } },
  { match: /incident|emergency/, vi: { title: "Sự cố trong chuyến đi", hint: "Xem hướng xử lý đề xuất", Icon: Siren }, en: { title: "Trip incident", hint: "Review suggested adjustments", Icon: Siren } },
  { match: /schedule|itinerary|slot|plan/, vi: { title: "Lịch trình cần cập nhật", hint: "Xem lại các hoạt động bị ảnh hưởng", Icon: CalendarClock }, en: { title: "Itinerary needs update", hint: "Review affected activities", Icon: CalendarClock } }
];

export function describeAlert(alertType: string | null | undefined, language: UiLanguage = "vi"): AlertCopy {
  const normalized = (alertType ?? "").toLowerCase();
  const family = alertFamilies.find((item) => item.match.test(normalized));
  if (family) return language === "en" ? family.en : family.vi;
  return language === "en"
    ? { title: "Trip alert", hint: "Review your itinerary before going", Icon: Bell }
    : { title: "Cảnh báo chuyến đi", hint: "Xem lại lịch trình trước khi đi", Icon: Bell };
}

export function alertTone(severity: string | null | undefined): IconTone {
  if (severity === "critical") return "danger";
  if (severity === "warning") return "warning";
  return "info";
}

export type ReviewerId = "local_expert" | "budget_checker" | "safety_reviewer";

export const reviewerCopy: Record<ReviewerId, { title: string; focus: string; Icon: LucideIcon }> = {
  local_expert: { title: "Chuyên gia địa phương", focus: "Địa điểm và trải nghiệm", Icon: Landmark },
  budget_checker: { title: "Kiểm tra ngân sách", focus: "Chi phí và giá vé", Icon: Wallet },
  safety_reviewer: { title: "Kiểm tra an toàn", focus: "Thời tiết, khu vực và sức khoẻ", Icon: ShieldCheck }
};

export const REVIEWER_ORDER: ReviewerId[] = ["local_expert", "budget_checker", "safety_reviewer"];

export type TripStatusChip = { label: string; tone: IconTone; Icon: LucideIcon };

/** Status chip for a saved trip card; drafts (profile only or unconfirmed itinerary) read "Nháp" / "Draft". */
export function tripStatusChip(status: string, isDraft: boolean, language: UiLanguage = "vi"): TripStatusChip {
  const en = language === "en";
  if (isDraft) return { label: en ? "Draft" : "Nháp", tone: "warning", Icon: FilePen };
  if (status === "in_progress") return { label: en ? "In progress" : "Đang đi", tone: "info", Icon: Navigation };
  if (status === "completed") return { label: en ? "Completed" : "Hoàn thành", tone: "success", Icon: CircleCheck };
  if (status === "cancelled") return { label: en ? "Cancelled" : "Đã huỷ", tone: "neutral", Icon: CircleX };
  return { label: en ? "Scheduled" : "Đã lên lịch", tone: "primary", Icon: CalendarCheck };
}

/**
 * User-facing copy for an API failure. `ApiClientError.message` can carry the backend
 * `detail` (English, developer-facing), so screens show this mapping instead.
 */
export function friendlyErrorMessage(kind: ApiErrorKind, fallback: string, language: UiLanguage = "vi"): string {
  const en = language === "en";
  switch (kind) {
    case "unauthorized":
      return en ? "Your session has expired. Please sign in again." : "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
    case "conflict":
      return en ? "Data was updated elsewhere. Please reload the latest version." : "Dữ liệu vừa được cập nhật ở nơi khác. Hãy tải lại bản mới nhất.";
    case "validation_error":
      return en ? "The submitted information is invalid. Please check again." : "Thông tin gửi đi chưa hợp lệ. Hãy kiểm tra lại.";
    case "unavailable":
      return en ? "Unable to reach the server. Please try again later." : "Không thể kết nối máy chủ. Vui lòng thử lại sau.";
    case "server":
      return en ? "The server encountered an issue. Please try again later." : "Máy chủ đang gặp sự cố. Vui lòng thử lại sau.";
    default:
      return fallback;
  }
}
