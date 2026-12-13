import { Ban, Bell, CircleCheck, CloudRain, Clock, ShieldAlert, Ticket, type LucideIcon } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import type { TripAlert } from "../../../api/client/tourGuideApi";
import { useUiLanguage } from "../../../config/uiLanguage";
import { tokens } from "../../../theme/tokens";
import { styles } from "./TripAlertRow.styles";

type Props = { alert: TripAlert; resolving?: boolean; onResolve?: (alertId: string) => void };

/** Alert kind → localized title + icon. The backend `message`/`alert_type` are never rendered raw. */
function alertMeta(alertType: string, en: boolean): { title: string; Icon: LucideIcon } {
  const type = alertType.toLowerCase();
  if (type.includes("weather") || type.includes("rain") || type.includes("storm")) return { title: en ? "Weather alert" : "Cảnh báo thời tiết", Icon: CloudRain };
  if (type.includes("clos") || type.includes("restrict")) return { title: en ? "Place may be closed" : "Địa điểm có thể đóng cửa", Icon: Ban };
  if (type.includes("delay") || type.includes("late") || type.includes("time")) return { title: en ? "Possible delay" : "Có thể trễ giờ", Icon: Clock };
  if (type.includes("booking")) return { title: en ? "Booking change" : "Thay đổi đặt chỗ", Icon: Ticket };
  if (type.includes("safety")) return { title: en ? "Safety notice" : "Lưu ý an toàn", Icon: ShieldAlert };
  return { title: en ? "Trip notification" : "Thông báo chuyến đi", Icon: Bell };
}

const severityCopyVi: Record<TripAlert["severity"], string> = { critical: "Nghiêm trọng", warning: "Cần chú ý", info: "Thông tin" };
const severityCopyEn: Record<TripAlert["severity"], string> = { critical: "Critical", warning: "Warning", info: "Info" };

export function TripAlertRow({ alert, resolving = false, onResolve }: Props) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const { title, Icon } = alertMeta(alert.alert_type, en);
  const color = alert.severity === "critical" ? tokens.color.danger : alert.severity === "info" ? tokens.color.info : tokens.color.warningText;
  const open = alert.status === "open";
  const severityCopy = en ? severityCopyEn : severityCopyVi;
  return <View style={[styles.row, alert.severity === "critical" && styles.critical]} testID={`trip-alert-${alert.trip_alert_id}`}>
    <Icon color={color} size={18} />
    <View style={styles.copy}>
      <Text style={[styles.message, { color }]}>{title}</Text>
      <Text style={styles.meta}>{severityCopy[alert.severity]} · {open ? (en ? "Open" : "Đang mở") : (en ? "Resolved" : "Đã xử lý")}</Text>
    </View>
    {open && onResolve
      ? <Pressable accessibilityLabel={en ? "Mark as read" : "Đã xem"} accessibilityRole="button" disabled={resolving} onPress={() => onResolve(alert.trip_alert_id)} style={styles.action}><CircleCheck color={tokens.color.primary} size={15} /><Text style={styles.actionText}>{resolving ? (en ? "Updating…" : "Đang xử lý…") : (en ? "Mark as read" : "Đã xem")}</Text></Pressable>
      : <View style={styles.resolvedRow}><CircleCheck color={tokens.color.success} size={14} /><Text style={styles.resolved}>{en ? "Resolved" : "Đã xử lý"}</Text></View>}
  </View>;
}
