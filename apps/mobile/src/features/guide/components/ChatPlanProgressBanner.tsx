import { StyleSheet, Text, View } from "react-native";

import type { ChatPlanJob } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { Badge, type BadgeTone } from "../../../components/Badge";
import { StatusRow } from "../../../components/StatusRow";
import { tokens } from "../../../theme/tokens";

const stages: Record<ChatPlanJob["items"][number]["status"], [string, BadgeTone]> = {
  queued: ["Đang chờ", "neutral"],
  planning_itinerary: ["Đang xếp lịch", "sky"],
  reviewing_itinerary: ["Đang kiểm duyệt", "sky"],
  completed: ["Đã xong", "green"],
  failed: ["Thất bại", "red"],
  cancelled: ["Đã huỷ", "neutral"],
};

export function ChatPlanProgressBanner({ job, cancelling, cancelFailed, onCancel, onOpen, onDismiss }: {
  job: ChatPlanJob;
  cancelling: boolean;
  cancelFailed: boolean;
  onCancel: () => void;
  onOpen?: (tripId: string) => void;
  onDismiss?: () => void;
}) {
  const cancellable = job.status === "running" && job.items.some(({ status }) =>
    status === "queued" || status === "planning_itinerary" || status === "reviewing_itinerary");
  return (
    <View accessible role="status" accessibilityLabel="Tiến trình tạo kế hoạch nền" testID="chat-plan-bg-progress" style={styles.panel}>
      <View style={styles.heading}>
        <Text style={styles.title}>
          {cancellable ? `Đang tạo kế hoạch (${job.completed_count}/${job.plan_count})` :
            job.status === "running" ? "Đang lưu kết quả" : job.summary_answer}
        </Text>
        {cancellable && <AppButton label="Huỷ" accessibilityLabel="Huỷ tạo kế hoạch" size="sm" variant="ghost" fullWidth={false} disabled={cancelling} style={styles.action} testID="chat-plan-bg-cancel" onPress={onCancel} />}
        {onDismiss && <AppButton label="Đóng" size="sm" variant="ghost" fullWidth={false} style={styles.action} onPress={onDismiss} />}
      </View>
      {!onDismiss && job.items.map((item) => {
        const [label, tone] = stages[item.status];
        const tripId = item.card?.trip_id;
        return (
          <View key={item.plan_index} style={styles.row}>
            <View accessibilityRole="text" accessibilityLabel={`${item.title} - ${label}`} testID={`chat-plan-bg-item-${item.plan_index}`} style={styles.item}>
              <Text numberOfLines={2} style={styles.itemTitle}>{item.title}</Text>
              <Badge label={label} tone={tone} />
            </View>
            {tripId && onOpen && <AppButton label="Mở" accessibilityLabel="Mở kế hoạch" size="sm" variant="ghost" fullWidth={false} style={styles.action} testID={`chat-plan-bg-open-${tripId}`} onPress={() => onOpen(tripId)} />}
          </View>
        );
      })}
      {cancellable && cancelFailed && <StatusRow label="Chưa thể huỷ tạo kế hoạch. Vui lòng thử lại." variant="warning" />}
    </View>
  );
}

export function ChatPlanInterruption({ onDismiss }: { onDismiss: () => void }) {
  return (
    <View style={[styles.panel, styles.heading]}>
      <View style={styles.title}><StatusRow label="Tạo kế hoạch nền bị gián đoạn." variant="warning" /></View>
      <AppButton label="Đóng" size="sm" variant="ghost" fullWidth={false} style={styles.action} onPress={onDismiss} />
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { backgroundColor: tokens.color.surfaceAlt, borderColor: tokens.color.border, borderWidth: 1, borderRadius: 12, paddingHorizontal: 10, paddingVertical: 3, gap: 2 },
  heading: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 4, minHeight: 30 },
  title: { flex: 1, minWidth: 0, fontWeight: "700", color: tokens.color.ink },
  row: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 28 },
  item: { flex: 1, minWidth: 0, flexDirection: "row", alignItems: "center", gap: 6 },
  itemTitle: { flex: 1, minWidth: 0, color: tokens.color.ink, fontSize: 13 },
  action: { minHeight: 44, minWidth: 44, paddingHorizontal: 6 },
});
