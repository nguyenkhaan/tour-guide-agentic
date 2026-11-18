import { StyleSheet, Text, View } from "react-native";
import { AlertTriangle, CheckCircle, Clock, Footprints, Landmark, MapPin } from "lucide-react-native";
import type { ValidationSummaryContract } from "../models/itineraryContracts";
import {
  formatKnownTotalShort,
  formatKnownTotalVnd,
  formatVnd,
  formatWalkingKmLabel
} from "../models/itineraryContracts";
import { tokens } from "../../../theme/tokens";

interface CostSummaryCardProps {
  summary: ValidationSummaryContract;
  activeDayNumber: number;
  totalStops: number;
}

export function CostSummaryCard({
  summary,
  activeDayNumber,
  totalStops
}: CostSummaryCardProps) {
  const rawActivityMinutes: number | undefined =
    summary.total_activity_minutes[activeDayNumber];
  const activityLabel =
    typeof rawActivityMinutes === "number"
      ? `${Math.round((rawActivityMinutes / 60) * 10) / 10}h`
      : "Chưa rõ";
  const walkingLabel = formatWalkingKmLabel(
    summary.total_walking_distance_m[activeDayNumber],
    summary.unverified_walking_legs
  );

  return (
    <View style={styles.card} testID="cost-summary-card">
      {/* 4-column quick stats */}
      <View style={styles.statsGrid}>
        <View style={styles.statCol}>
          <MapPin size={18} color={tokens.color.primary} />
          <Text style={styles.statValue}>{totalStops}</Text>
          <Text style={styles.statLabel}>Điểm dừng</Text>
        </View>

        <View style={styles.statCol}>
          <Clock size={18} color={tokens.color.primary} />
          <Text style={styles.statValue}>{activityLabel}</Text>
          <Text style={styles.statLabel}>Thời gian</Text>
        </View>

        <View style={styles.statCol}>
          <Footprints size={18} color={tokens.color.primary} />
          <Text style={styles.statValue}>{walkingLabel}</Text>
          <Text style={styles.statLabel}>Đi bộ</Text>
        </View>

        <View style={styles.statCol}>
          <Landmark size={18} color={tokens.color.primary} />
          <Text style={styles.statValue}>
            {formatKnownTotalShort(summary.total_cost_vnd, summary.has_incomplete_budget)}
          </Text>
          <Text style={styles.statLabel}>Vé/Chi phí</Text>
        </View>
      </View>

      <View style={styles.divider} />

      {/* Budget & Cost Truthfulness Section */}
      <View style={styles.budgetRow}>
        <Text style={styles.costTitle}>Tổng chi đã biết:</Text>
        <Text style={styles.costAmount}>
          {formatKnownTotalVnd(summary.total_cost_vnd, summary.has_incomplete_budget)}
        </Text>
      </View>

      {summary.budget_limit_vnd ? (
        <View style={styles.budgetLimitRow}>
          <Text style={styles.budgetLimitText}>
            Ngân sách dự kiến: {formatVnd(summary.budget_limit_vnd)}
          </Text>
        </View>
      ) : null}

      {summary.has_incomplete_budget ? (
        <View
          accessibilityRole="alert"
          accessibilityLabel="Dự toán chưa đầy đủ"
          style={styles.incompleteWarningBadge}
        >
          <AlertTriangle size={18} color={tokens.color.warningText} />
          <Text style={styles.incompleteWarningText}>
            Dự toán chưa đầy đủ (có khoản chi chưa xác minh giá)
          </Text>
        </View>
      ) : summary.budget_limit_vnd &&
        summary.total_cost_vnd <= summary.budget_limit_vnd ? (
        <View style={styles.budgetOkBadge}>
          <CheckCircle size={16} color={tokens.color.success} />
          <Text style={styles.budgetOkText}>Trong hạn mức ngân sách</Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: tokens.color.white,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: tokens.color.borderStrong,
    shadowColor: tokens.color.shadow,
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 6,
    elevation: 2
  },
  statsGrid: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center"
  },
  statCol: {
    flex: 1,
    alignItems: "center",
    gap: 4
  },
  statValue: {
    fontSize: 16,
    fontWeight: "700",
    color: tokens.color.textStrong
  },
  statLabel: {
    fontSize: 12,
    color: tokens.color.muted
  },
  divider: {
    height: 1,
    backgroundColor: tokens.color.surfaceMuted,
    marginVertical: 12
  },
  budgetRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8
  },
  costTitle: {
    fontSize: 14,
    color: tokens.color.textTertiary,
    fontWeight: "500"
  },
  costAmount: {
    fontSize: 16,
    fontWeight: "800",
    color: tokens.color.primary
  },
  budgetLimitRow: {
    marginTop: 4
  },
  budgetLimitText: {
    fontSize: 12,
    color: tokens.color.muted
  },
  incompleteWarningBadge: {
    marginTop: 10,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: tokens.color.warningSurface,
    borderColor: tokens.color.warningBorderSoft,
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 8
  },
  incompleteWarningText: {
    flex: 1,
    fontSize: 12,
    fontWeight: "600",
    color: tokens.color.warningText,
    lineHeight: 18
  },
  budgetOkBadge: {
    marginTop: 8,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: tokens.color.successSurface,
    borderColor: tokens.color.successBorder,
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6
  },
  budgetOkText: {
    fontSize: 12,
    fontWeight: "600",
    color: tokens.color.success
  }
});
