import { Pressable, Text, View } from "react-native";

import type { TripSelection } from "../../../api/client/tourGuideApi";
import { styles } from "./TripSelectionCard.styles";

type Props = {
  selection: TripSelection;
  onSelect: (tripId: string) => void;
  busy?: boolean;
  error?: string | null;
};

export function TripSelectionCard({ selection, onSelect, busy = false, error }: Props) {
  const selected = selection.selected_trip_id !== null || selection.status === "selected";
  const badge = selected
    ? "Đã chọn"
    : selection.status === "superseded"
      ? "Đã thay thế"
      : selection.status === "expired"
        ? "Hết hạn"
        : "Đang hoạt động";
  return (
    <View style={styles.card} testID={`assistant-trip-selection-${selection.selection_id}`}>
      <View style={styles.header}>
        <Text style={styles.title}>Chọn chuyến đi</Text>
        <View style={styles.badge}>
          <Text style={styles.badgeText}>{badge}</Text>
        </View>
      </View>
      {selection.items.map((item) => {
        const itemSelected = selection.selected_trip_id === item.trip_id;
        const disabled = busy || selection.status !== "active" || itemSelected;
        return (
          <Pressable
            accessibilityLabel={`${item.title ?? item.trip_id} ${item.destination_id ?? ""}`.trim()}
            accessibilityRole="button"
            accessibilityState={{ disabled, selected: itemSelected }}
            disabled={disabled}
            key={item.trip_id}
            onPress={() => onSelect(item.trip_id)}
            style={[styles.chip, itemSelected && styles.chipSelected]}
            testID={`assistant-trip-select-${item.trip_id}`}
          >
            <Text style={styles.chipTitle}>{item.title ?? item.destination_id ?? item.trip_id}</Text>
            <Text style={styles.meta}>
              {item.destination_id ?? "chưa rõ điểm đến"} · {item.start_date ?? "chưa có ngày"} - {item.end_date ?? "chưa có ngày"}
            </Text>
            <Text style={styles.meta}>{item.status}</Text>
          </Pressable>
        );
      })}
      {error ? (
        <View accessibilityRole="alert" style={styles.error}>
          <Text style={styles.errorText}>{error}</Text>
        </View>
      ) : null}
    </View>
  );
}
