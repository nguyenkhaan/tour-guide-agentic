import { Check, Heart, TriangleAlert } from "lucide-react-native";
import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import type { ApiClientError } from "../../../api/client/errors";
import type { TripPlanningMemories } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { tokens } from "../../../theme/tokens";
import { destinationLabel } from "../../guide/guideCatalog";

type Candidate = TripPlanningMemories["candidates"][number];
type Item = TripPlanningMemories["applied"][number];
type Props = {
  mode: "choices" | "applied";
  data?: TripPlanningMemories;
  errorKind?: ApiClientError["kind"];
  excludedIds: readonly string[];
  tripPaceLabel?: string;
  onToggle(id: string): void;
  onRetry(): void;
};

export function canTogglePlanningMemory(item: Candidate): boolean {
  return item.status !== "trip_preference" && item.status !== "trip_override";
}

function candidateNote(status: Candidate["status"], tripPaceLabel?: string): string | undefined {
  switch (status) {
    case "trip_override":
      return tripPaceLabel ? `Ưu tiên nhịp độ của chuyến: ${tripPaceLabel}.` : "Ưu tiên nhịp độ của chuyến.";
    case "trip_preference":
      return "Nhịp độ lấy từ hồ sơ chuyến đi.";
    case "destination_preference":
      return "Có thể dùng nếu bỏ nhịp độ theo điểm đến.";
    case "needs_confirmation":
      return "Có nhiều nhịp độ đã lưu. Hãy giữ một lựa chọn.";
    case "unverified":
      return "Chưa đủ dữ kiện để áp dụng mục này.";
    default:
      return undefined;
  }
}

function MemoryLabel({ item, note, overridden = false }: { item: Item; note?: string; overridden?: boolean }) {
  const scope = item.scope === "destination" && item.destination_id ? destinationLabel(item.destination_id) : "Mọi chuyến đi";
  return (
    <View style={styles.copy}>
      <Text style={styles.label}>{item.label}</Text>
      <Text style={styles.detail}>{scope}</Text>
      {note ? <Text style={[styles.detail, overridden && styles.warning]}>{note}</Text> : null}
    </View>
  );
}

