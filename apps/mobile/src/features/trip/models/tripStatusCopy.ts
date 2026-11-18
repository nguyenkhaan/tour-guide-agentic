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

export type AlertCopy = { title: string; hint: string; Icon: LucideIcon };

/**
 * `trip_alerts.alert_type` is a free-form varchar(64) on the backend (weather, restricted
 * area, itinerary). Known families map to Vietnamese copy; the raw code and message are
 * never shown.
 */
const alertFamilies: Array<{ match: RegExp; copy: AlertCopy }> = [
  { match: /thunder|storm/, copy: { title: "Cảnh báo dông", hint: "Tránh hoạt động ngoài trời", Icon: CloudLightning } },
  { match: /rain|weather/, copy: { title: "Cảnh báo thời tiết", hint: "Cân nhắc hoạt động trong nhà", Icon: CloudRain } },
  { match: /restrict|closure|closed|area/, copy: { title: "Khu vực bị hạn chế", hint: "Đổi sang địa điểm khác", Icon: ShieldAlert } },
  { match: /opening|hours/, copy: { title: "Giờ mở cửa thay đổi", hint: "Kiểm tra lại trước khi đi", Icon: Clock } },
  { match: /route|traffic|road|travel/, copy: { title: "Đường đi bị ảnh hưởng", hint: "Dự phòng thêm thời gian di chuyển", Icon: Route } },
  { match: /construction|maintenance/, copy: { title: "Địa điểm đang sửa chữa", hint: "Đổi sang địa điểm khác", Icon: Construction } },
  { match: /budget|price|cost/, copy: { title: "Chi phí thay đổi", hint: "Xem lại ngân sách chuyến đi", Icon: Wallet } },
  { match: /incident|emergency/, copy: { title: "Sự cố trong chuyến đi", hint: "Xem hướng xử lý đề xuất", Icon: Siren } },
  { match: /schedule|itinerary|slot|plan/, copy: { title: "Lịch trình cần cập nhật", hint: "Xem lại các hoạt động bị ảnh hưởng", Icon: CalendarClock } }
];

export function describeAlert(alertType: string | null | undefined): AlertCopy {
  const normalized = (alertType ?? "").toLowerCase();
  const family = alertFamilies.find((item) => item.match.test(normalized));
  return family?.copy ?? { title: "Cảnh báo chuyến đi", hint: "Xem lại lịch trình trước khi đi", Icon: Bell };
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

/** Status chip for a saved trip card; drafts (profile only or unconfirmed itinerary) read "Nháp". */
export function tripStatusChip(status: string, isDraft: boolean): TripStatusChip {
  if (isDraft) return { label: "Nháp", tone: "warning", Icon: FilePen };
  if (status === "in_progress") return { label: "Đang đi", tone: "info", Icon: Navigation };
  if (status === "completed") return { label: "Hoàn thành", tone: "success", Icon: CircleCheck };
  if (status === "cancelled") return { label: "Đã huỷ", tone: "neutral", Icon: CircleX };
  return { label: "Đã lên lịch", tone: "primary", Icon: CalendarCheck };
}

/**
 * User-facing copy for an API failure. `ApiClientError.message` can carry the backend
 * `detail` (English, developer-facing), so screens show this mapping instead.
 */
export function friendlyErrorMessage(kind: ApiErrorKind, fallback: string): string {
  switch (kind) {
    case "unauthorized":
      return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
    case "conflict":
      return "Dữ liệu vừa được cập nhật ở nơi khác. Hãy tải lại bản mới nhất.";
    case "validation_error":
      return "Thông tin gửi đi chưa hợp lệ. Hãy kiểm tra lại.";
    case "unavailable":
      return "Không thể kết nối máy chủ. Vui lòng thử lại sau.";
    case "server":
      return "Máy chủ đang gặp sự cố. Vui lòng thử lại sau.";
    default:
      return fallback;
  }
}
