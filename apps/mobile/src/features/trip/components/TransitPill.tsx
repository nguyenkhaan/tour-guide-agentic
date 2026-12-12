import { StyleSheet, Text, View } from "react-native";
import { AlertTriangle, Bike, Car, Footprints } from "lucide-react-native";
import {
  formatTravelMinutes,
  UNVERIFIED_TRAVEL_LABEL_VI
} from "../models/itineraryContracts";
import type { SlotContract } from "../models/itineraryContracts";
import { useUiLanguage } from "../../../config/uiLanguage";
import { tokens } from "../../../theme/tokens";

interface TransitPillProps {
  slot: SlotContract;
  isRoutingUnavailableGlobal?: boolean;
  hydratedDistanceMeters?: number | null;
  hydratedDurationMinutes?: number | null;
}

export function TransitPill({
  slot,
  isRoutingUnavailableGlobal = false,
  hydratedDistanceMeters = null,
  hydratedDurationMinutes = null
}: TransitPillProps) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const effectiveMinutes = slot.travel_minutes_from_prev ?? hydratedDurationMinutes ?? null;
  const travelMinutesLabel = effectiveMinutes !== null && en
    ? `${effectiveMinutes} min`
    : formatTravelMinutes(effectiveMinutes);
  const effectiveDistanceM =
    slot.travel_distance_m_from_prev ??
    slot.walking_distance_m_from_prev ??
    hydratedDistanceMeters ??
    null;

  const hasHydratedMetrics =
    hydratedDistanceMeters !== null || hydratedDurationMinutes !== null;
  const isTravelUnknown =
    (!hasHydratedMetrics && slot.route_status === "unverified") ||
    travelMinutesLabel === null;
  const isUnverified =
    (!hasHydratedMetrics && isRoutingUnavailableGlobal) ||
    isTravelUnknown ||
    effectiveDistanceM === null;

  const mode = slot.travel_mode || "car";
  const iconColor = isUnverified ? tokens.color.clay : tokens.color.muted;
  const Icon = mode === "walking" ? Footprints : mode === "motorcycle" ? Bike : Car;
  const modeLabel = en
    ? (mode === "walking" ? "walk" : mode === "motorcycle" ? "motorbike" : "drive")
    : (mode === "walking" ? "đi bộ" : mode === "motorcycle" ? "đi xe máy" : "đi xe");
  const formattedDistance =
    effectiveDistanceM !== null
      ? effectiveDistanceM >= 1000
        ? `${(Math.round((effectiveDistanceM / 1000) * 10) / 10).toString().replace(".", en ? "." : ",")} km`
        : `${effectiveDistanceM} m`
      : null;

  // `.transit`: mono uppercase line between two stops (`12 phút đi xe · 4,2 km`).
  return (
    <View style={styles.row} testID="transit-pill">
      {isTravelUnknown ? <AlertTriangle size={16} color={tokens.color.clay} strokeWidth={1.9} /> : <Icon size={16} color={iconColor} strokeWidth={1.9} />}
      {isTravelUnknown ? (
        <Text style={[styles.text, styles.warn]}>{en ? "Unverified travel time" : UNVERIFIED_TRAVEL_LABEL_VI}</Text>
      ) : (
        <Text style={[styles.text, isUnverified && styles.warn]}>
          {`${travelMinutesLabel} ${modeLabel}`}
          {isUnverified ? <>{" · "}<Text>{en ? "Unverified distance/route" : "Khoảng cách/tuyến đường chưa xác minh"}</Text></> : formattedDistance ? ` · ${formattedDistance}` : ""}
        </Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: 8, marginBottom: 22, marginTop: 12 },
  text: { color: tokens.color.muted, flexShrink: 1, fontFamily: tokens.font.monoSemibold, fontSize: 10.5, letterSpacing: 0.84, textTransform: "uppercase" },
  warn: { color: tokens.color.clayDark }
});
