import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { AlertCircle, AlertTriangle, ChevronDown, ShieldAlert } from "lucide-react-native";
import type { ValidationStatus, ViolationContract } from "../models/itineraryContracts";
import { tokens } from "../../../theme/tokens";

export interface ViolationBannerProps {
  violations: ViolationContract[];
  validationStatus?: ValidationStatus;
  onSelectSlot?: (slotId: string) => void;
  defaultExpanded?: boolean;
  maxRoundsExhausted?: boolean;
  plannerRoundsExhausted?: boolean;
  plannerRoundsUsed?: number;
}

export const VIOLATION_RULE_NAMES_VI: Record<string, string> = {
  slot_overlap: "Trùng lặp thời gian",
  insufficient_travel_time: "Thiếu thời gian di chuyển",
  outside_opening_hours: "Ngoài giờ mở cửa",
  opening_hours_unverified: "Chưa xác minh giờ mở cửa",
  walking_distance_unverified: "Chưa xác minh khoảng cách",
  pace_time_exceeded: "Vượt thời gian hoạt động",
  pace_distance_exceeded: "Vượt quãng đường đi bộ",
  budget_exceeded: "Vượt hạn mức ngân sách",
  budget_incomplete: "Dự toán chưa đầy đủ",
  weather_hazard_rain: "Cảnh báo mưa lớn",
  weather_hazard_thunderstorm: "Cảnh báo dông sét",
  restricted_area_active: "Khu vực hạn chế",
  restricted_area_unknown: "Khu vực chưa rõ an toàn",
  RULE_OPENING_HOURS: "Ngoài giờ mở cửa",
  RULE_PACE_LIMIT: "Thiếu thời gian di chuyển",
  RULE_INCOMPLETE_BUDGET: "Dự toán chưa đầy đủ",
  RULE_ROUTE_UNVERIFIED: "Chưa xác minh khoảng cách",
  RULE_WEATHER_UNAVAILABLE: "Chưa có dự báo thời tiết"
};

