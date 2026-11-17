import { AlertTriangle, CircleAlert, Info } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import type { TripAlert } from "../../../api/client/tourGuideApi";
import { tokens } from "../../../theme/tokens";
import { styles } from "./TripAlertRow.styles";

type Props = { alert: TripAlert; resolving?: boolean; onResolve?: (alertId: string) => void };

export function TripAlertRow({ alert, resolving = false, onResolve }: Props) {
  const Icon = alert.severity === "critical" ? CircleAlert : alert.severity === "info" ? Info : AlertTriangle;
  const color = alert.severity === "critical" ? tokens.color.danger : alert.severity === "info" ? tokens.color.info : tokens.color.warning;
  return <View style={[styles.row, alert.severity === "critical" && styles.critical]} testID={`trip-alert-${alert.trip_alert_id}`}>
    <Icon color={color} size={17} />
    <View style={styles.copy}><Text style={styles.message}>{alert.message}</Text><Text style={styles.meta}>{alert.alert_type} · {alert.status === "open" ? "Đang mở" : "Đã xử lý"}</Text></View>
    {alert.status === "open" && onResolve ? <Pressable accessibilityRole="button" disabled={resolving} onPress={() => onResolve(alert.trip_alert_id)} style={styles.action}><Text style={styles.actionText}>{resolving ? "Đang xử lý…" : "Đã xem"}</Text></Pressable> : <Text style={styles.resolved}>Đã xử lý</Text>}
  </View>;
}
