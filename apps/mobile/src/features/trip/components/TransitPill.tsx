import { StyleSheet, Text, View } from "react-native";
import { AlertTriangle, Bike, Car, Footprints } from "lucide-react-native";
import {
  formatTravelMinutes,
  UNVERIFIED_TRAVEL_LABEL_VI
} from "../models/itineraryContracts";
import type { SlotContract } from "../models/itineraryContracts";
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
  const effectiveMinutes = slot.travel_minutes_from_prev ?? hydratedDurationMinutes ?? null;
  const travelMinutesLabel = formatTravelMinutes(effectiveMinutes);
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
  const renderIcon = () => {
    switch (mode) {
      case "walking":
        return <Footprints size={14} color={isUnverified ? tokens.color.warningStrong : tokens.color.primary} />;
      case "motorcycle":
        return <Bike size={14} color={isUnverified ? tokens.color.warningStrong : tokens.color.primary} />;
      case "car":
      default:
        return <Car size={14} color={isUnverified ? tokens.color.warningStrong : tokens.color.primary} />;
    }
  };

  const formattedDistance =
    effectiveDistanceM !== null
      ? effectiveDistanceM >= 1000
        ? `${Math.round((effectiveDistanceM / 1000) * 10) / 10} km`
        : `${effectiveDistanceM} m`
      : null;

  return (
    <View style={styles.outerContainer}>
      <View style={styles.verticalLine} />

      <View
        style={[
          styles.pillContainer,
          isUnverified ? styles.pillUnverified : styles.pillVerified
        ]}
      >
        {isTravelUnknown ? (
          <View style={styles.unverifiedGroup}>
            {renderIcon()}
            <Text style={styles.unverifiedText}>{UNVERIFIED_TRAVEL_LABEL_VI}</Text>
          </View>
        ) : (
          <>
            <View style={styles.leftGroup}>
              {renderIcon()}
              <Text style={[styles.durationText, isUnverified && styles.textWarning]}>
                {travelMinutesLabel}
              </Text>
            </View>

            <Text style={styles.dot}>•</Text>

            {isUnverified ? (
              <View style={styles.unverifiedGroup}>
                <AlertTriangle size={12} color={tokens.color.warningStrong} />
                <Text style={styles.unverifiedText}>
                  Khoảng cách/tuyến đường chưa xác minh
                </Text>
              </View>
            ) : (
              <View style={styles.verifiedGroup}>
                {formattedDistance ? (
                  <Text style={styles.distanceText}>{formattedDistance}</Text>
                ) : null}
                {slot.route_verified_at ? (
                  <Text style={styles.sourceText}>
                    ({slot.route_source || "Nguồn chưa xác minh"} · {slot.route_verified_at})
                  </Text>
                ) : null}
              </View>
            )}
          </>
        )}
      </View>

      <View style={styles.verticalLine} />
    </View>
  );
}

const styles = StyleSheet.create({
  outerContainer: {
    alignItems: "center",
    marginVertical: 4
  },
  verticalLine: {
    width: 1.5,
    height: 8,
    backgroundColor: tokens.color.timelineDash
  },
  pillContainer: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: tokens.radius.pill,
    gap: 6,
    maxWidth: "92%"
  },
  pillVerified: {
    backgroundColor: tokens.color.sunk
  },
  pillUnverified: {
    backgroundColor: tokens.color.claySoft
  },
  leftGroup: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4
  },
  durationText: {
    fontFamily: tokens.font.monoSemibold,
    fontSize: 11,
    color: tokens.color.ink
  },
  dot: {
    fontSize: 11,
    color: tokens.color.faint
  },
  verifiedGroup: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 4
  },
  distanceText: {
    fontFamily: tokens.font.monoMedium,
    fontSize: 11,
    color: tokens.color.muted
  },
  sourceText: {
    fontFamily: tokens.font.monoMedium,
    fontSize: 10,
    color: tokens.color.muted
  },
  unverifiedGroup: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4
  },
  unverifiedText: {
    fontFamily: tokens.font.semibold,
    fontSize: 11,
    color: tokens.color.clayDark
  },
  textWarning: {
    color: tokens.color.clayDark
  }
});
