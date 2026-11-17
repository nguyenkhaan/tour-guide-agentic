import { Ban, Bell, CircleCheck, CloudRain, Clock, ShieldAlert, Ticket, type LucideIcon } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import type { TripAlert } from "../../../api/client/tourGuideApi";
import { tokens } from "../../../theme/tokens";
import { styles } from "./TripAlertRow.styles";

type Props = { alert: TripAlert; resolving?: boolean; onResolve?: (alertId: string) => void };

/** Alert kind → Vietnamese title + icon. The backend `message`/`alert_type` are never rendered raw. */
function alertMeta(alertType: string): { title: string; Icon: LucideIcon } {
  const type = alertType.toLowerCase();
  if (type.includes("weather") || type.includes("rain") || type.includes("storm")) return { title: "Cảnh báo thời tiết", Icon: CloudRain };
  if (type.includes("clos") || type.includes("restrict")) return { title: "Địa điểm có thể đóng cửa", Icon: Ban };
  if (type.includes("delay") || type.includes("late") || type.includes("time")) return { title: "Có thể trễ giờ", Icon: Clock };
  if (type.includes("booking")) return { title: "Thay đổi đặt chỗ", Icon: Ticket };
  if (type.includes("safety")) return { title: "Lưu ý an toàn", Icon: ShieldAlert };
  return { title: "Thông báo chuyến đi", Icon: Bell };
}

const severityCopy: Record<TripAlert["severity"], string> = { critical: "Nghiêm trọng", warning: "Cần chú ý", info: "Thông tin" };

export function TripAlertRow({ alert, resolving = false, onResolve }: Props) {
  const { title, Icon } = alertMeta(alert.alert_type);
  const color = alert.severity === "critical" ? tokens.color.danger : alert.severity === "info" ? tokens.color.info : tokens.color.warningText;
  const open = alert.status === "open";
  return <View style={[styles.row, alert.severity === "critical" && styles.critical]} testID={`trip-alert-${alert.trip_alert_id}`}>
    <Icon color={color} size={18} />
    <View style={styles.copy}>
      <Text style={[styles.message, { color }]}>{title}</Text>
      <Text style={styles.meta}>{severityCopy[alert.severity]} · {open ? "Đang mở" : "Đã xử lý"}</Text>
    </View>
    {open && onResolve
      ? <Pressable accessibilityLabel="Đã xem" accessibilityRole="button" disabled={resolving} onPress={() => onResolve(alert.trip_alert_id)} style={styles.action}><CircleCheck color={tokens.color.primary} size={15} /><Text style={styles.actionText}>{resolving ? "Đang xử lý…" : "Đã xem"}</Text></Pressable>
      : <View style={styles.resolvedRow}><CircleCheck color={tokens.color.success} size={14} /><Text style={styles.resolved}>Đã xử lý</Text></View>}
  </View>;
}
