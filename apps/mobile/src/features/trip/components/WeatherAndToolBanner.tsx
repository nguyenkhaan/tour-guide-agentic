import { StyleSheet, Text, View } from "react-native";
import {
  CheckCircle,
  CloudAlert,
  CloudSun,
  Droplets,
  Navigation,
  RefreshCw,
  Sun
} from "lucide-react-native";
import type { DayWeatherDTO } from "../../../api/client/tourGuideApi";
import type { RoutingNoticeContract, WeatherDayInfo } from "../models/itineraryContracts";
import { useUiLanguage } from "../../../config/uiLanguage";
import { tokens } from "../../../theme/tokens";

export interface WeatherAndToolBannerProps {
  weather: WeatherDayInfo;
  dayWeather?: DayWeatherDTO | null;
  destinationName?: string;
  routingNotice: RoutingNoticeContract;
}

function renderForecastIcon(weatherCode: number | null | undefined) {
  if (weatherCode === 0 || weatherCode === 1) {
    return <Sun size={24} color={tokens.color.warningStrong} />;
  }
  if (typeof weatherCode === "number" && weatherCode >= 51) {
    return <Droplets size={24} color={tokens.color.sky} />;
  }
  return <CloudSun size={24} color={tokens.color.primary} />;
}

function formatTempRange(
  minC: number | null | undefined,
  maxC: number | null | undefined
): string | null {
  const hasMin = typeof minC === "number" && Number.isFinite(minC);
  const hasMax = typeof maxC === "number" && Number.isFinite(maxC);
  if (hasMin && hasMax) {
    return `${minC}°C – ${maxC}°C`;
  }
  if (hasMax) return `${maxC}°C`;
  if (hasMin) return `${minC}°C`;
  return null;
}

