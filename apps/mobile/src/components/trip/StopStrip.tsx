import { View } from "react-native";

import type { TripResponse } from "../../api/client/tourGuideApi";
import { MonoLabel } from "../MonoLabel";
import { styles } from "./StopStrip.styles";

type Slot = NonNullable<TripResponse["itinerary"]>["days"][number]["slots"][number];

const LODGING_ROLES = new Set(["lodging_checkin", "lodging_luggage_dropoff", "lodging_departure", "lodging_return", "lodging_checkout"]);

/** Visit stops of a trip itinerary in order (lodging logistics excluded). */
export function tripStops(trip: Pick<TripResponse, "itinerary">): Slot[] {
  return (trip.itinerary?.days ?? []).flatMap((day) => day.slots).filter((slot) => !slot.slot_role || !LODGING_ROLES.has(slot.slot_role));
}

/** `3 ngày · 11 điểm dừng` from the saved itinerary; null when no itinerary exists yet. */
export function tripStopSummary(trip: Pick<TripResponse, "itinerary">): string | null {
  const days = trip.itinerary?.days.length ?? 0;
  if (!days) return null;
  return `${days} ngày · ${tripStops(trip).length} điểm dừng`;
}

/** Three-letter mono code from a POI name: initials of the words (`Hồ Xuân Hương` → `HXH`). */
export function stopCode(name: string | null | undefined): string {
  const words = (name ?? "").trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "—";
  const code = words.length === 1 ? words[0].slice(0, 3) : words.slice(0, 3).map((word) => word.charAt(0)).join("");
  return code.toLocaleUpperCase("vi");
}

/** Stop strip (`dải điểm dừng`): up to four stops, filled dots for completed or the next stop. */
export function StopStrip({ trip, max = 4 }: { trip: Pick<TripResponse, "itinerary" | "completed_slot_ids">; max?: number }) {
  const stops = tripStops(trip).slice(0, max);
  if (!stops.length) return null;
  const completed = new Set(trip.completed_slot_ids ?? []);
  const anyCompleted = stops.some((slot) => completed.has(slot.slot_id));
  return (
    <View accessibilityLabel={`Điểm dừng: ${stops.map((slot) => slot.poi_name ?? "chưa có tên").join(", ")}`} style={styles.row}>
      {stops.map((slot, index) => {
        const last = index === stops.length - 1;
        const filled = anyCompleted ? completed.has(slot.slot_id) : index === 0;
        return (
          <View key={slot.slot_id} style={[styles.stop, last && styles.last]}>
            <View style={styles.line}>
              <View style={[styles.dot, filled && styles.dotOn]} />
              {last ? null : <View style={styles.dash} />}
            </View>
            <MonoLabel style={styles.code}>{stopCode(slot.poi_name)}</MonoLabel>
          </View>
        );
      })}
    </View>
  );
}