export function TripPlanningMemoryPanel({ mode, data, errorKind, excludedIds, tripPaceLabel, onToggle, onRetry }: Props) {
  const choosing = mode === "choices";
  let content: ReactNode;
  if (errorKind) {
    const errorCopy =
      errorKind === "unauthorized"
        ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để xem sở thích."
        : errorKind === "conflict"
          ? "Hồ sơ đã thay đổi. Hãy mở lại chuyến đi để xem dữ liệu mới nhất."
          : errorKind === "validation_error"
            ? "Chưa đủ thông tin chuyến đi để tải sở thích."
            : "Chưa tải được danh sách sở thích.";
    content = (
      <>
        <Text accessibilityLiveRegion="polite" style={styles.warning}>
          {errorCopy}
        </Text>
        {choosing && errorKind !== "unauthorized" && errorKind !== "conflict" && errorKind !== "validation_error" ? (
          <Text style={styles.detail}>
            {excludedIds.length
              ? "Các mục bạn đã bỏ chọn vẫn được gửi khi tạo lịch trình."
              : "Bạn vẫn có thể tạo lịch trình với các sở thích mặc định."}
          </Text>
        ) : null}
        <AppButton fullWidth={false} label="Tải lại sở thích" onPress={onRetry} size="sm" variant="outline" />
      </>
    );
  } else if (!data) {
    content = (
      <View accessibilityLiveRegion="polite" style={styles.loading}>
        <ActivityIndicator color={tokens.color.green} />
        <Text style={styles.detail}>Đang tải sở thích…</Text>
      </View>
    );
  } else if (choosing) {
    content = data.candidates.length ? (
      <>
        {data.candidates.some(canTogglePlanningMemory) ? (
          <Text style={styles.detail}>Bỏ chọn để bỏ qua sở thích trong lần lập lịch này.</Text>
        ) : null}
        {data.candidates.map((item) => {
          const overridden = item.status === "trip_override";
          const note = candidateNote(item.status, tripPaceLabel);
          if (!canTogglePlanningMemory(item)) {
            return (
              <View key={item.memory_id} style={styles.row}>
                {overridden ? <TriangleAlert color={tokens.color.clayDark} size={18} /> : null}
                <MemoryLabel item={item} note={note} overridden={overridden} />
              </View>
            );
          }
          const checked = !excludedIds.includes(item.memory_id);
          return (
            <Pressable
              accessibilityHint={note ?? "Chọn để áp dụng cho lần lập lịch này."}
              accessibilityLabel={item.label}
              accessibilityRole="checkbox"
              accessibilityState={{ checked }}
              aria-checked={checked}
              key={item.memory_id}
              onPress={() => onToggle(item.memory_id)}
              style={({ pressed }) => [styles.row, pressed && styles.pressed]}
            >
              <View style={[styles.checkbox, checked && styles.checkboxChecked]}>
                {checked ? <Check color={tokens.color.lime} size={14} strokeWidth={2.5} /> : null}
              </View>
              <MemoryLabel item={item} note={note} />
            </Pressable>
          );
        })}
      </>
    ) : (
      <Text style={styles.detail}>Chưa có sở thích đã lưu phù hợp với chuyến này.</Text>
    );
  } else {
    content = (
      <>
        {!data.applied.length && !data.unavailable_applied_count ? (
          <Text style={styles.detail}>Lịch trình này không dùng sở thích đã lưu.</Text>
        ) : null}
        {data.applied.map((item) => (
          <View key={item.memory_id} style={styles.row}>
            <Check color={tokens.color.green} size={18} />
            <MemoryLabel item={item} />
          </View>
        ))}
        {data.overridden.length ? <Text style={styles.groupLabel}>Sở thích được thay bằng lựa chọn của chuyến</Text> : null}
        {data.overridden.map((item) => (
          <View key={item.memory_id} style={styles.row}>
            <TriangleAlert color={tokens.color.clayDark} size={18} />
            <MemoryLabel item={item} note={candidateNote("trip_override", tripPaceLabel)} overridden />
          </View>
        ))}
        {data.unavailable_applied_count > 0 ? (
          <Text style={styles.detail}>Không còn xem được chi tiết của {data.unavailable_applied_count} sở thích đã dùng.</Text>
        ) : null}
      </>
    );
  }

  return (
    <View style={styles.card} testID={choosing ? "planning-memory-choices" : "planning-memory-applied"}>
      <View style={styles.header}>
        <Heart color={tokens.color.green} size={18} />
        <Text accessibilityRole="header" style={styles.title}>
          {choosing ? "Sở thích sẽ dùng cho chuyến này" : "Sở thích đã dùng"}
        </Text>
      </View>
      {content}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: tokens.spacing.sm,
    padding: 18,
    ...tokens.shadow.card
  },
  checkbox: {
    alignItems: "center",
    borderColor: tokens.color.faint,
    borderRadius: 7,
    borderWidth: 1.5,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  checkboxChecked: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  copy: { flex: 1, gap: 2 },
  detail: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18 },
  groupLabel: { color: tokens.color.ink2, fontFamily: tokens.font.bold, fontSize: 13 },
  header: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  label: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 15 },
  loading: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  pressed: { backgroundColor: tokens.color.sunk },
  row: {
    alignItems: "center",
    borderTopColor: tokens.color.line,
    borderTopWidth: StyleSheet.hairlineWidth,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    minHeight: tokens.size.touchTarget,
    paddingVertical: tokens.spacing.sm
  },
  title: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.bold, fontSize: tokens.type.title },
  warning: { color: tokens.color.clayDark, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 18 }
});
