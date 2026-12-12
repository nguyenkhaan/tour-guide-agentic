import { View } from "react-native";

import type { TripResponse } from "../../api/client/tourGuideApi";
import { MonoLabel } from "../MonoLabel";
import { styles } from "./StopStrip.styles";
import { useUiLanguage, type UiLanguage } from "../../config/uiLanguage";

type Slot = NonNullable<TripResponse["itinerary"]>["days"][number]["slots"][number];
export type StopPreview = { slot_id: string; poi_name?: string | null; completed?: boolean };

const LODGING_ROLES = new Set(["lodging_checkin", "lodging_luggage_dropoff", "lodging_departure", "lodging_return", "lodging_checkout"]);

/** Visit stops of a trip itinerary in order (lodging logistics excluded). */
export function tripStops(trip: Pick<TripResponse, "itinerary">): Slot[] {
  return (trip.itinerary?.days ?? []).flatMap((day) => day.slots).filter((slot) => !slot.slot_role || !LODGING_ROLES.has(slot.slot_role));
}

/** `3 ngày · 11 điểm dừng` / `3 days · 11 stops` from the saved itinerary; null when no itinerary exists yet. */
export function tripStopSummary(trip: Pick<TripResponse, "itinerary">, language: UiLanguage = "vi"): string | null {
  const days = trip.itinerary?.days.length ?? 0;
  if (!days) return null;
  const stops = tripStops(trip).length;
  if (language === "en") {
    return `${days} ${days === 1 ? "day" : "days"} · ${stops} ${stops === 1 ? "stop" : "stops"}`;
  }
  return `${days} ngày · ${stops} điểm dừng`;
}

/** Three-letter mono code from a POI name: initials of the words (`Hồ Xuân Hương` → `HXH`). */
export function stopCode(name: string | null | undefined): string {
  const words = (name ?? "").trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "—";
  const code = words.length === 1 ? words[0].slice(0, 3) : words.slice(0, 3).map((word) => word.charAt(0)).join("");
  return code.toLocaleUpperCase("vi");
}

/** Stop strip (`dải điểm dừng`): up to four stops, filled dots for completed or the next stop. */
export function StopStrip({ trip, previewStops, max = 4 }: {
  trip?: Pick<TripResponse, "itinerary" | "completed_slot_ids">;
  previewStops?: ReadonlyArray<StopPreview>;
  max?: number;
}) {
  const { language } = useUiLanguage();
  const completed = new Set(trip?.completed_slot_ids ?? []);
  const stops = trip
    ? tripStops(trip).slice(0, max).map((slot) => ({ ...slot, completed: completed.has(slot.slot_id) }))
    : (previewStops ?? []).slice(0, max);
  if (!stops.length) return null;
  const anyCompleted = stops.some((slot) => slot.completed);
  return (
    <View accessibilityLabel={`${language === "en" ? "Stops" : "Điểm dừng"}: ${stops.map((slot) => slot.poi_name ?? (language === "en" ? "unnamed" : "chưa có tên")).join(", ")}`} style={styles.row}>
      {stops.map((slot, index) => {
        const last = index === stops.length - 1;
        const filled = anyCompleted ? slot.completed : index === 0;
        return (
          <View key={slot.slot_id} style={[styles.stop, last ? styles.last : styles.stopGrow]}>
            <View style={styles.line}>
              <View style={[styles.dot, filled && styles.dotOn]} />
              {last ? null : <View style={styles.dash} />}
            </View>
            <MonoLabel numberOfLines={1} style={styles.code}>{stopCode(slot.poi_name)}</MonoLabel>
          </View>
        );
      })}
    </View>
  );
}