export function WeatherAndToolBanner({
  weather,
  dayWeather,
  destinationName,
  routingNotice
}: WeatherAndToolBannerProps) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const isWeatherUnavailable = dayWeather
    ? dayWeather.status === "unavailable"
    : weather.status === "unavailable";
  const isOutOfWindow = dayWeather?.status === "out_of_window";
  const isRoutingUnavailable = routingNotice.status === "unavailable";

  const renderDayWeatherCard = (dw: DayWeatherDTO) => {
    const tempRangeLabel =
      dw.status === "available"
        ? formatTempRange(dw.temp_min_c, dw.temp_max_c)
        : null;
    const sourceSuffix = destinationName ? ` · ${destinationName}` : "";

    return (
      <View
        testID="weather-forecast-card"
        style={[
          styles.weatherCard,
          dw.status === "unavailable" && styles.weatherCardUnavailable,
          dw.status === "out_of_window" && styles.weatherCardOutOfWindow
        ]}
      >
        <View style={styles.weatherHeader}>
          {dw.status === "unavailable" ? (
            <CloudAlert size={22} color={tokens.color.dangerStrong} />
          ) : dw.status === "out_of_window" ? (
            <CloudAlert size={22} color={tokens.color.warningStrong} />
          ) : (
            renderForecastIcon(dw.weather_code)
          )}

          <View style={styles.weatherTitleCol}>
            <Text style={styles.weatherCondition}>
              {dw.status === "available"
                ? (en ? (dw.condition_en || dw.condition_vi || "Weather forecast available") : (dw.condition_vi || dw.condition_en || "Dự báo thời tiết khả dụng"))
                : dw.status === "out_of_window"
                  ? (en ? "Outside forecast range (up to 15 days)" : "Ngoài phạm vi dự báo (tối đa 15 ngày)")
                  : (en ? "Unavailable" : "Không khả dụng")}
            </Text>
            <Text style={styles.weatherSourceText}>
              {dw.status === "unavailable"
                ? (en ? `Source: Open-Meteo${sourceSuffix} · Weather data unverified` : `Nguồn: Open-Meteo${sourceSuffix} · Dữ liệu thời tiết chưa xác minh`)
                : `${en ? "Source" : "Nguồn"}: Open-Meteo${sourceSuffix}`}
            </Text>
          </View>

          {tempRangeLabel ? (
            <Text style={styles.tempRangeText}>{tempRangeLabel}</Text>
          ) : null}
        </View>

        {dw.status === "available" &&
        typeof dw.precipitation_mm === "number" &&
        Number.isFinite(dw.precipitation_mm) ? (
          <View style={styles.weatherDetails}>
            <View style={styles.detailItem}>
              <Droplets size={14} color={tokens.color.sky} />
              <Text style={styles.detailText}>
                {en ? `Precipitation: ${dw.precipitation_mm} mm` : `Lượng mưa: ${dw.precipitation_mm} mm`}
              </Text>
            </View>
          </View>
        ) : null}
      </View>
    );
  };

  return (
    <View style={styles.container} testID="weather-and-tool-banner">
      {dayWeather ? (
        renderDayWeatherCard(dayWeather)
      ) : (
        <View
          testID="weather-forecast-card"
          style={[
            styles.weatherCard,
            isWeatherUnavailable && styles.weatherCardUnavailable
          ]}
        >
          <View style={styles.weatherHeader}>
            {isWeatherUnavailable ? (
              <CloudAlert size={22} color={tokens.color.dangerStrong} />
            ) : (
              <CloudSun size={22} color={tokens.color.primary} />
            )}
            <View style={styles.weatherTitleCol}>
              <Text style={styles.weatherCondition}>{weather.condition_vi}</Text>
              <Text style={styles.weatherSourceText}>
                {isWeatherUnavailable
                  ? (en ? "Weather data unverified" : "Dữ liệu thời tiết chưa xác minh")
                  : weather.verified_at
                    ? `${en ? "Source" : "Nguồn"}: ${weather.source} · ${weather.verified_at}`
                    : `${en ? "Source" : "Nguồn"}: ${weather.source}`}
              </Text>
            </View>
            {weather.temp_c !== null ? (
              <Text style={styles.tempText}>{weather.temp_c}°C</Text>
            ) : !isWeatherUnavailable && !isOutOfWindow ? (
              <View style={styles.verifiedBadge}>
                <CheckCircle size={12} color={tokens.color.success} />
                <Text style={styles.verifiedBadgeText}>{en ? "Verified" : "Đã kiểm tra"}</Text>
              </View>
            ) : null}
          </View>

          {!isWeatherUnavailable &&
            (weather.humidity_pct !== null || weather.precipitation_mm_3h !== null) && (
              <View style={styles.weatherDetails}>
                {weather.humidity_pct !== null && (
                  <View style={styles.detailItem}>
                    <Droplets size={14} color={tokens.color.muted} />
                    <Text style={styles.detailText}>{en ? `Humidity: ${weather.humidity_pct}%` : `Độ ẩm: ${weather.humidity_pct}%`}</Text>
                  </View>
                )}
                {weather.precipitation_mm_3h !== null && (
                  <View style={styles.detailItem}>
                    <Text style={styles.detailText}>
                      {en ? `Precipitation (3h): ${weather.precipitation_mm_3h} mm` : `Lượng mưa (3h): ${weather.precipitation_mm_3h} mm`}
                    </Text>
                  </View>
                )}
              </View>
            )}

          {isWeatherUnavailable && weather.next_action_vi && (
            <View style={styles.nextActionBox}>
              <RefreshCw size={14} color={tokens.color.dangerStrong} />
              <Text style={styles.nextActionText}>{weather.next_action_vi}</Text>
            </View>
          )}
        </View>
      )}

      {/* Routing Fault Alert (if routing fails or is unverified) */}
      {isRoutingUnavailable && (
        <View style={styles.routingAlertBox}>
          <View style={styles.routingAlertHeader}>
            <Navigation size={18} color={tokens.color.warningStrong} />
            <Text style={styles.routingAlertTitle}>
              {routingNotice.message_vi || (en ? "Unverified distance/route" : "Khoảng cách/tuyến đường chưa xác minh")}
            </Text>
          </View>
          {routingNotice.next_action_vi && (
            <Text style={styles.routingNextActionText}>
              {routingNotice.next_action_vi}
            </Text>
          )}
          {routingNotice.status === "cache_fallback" && routingNotice.verified_at && (
            <Text style={styles.cacheNoticeText}>
              {en ? `Using cached data from ${routingNotice.verified_at}` : `Đang dùng dữ liệu cache từ ${routingNotice.verified_at}`}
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
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.listItem,
    padding: 14,
    ...tokens.shadow.card
  },
  weatherCardUnavailable: {
    backgroundColor: tokens.color.redSoft
  },
  weatherCardOutOfWindow: {
    backgroundColor: tokens.color.claySoft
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
    fontFamily: tokens.font.bold,
    fontSize: 14,
    color: tokens.color.ink
  },
  weatherSourceText: {
    fontFamily: tokens.font.monoMedium,
    fontSize: 10.5,
    color: tokens.color.muted,
    marginTop: 2
  },
  tempText: {
    fontFamily: tokens.font.extrabold,
    fontSize: 20,
    color: tokens.color.green
  },
  tempRangeText: {
    fontFamily: tokens.font.bold,
    fontSize: 15,
    color: tokens.color.green
  },
  verifiedBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: tokens.color.greenSoft,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4
  },
  verifiedBadgeText: {
    fontFamily: tokens.font.semibold,
    fontSize: 11,
    color: tokens.color.greenDark
  },
  weatherDetails: {
    flexDirection: "row",
    gap: 16,
    marginTop: 10,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: tokens.color.line
  },
  detailItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4
  },
  detailText: {
    fontFamily: tokens.font.regular,
    fontSize: 12,
    color: tokens.color.ink2
  },
  nextActionBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginTop: 8,
    backgroundColor: tokens.color.card,
    padding: 10,
    borderRadius: 12
  },
  nextActionText: {
    flex: 1,
    fontFamily: tokens.font.semibold,
    fontSize: 11.5,
    color: tokens.color.redDark,
    lineHeight: 16
  },
  routingAlertBox: {
    backgroundColor: tokens.color.claySoft,
    borderRadius: tokens.radius.alert,
    padding: 14,
    gap: 6
  },
  routingAlertHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8
  },
  routingAlertTitle: {
    fontFamily: tokens.font.bold,
    fontSize: 13.5,
    color: tokens.color.clayDark,
    flex: 1
  },
  routingNextActionText: {
    fontFamily: tokens.font.regular,
    fontSize: 12.5,
    color: tokens.color.clayDark,
    lineHeight: 18
  },
  cacheNoticeText: {
    fontFamily: tokens.font.medium,
    fontSize: 11,
    color: tokens.color.clayDark
  }
});
