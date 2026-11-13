import { StyleSheet, Text, View } from "react-native";
import { CheckCircle, CloudAlert, CloudSun, Droplets, Navigation, RefreshCw } from "lucide-react-native";
import type { RoutingNoticeContract, WeatherDayInfo } from "../models/itineraryContracts";
import { tokens } from "../../../theme/tokens";

interface WeatherAndToolBannerProps {
  weather: WeatherDayInfo;
  routingNotice: RoutingNoticeContract;
}

export function WeatherAndToolBanner({
  weather,
  routingNotice
}: WeatherAndToolBannerProps) {
  const isWeatherUnavailable = weather.status === "unavailable";
  const isRoutingUnavailable = routingNotice.status === "unavailable";

  return (
    <View style={styles.container} testID="weather-and-tool-banner">
      {/* Weather Card */}
      <View
        style={[
          styles.weatherCard,
          isWeatherUnavailable && styles.weatherCardUnavailable
        ]}
      >
        <View style={styles.weatherHeader}>
          {isWeatherUnavailable ? (
            <CloudAlert size={22} color="#DC2626" />
          ) : (
            <CloudSun size={22} color={tokens.color.primary} />
          )}
          <View style={styles.weatherTitleCol}>
            <Text style={styles.weatherCondition}>{weather.condition_vi}</Text>
            <Text style={styles.weatherSourceText}>
              {isWeatherUnavailable
                ? "Dữ liệu thời tiết chưa xác minh"
                : weather.verified_at
                  ? `Nguồn: ${weather.source} · ${weather.verified_at}`
                  : `Nguồn: ${weather.source}`}
            </Text>
          </View>
          {weather.temp_c !== null ? (
            <Text style={styles.tempText}>{weather.temp_c}°C</Text>
          ) : !isWeatherUnavailable ? (
            <View style={styles.verifiedBadge}>
              <CheckCircle size={12} color={tokens.color.success} />
              <Text style={styles.verifiedBadgeText}>Đã kiểm tra</Text>
            </View>
          ) : null}
        </View>

        {!isWeatherUnavailable &&
          (weather.humidity_pct !== null || weather.precipitation_mm_3h !== null) && (
          <View style={styles.weatherDetails}>
            {weather.humidity_pct !== null && (
              <View style={styles.detailItem}>
                <Droplets size={14} color="#687087" />
                <Text style={styles.detailText}>Độ ẩm: {weather.humidity_pct}%</Text>
              </View>
            )}
            {weather.precipitation_mm_3h !== null && (
              <View style={styles.detailItem}>
                <Text style={styles.detailText}>
                  Lượng mưa (3h): {weather.precipitation_mm_3h} mm
                </Text>
              </View>
            )}
          </View>
        )}

        {isWeatherUnavailable && weather.next_action_vi && (
          <View style={styles.nextActionBox}>
            <RefreshCw size={14} color="#DC2626" />
            <Text style={styles.nextActionText}>{weather.next_action_vi}</Text>
          </View>
        )}
      </View>

      {/* Routing Fault Alert (if routing fails or is unverified) */}
      {isRoutingUnavailable && (
        <View style={styles.routingAlertBox}>
          <View style={styles.routingAlertHeader}>
            <Navigation size={18} color="#D97706" />
            <Text style={styles.routingAlertTitle}>
              {routingNotice.message_vi || "Khoảng cách/tuyến đường chưa xác minh"}
            </Text>
          </View>
          {routingNotice.next_action_vi && (
            <Text style={styles.routingNextActionText}>
              {routingNotice.next_action_vi}
            </Text>
          )}
          {routingNotice.status === "cache_fallback" && routingNotice.verified_at && (
            <Text style={styles.cacheNoticeText}>
              Đang dùng dữ liệu cache từ {routingNotice.verified_at}
            </Text>
          )}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: 10
  },
  weatherCard: {
    backgroundColor: "#F2F4FC",
    borderRadius: 14,
    padding: 12,
    borderWidth: 1,
    borderColor: "#D9DDEC"
  },
  weatherCardUnavailable: {
    backgroundColor: "#FEF2F2",
    borderColor: "#FECACA"
  },
  weatherHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10
  },
  weatherTitleCol: {
    flex: 1
  },
  weatherCondition: {
    fontSize: 14,
    fontWeight: "700",
    color: "#111527"
  },
  weatherSourceText: {
    fontSize: 11,
    color: "#687087",
    marginTop: 2
  },
  tempText: {
    fontSize: 22,
    fontWeight: "800",
    color: tokens.color.primary
  },
  verifiedBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: "#ECFDF5",
    borderColor: "#A7F3D0",
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: 8,
    paddingVertical: 4
  },
  verifiedBadgeText: {
    fontSize: 11,
    fontWeight: "700",
    color: tokens.color.success
  },
  weatherDetails: {
    flexDirection: "row",
    gap: 16,
    marginTop: 8,
    paddingTop: 8,
    borderTopWidth: 1,
    borderTopColor: "#E2E5F1"
  },
  detailItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4
  },
  detailText: {
    fontSize: 12,
    color: "#4B5563"
  },
  nextActionBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginTop: 8,
    backgroundColor: "#FFFFFF",
    padding: 8,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#FCA5A5"
  },
  nextActionText: {
    flex: 1,
    fontSize: 11,
    fontWeight: "600",
    color: "#DC2626",
    lineHeight: 16
  },
  routingAlertBox: {
    backgroundColor: "#FFFBEB",
    borderColor: "#FDE68A",
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
    gap: 6
  },
  routingAlertHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8
  },
  routingAlertTitle: {
    fontSize: 13,
    fontWeight: "700",
    color: "#B45309",
    flex: 1
  },
  routingNextActionText: {
    fontSize: 12,
    color: "#92400E",
    lineHeight: 17
  },
  cacheNoticeText: {
    fontSize: 11,
    color: "#78350F",
    fontStyle: "italic"
  }
});