export function ViolationBanner({
  violations,
  validationStatus,
  onSelectSlot,
  defaultExpanded = false,
  maxRoundsExhausted,
  plannerRoundsExhausted,
  plannerRoundsUsed
}: ViolationBannerProps) {
  const [expanded, setExpanded] = useState<boolean>(defaultExpanded);
  const isExhausted = Boolean(maxRoundsExhausted ?? plannerRoundsExhausted);
  if (violations.length === 0 && !isExhausted) {
    return null;
  }

  const hasErrors =
    validationStatus === "invalid" ||
    violations.some((v) => v.severity === "error");

  return (
    <View
      accessibilityRole="alert"
      accessibilityLabel="Cảnh báo vi phạm lịch trình"
      testID="violation-banner"
      style={[styles.container, hasErrors ? styles.errorBorder : styles.warningBorder]}
    >
      {/* 4-Round Exhaustion Notice */}
      {isExhausted && (
        <View style={styles.exhaustedNotice}>
          <ShieldAlert size={20} color={tokens.color.dangerStrong} />
          <Text style={styles.exhaustedNoticeText}>
            Đã chạy tối đa 4 vòng tối ưu — Hiển thị phương án tốt nhất kèm vi phạm còn lại
          </Text>
        </View>
      )}

      {/* Collapsible Header Toggle */}
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded }}
        accessibilityLabel={
          expanded
            ? "Thu gọn danh sách cảnh báo lịch trình"
            : "Mở rộng danh sách cảnh báo lịch trình"
        }
        onPress={() => setExpanded((prev) => !prev)}
        style={styles.headerToggle}
        testID="violation-banner-toggle"
      >
        {hasErrors ? (
          <AlertCircle size={20} color={tokens.color.dangerStrong} />
        ) : (
          <AlertTriangle size={20} color={tokens.color.warningStrong} />
        )}
        <Text style={[styles.headerTitle, hasErrors ? styles.errorTitle : styles.warningTitle]}>
          {hasErrors
            ? `Phát hiện ${violations.length} vi phạm cần lưu ý`
            : `Có ${violations.length} lưu ý về lịch trình`}
        </Text>
        {typeof plannerRoundsUsed === "number" ? (
          <Text style={styles.roundsBadge}>Vòng AI: {plannerRoundsUsed}/4</Text>
        ) : null}
        <View style={[styles.chevronWrap, expanded && styles.chevronWrapExpanded]}>
          <ChevronDown size={18} color={tokens.color.textSecondary} />
        </View>
      </Pressable>

      {/* Expandable Violation Items List */}
      {expanded && violations.length > 0 ? (
        <View style={styles.violationList} testID="violation-banner-list">
          {violations.map((violation, index) => {
            const isError = violation.severity === "error";
            const ruleLabel =
              VIOLATION_RULE_NAMES_VI[violation.rule] || violation.rule;
            const slotRef = violation.slot_ref;

            return (
              <View key={`${violation.rule}-${index}`} style={styles.violationItem}>
                <View style={styles.badgeRow}>
                  <View
                    style={[
                      styles.severityBadge,
                      isError ? styles.errorBadge : styles.warningBadge
                    ]}
                  >
                    <Text
                      style={[
                        styles.severityBadgeText,
                        isError ? styles.errorBadgeText : styles.warningBadgeText
                      ]}
                    >
                      {isError ? "LỖI" : "LƯU Ý"}
                    </Text>
                  </View>
                  <Text style={styles.ruleNameText}>{ruleLabel}</Text>
                </View>

                <Text style={styles.messageText}>{violation.message}</Text>

                {violation.suggestion ? (
                  <View style={styles.suggestionRow}>
                    <Text style={styles.suggestionLabel}>Gợi ý:</Text>
                    <Text style={styles.suggestionText}>{violation.suggestion}</Text>
                  </View>
                ) : null}

                {onSelectSlot && slotRef ? (
                  <Pressable
                    accessibilityRole="button"
                    onPress={() => onSelectSlot(slotRef)}
                    style={styles.jumpSlotBtn}
                  >
                    <Text style={styles.jumpSlotBtnText}>Xem điểm dừng liên quan</Text>
                  </Pressable>
                ) : null}
              </View>
            );
          })}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    backgroundColor: tokens.color.white,
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    gap: 10,
    shadowColor: tokens.color.shadow,
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 6,
    elevation: 2
  },
  errorBorder: {
    borderColor: tokens.color.dangerBorder,
    backgroundColor: tokens.color.dangerSurfacePale
  },
  warningBorder: {
    borderColor: tokens.color.warningBorderSoft,
    backgroundColor: tokens.color.warningSurfacePale
  },
  exhaustedNotice: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: tokens.color.dangerSurfaceStrong,
    borderRadius: 8,
    padding: 10,
    borderWidth: 1,
    borderColor: tokens.color.dangerBorder
  },
  exhaustedNoticeText: {
    flex: 1,
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.dangerDark,
    lineHeight: 18
  },
  headerToggle: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    gap: 8
  },
  headerTitle: {
    flex: 1,
    fontSize: 14,
    fontWeight: "700"
  },
  errorTitle: {
    color: tokens.color.dangerDark
  },
  warningTitle: {
    color: tokens.color.warningText
  },
  roundsBadge: {
    fontSize: 11,
    fontWeight: "600",
    color: tokens.color.muted,
    backgroundColor: tokens.color.primarySoft,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12
  },
  chevronWrap: {
    padding: 2
  },
  chevronWrapExpanded: {
    transform: [{ rotate: "180deg" }]
  },
  violationList: {
    gap: 10
  },
  violationItem: {
    backgroundColor: tokens.color.white,
    borderRadius: 10,
    padding: 10,
    gap: 6,
    borderWidth: 1,
    borderColor: tokens.color.borderLight
  },
  badgeRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8
  },
  severityBadge: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4
  },
  errorBadge: {
    backgroundColor: tokens.color.dangerSurfaceStrong
  },
  warningBadge: {
    backgroundColor: tokens.color.warningSurfaceDeep
  },
  severityBadgeText: {
    fontSize: 10,
    fontWeight: "800"
  },
  errorBadgeText: {
    color: tokens.color.dangerStrong
  },
  warningBadgeText: {
    color: tokens.color.warningStrong
  },
  ruleNameText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.textDark
  },
  messageText: {
    fontSize: 13,
    color: tokens.color.textGray,
    lineHeight: 18
  },
  suggestionRow: {
    flexDirection: "row",
    gap: 4,
    backgroundColor: tokens.color.surfaceSoft,
    padding: 6,
    borderRadius: 6
  },
  suggestionLabel: {
    fontSize: 11,
    fontWeight: "700",
    color: tokens.color.textSecondary
  },
  suggestionText: {
    flex: 1,
    fontSize: 11,
    color: tokens.color.textSecondary,
    lineHeight: 16
  },
  jumpSlotBtn: {
    alignSelf: "flex-start",
    paddingVertical: 4,
    paddingHorizontal: 8,
    borderRadius: 6,
    backgroundColor: tokens.color.primarySoft
  },
  jumpSlotBtnText: {
    fontSize: 11,
    fontWeight: "700",
    color: tokens.color.indigoText
  }
});
