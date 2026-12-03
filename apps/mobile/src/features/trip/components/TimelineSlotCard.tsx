import { Pressable, StyleSheet, Text, View } from "react-native";
import {
  BadgeCheck,
  Check,
  ChevronRight,
  Clock,
  Database,
  FileText,
  Home,
  Lock,
  MapPin,
  Pencil,
  RefreshCw,
  Sun,
  Wallet
} from "lucide-react-native";
import type {
  PoiDisplayInfo,
  SlotContract,
  ViolationContract
} from "../models/itineraryContracts";
import { formatVnd, getCategoryLabelVi } from "../models/itineraryContracts";
import { describeRule, groupByRule } from "../models/violationCopy";
import { tokens } from "../../../theme/tokens";

interface TimelineSlotCardProps {
  slot: SlotContract;
  orderNumber: number;
  poi?: PoiDisplayInfo | null;
  violations: ViolationContract[];
  onOpenDetail: (poi: PoiDisplayInfo) => void;
  isSelected?: boolean;
  onFocusMap?: (slotId: string) => void;
  onEdit?: (slotId: string) => void;
  onReplacePoi?: (slotId: string) => void;
  onToggleComplete?: (slotId: string, completed: boolean) => void;
  isCompleted?: boolean;
  hasRestrictionFinding?: boolean;
}

function buildFallbackPoiFromSlot(slot: SlotContract): PoiDisplayInfo {
  return {
    poi_id: slot.poi_id,
    destination_id: slot.destination_id,
    name_vi: slot.poi_name || slot.poi_id,
    name_en: "",
    category: "sightseeing",
    lat: Number.NaN,
    lon: Number.NaN,
    opening_hours: slot.opening_hours,
    opening_hours_status: slot.opening_hours_status,
    ticket_price_vnd: slot.price_status === "verified" ? slot.cost_vnd : null,
    price_status: slot.price_status,
    avg_visit_minutes: null,
    tags: [],
    source_url: slot.cost_source,
    license: null,
    verified_at: ""
  };
}

function formatSourceSummary(rawSource: string): string {
  const trimmed = rawSource.trim();
  if (!trimmed) return "Dữ liệu điểm đến";
  if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
    try {
      const host = new URL(trimmed).hostname.replace(/^www\./, "");
      if (host === "vi.wikipedia.org" || host === "en.wikipedia.org") {
        return "Wikipedia";
      }
      if (host === "en.wikivoyage.org") {
        return "Wikivoyage";
      }
      return host;
    } catch {
      return "Nguồn xác minh";
    }
  }
  return trimmed;
}

const LODGING_ROLE_LABELS: Partial<Record<NonNullable<SlotContract["slot_role"]>, string>> = {
  lodging_checkin: "Nhận phòng",
  lodging_luggage_dropoff: "Gửi hành lý",
  lodging_departure: "Xuất phát",
  lodging_return: "Về chỗ nghỉ",
  lodging_checkout: "Trả phòng"
};

export function TimelineSlotCard({
  slot,
  orderNumber,
  poi,
  violations,
  onOpenDetail,
  isSelected = false,
  onFocusMap,
  onEdit,
  onReplacePoi,
  onToggleComplete,
  isCompleted = false,
  hasRestrictionFinding = false
}: TimelineSlotCardProps) {
  const resolvedPoi = poi ?? buildFallbackPoiFromSlot(slot);
  const isHoursVerified =
    slot.opening_hours_status === "verified" && slot.opening_hours !== null;
  const isPriceVerified =
    slot.price_status === "verified" && slot.cost_vnd !== null;

  const titleVi = poi?.name_vi || slot.poi_name || slot.poi_id;
  const categoryVi = getCategoryLabelVi(poi?.category || "sightseeing");
  const roleLabel = slot.slot_role ? LODGING_ROLE_LABELS[slot.slot_role] : undefined;

  const slotViolations = violations.filter((v) => v.slot_ref === slot.slot_id);
  const hasRestrictionViolation = slotViolations.some((v) => v.rule === "restricted_area_active");
  const showReviewerRestriction = hasRestrictionFinding && !hasRestrictionViolation;
  const hasErrors = slotViolations.some((v) => v.severity === "error") || hasRestrictionFinding;

  const verifiedAt = poi?.verified_at || null;
  const rawSource = slot.cost_source || poi?.source_url || "data/destinations";
  const sourceSummary = formatSourceSummary(rawSource);
  const openDetail = () => onOpenDetail(resolvedPoi);

  return (
    <View
      accessibilityState={{ selected: Boolean(isSelected) }}
      style={[
        styles.card,
        isSelected && styles.cardSelected,
        hasErrors && styles.cardErrorBorder
      ]}
      testID="timeline-slot-card"
    >
      {/* Time rail: start / connector / end */}
      <View
        accessibilityLabel={`Từ ${slot.start_time} đến ${slot.end_time}`}
        style={[styles.rail, isSelected && styles.railSelected]}
      >
        <Text style={styles.railStart}>{slot.start_time}</Text>
        <View style={styles.railLine} />
        <Text style={styles.railEnd}>{slot.end_time}</Text>
      </View>

      <View style={styles.main}>
        <Pressable
          accessibilityLabel={`Mở thông tin chi tiết ${titleVi}`}
          accessibilityRole="button"
          onPress={openDetail}
          style={[styles.summaryPress, onToggleComplete && styles.summaryPressWithCheck]}
          testID={`slot-card-detail-press-${slot.slot_id}`}
        >
          <View style={styles.titleRow}>
            <View style={[styles.orderBadge, isSelected && styles.orderBadgeSelected]}>
              <Text style={styles.orderText}>#{orderNumber}</Text>
            </View>
            <Text
              numberOfLines={2}
              style={[styles.poiTitle, isCompleted && styles.poiTitleCompleted]}
            >
              {titleVi}
            </Text>
          </View>

          <View style={styles.tagRow}>
            <View style={styles.tag}>
              <Text style={styles.tagText}>{categoryVi}</Text>
            </View>
            {roleLabel ? (
              <View style={[styles.tag, styles.roleTag]}>
                <Text
                  style={[styles.tagText, styles.roleTagText]}
                  testID={`slot-role-badge-${slot.slot_id}`}
                >
                  {roleLabel}
                </Text>
              </View>
            ) : null}
            <View style={[styles.tag, slot.is_outdoor ? styles.envOutdoor : styles.envIndoor]}>
              {slot.is_outdoor ? (
                <Sun size={11} color={tokens.color.warningText} />
              ) : (
                <Home size={11} color={tokens.color.violet} />
              )}
              <Text style={[styles.tagText, slot.is_outdoor ? styles.textOutdoor : styles.textIndoor]}>
                {slot.is_outdoor ? "Ngoài trời" : "Trong nhà"}
              </Text>
            </View>
          </View>

          {/* Facts: verified values carry a check; unverified values stay explicit */}
          <View style={styles.factRow}>
            <View
              accessibilityLabel={
                isHoursVerified
                  ? `Giờ mở cửa ${slot.opening_hours}, đã xác minh`
                  : "Giờ mở cửa chưa xác minh"
              }
              style={[styles.fact, !isHoursVerified && styles.factUnverified]}
            >
              <Clock size={12} color={isHoursVerified ? tokens.color.muted : tokens.color.warningStrong} />
              <Text style={[styles.factText, !isHoursVerified && styles.factTextUnverified]}>
                {isHoursVerified ? slot.opening_hours : "Giờ mở cửa chưa xác minh"}
              </Text>
              {isHoursVerified ? <BadgeCheck size={13} color={tokens.color.successStrong} /> : null}
            </View>
            <View
              accessibilityLabel={
                isPriceVerified
                  ? `Chi phí ${formatVnd(slot.cost_vnd)}, đã xác minh`
                  : "Chi phí chưa xác minh"
              }
              style={[styles.fact, !isPriceVerified && styles.factUnverified]}
            >
              <Wallet size={12} color={isPriceVerified ? tokens.color.muted : tokens.color.warningStrong} />
              <Text style={[styles.factText, !isPriceVerified && styles.factTextUnverified]}>
                {isPriceVerified ? formatVnd(slot.cost_vnd) : "Chưa xác minh giá"}
              </Text>
              {isPriceVerified ? <BadgeCheck size={13} color={tokens.color.successStrong} /> : null}
            </View>
          </View>

          {slot.note ? (
            <View style={styles.noteBox}>
              <FileText size={12} color={tokens.color.muted} />
              <Text style={styles.noteText}>{slot.note}</Text>
            </View>
          ) : null}

          <View style={styles.sourceRow}>
            <Database size={11} color={tokens.color.muted} />
            <Text numberOfLines={1} style={styles.sourceText}>
              {sourceSummary}
            </Text>
            <Text style={styles.sourceText}>·</Text>
            <Text style={styles.sourceText}>Kiểm tra: {verifiedAt ?? "Chưa xác minh"}</Text>
          </View>
        </Pressable>

        {onToggleComplete ? (
          <Pressable
            accessibilityLabel={isCompleted ? `${titleVi} đã hoàn tất` : `Đánh dấu đã đi ${titleVi}`}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: isCompleted }}
            onPress={() => onToggleComplete(slot.slot_id, !isCompleted)}
            style={styles.checkHit}
            testID={`slot-complete-btn-${slot.slot_id}`}
          >
            <View style={[styles.checkCircle, isCompleted && styles.checkCircleOn]}>
              {isCompleted ? <Check size={16} color={tokens.color.white} strokeWidth={3} /> : null}
            </View>
          </Pressable>
        ) : null}

        {/* Inline slot findings: Vietnamese rule copy only, one line per rule */}
        {showReviewerRestriction ? (() => {
          const { Icon, title, hint } = describeRule("restricted_area_active");
          return (
            <View
              key="inline-v-reviewer-restriction"
              style={[styles.inlineViolationBox, styles.inlineViolationError]}
              testID={`slot-restriction-badge-${slot.slot_id}`}
            >
              <View style={styles.inlineViolationHeader}>
                <Icon size={14} color={tokens.color.danger} />
                <Text style={[styles.inlineViolationTitle, styles.textError]}>{title}</Text>
              </View>
              <Text style={styles.inlineViolationMessage}>{hint}</Text>
            </View>
          );
        })() : null}
        {groupByRule(slotViolations).map((group) => {
          const { Icon, title, hint } = group.copy;
          const isError = group.tone === "danger";
          return (
            <View
              key={`inline-v-${group.rule}`}
              style={[styles.inlineViolationBox, isError ? styles.inlineViolationError : styles.inlineViolationWarning]}
            >
              <View style={styles.inlineViolationHeader}>
                <Icon size={14} color={isError ? tokens.color.danger : tokens.color.warningText} />
                <Text style={[styles.inlineViolationTitle, isError ? styles.textError : styles.textWarning]}>{title}</Text>
              </View>
              <Text style={styles.inlineViolationMessage}>{hint}</Text>
            </View>
          );
        })}

        <View style={styles.actionsRow}>
          {onEdit ? (
            <Pressable
              accessibilityLabel={isCompleted ? `${titleVi} đã hoàn tất` : `Chỉnh sửa ${titleVi}`}
              accessibilityRole="button"
              accessibilityState={{ disabled: isCompleted }}
              disabled={isCompleted}
              onPress={() => onEdit(slot.slot_id)}
              style={({ pressed }) => [styles.iconButton, pressed && styles.iconButtonPressed]}
              testID={`slot-edit-btn-${slot.slot_id}`}
            >
              {isCompleted ? (
                <Lock size={17} color={tokens.color.mutedStrong} />
              ) : (
                <Pencil size={17} color={tokens.color.primary} />
              )}
            </Pressable>
          ) : null}
          {onReplacePoi && !isCompleted ? (
            <Pressable
              accessibilityLabel={`Đổi địa điểm ${titleVi}`}
              accessibilityRole="button"
              onPress={() => onReplacePoi(slot.slot_id)}
              style={({ pressed }) => [styles.iconButton, pressed && styles.iconButtonPressed]}
              testID={`slot-replace-poi-btn-${slot.slot_id}`}
            >
              <RefreshCw size={17} color={tokens.color.primary} />
            </Pressable>
          ) : null}
          {onFocusMap ? (
            <Pressable
              accessibilityLabel="Xem trên bản đồ"
              accessibilityRole="button"
              accessibilityState={{ selected: isSelected }}
              onPress={() => onFocusMap(slot.slot_id)}
              style={({ pressed }) => [
                styles.iconButton,
                isSelected && styles.iconButtonMapActive,
                pressed && styles.iconButtonPressed
              ]}
              testID={`slot-focus-map-btn-${slot.slot_id}`}
            >
              <MapPin size={17} color={isSelected ? tokens.color.accentStrong : tokens.color.primary} />
            </Pressable>
          ) : null}

          <Pressable
            accessibilityLabel={`Xem chi tiết ${titleVi}`}
            accessibilityRole="button"
            onPress={openDetail}
            style={styles.detailButton}
          >
            <Text style={styles.detailButtonText}>Chi tiết</Text>
            <ChevronRight size={15} color={tokens.color.primary} />
          </Pressable>
        </View>
      </View>
    </View>
  );
}

const RAIL_WIDTH = 62;
const CHECK_SIZE = 30;

const styles = StyleSheet.create({
  card: {
    flexDirection: "row",
    backgroundColor: tokens.color.white,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: tokens.color.borderStrong,
    overflow: "hidden",
    shadowColor: tokens.color.shadow,
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 1
  },
  cardSelected: {
    borderColor: tokens.color.accentStrong,
    borderWidth: 2,
    backgroundColor: tokens.color.surfacePinkSoft,
    shadowColor: tokens.color.accentStrong,
    shadowOpacity: 0.1,
    elevation: 3
  },
  cardErrorBorder: {
    borderColor: tokens.color.dangerBorder
  },
  rail: {
    width: RAIL_WIDTH,
    alignItems: "center",
    gap: 4,
    paddingTop: 14,
    paddingBottom: 12,
    backgroundColor: tokens.color.subtle,
    borderRightWidth: 1,
    borderRightColor: tokens.color.borderSubtle
  },
  railSelected: {
    backgroundColor: tokens.color.surfacePink
  },
  railStart: {
    fontSize: 13,
    fontWeight: "800",
    color: tokens.color.textStrong
  },
  railLine: {
    flex: 1,
    minHeight: 18,
    width: 2,
    borderRadius: 1,
    backgroundColor: tokens.color.border
  },
  railEnd: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.muted
  },
  main: {
    flex: 1,
    minWidth: 0,
    paddingTop: 12,
    paddingHorizontal: 12,
    paddingBottom: 6,
    gap: 8
  },
  summaryPress: {
    gap: 8
  },
  summaryPressWithCheck: {
    paddingRight: CHECK_SIZE + 10
  },
  titleRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 8
  },
  orderBadge: {
    backgroundColor: tokens.color.primary,
    borderRadius: 8,
    paddingHorizontal: 7,
    paddingVertical: 2,
    marginTop: 1
  },
  orderBadgeSelected: {
    backgroundColor: tokens.color.accentStrong
  },
  orderText: {
    color: tokens.color.white,
    fontSize: 12,
    fontWeight: "800"
  },
  poiTitle: {
    flex: 1,
    minWidth: 0,
    fontSize: 16,
    lineHeight: 21,
    fontWeight: "800",
    color: tokens.color.textStrong
  },
  poiTitleCompleted: {
    color: tokens.color.muted
  },
  tagRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 5
  },
  tag: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: tokens.color.primarySoft,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 6
  },
  tagText: {
    fontSize: 11,
    fontWeight: "600",
    color: tokens.color.primary
  },
  roleTag: {
    backgroundColor: tokens.color.borderIndigo
  },
  roleTagText: {
    color: tokens.color.violet
  },
  envOutdoor: {
    backgroundColor: tokens.color.warningSurfaceDeep
  },
  envIndoor: {
    backgroundColor: tokens.color.primarySoft
  },
  textOutdoor: {
    color: tokens.color.warningText
  },
  textIndoor: {
    color: tokens.color.violet
  },
  factRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6
  },
  fact: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    backgroundColor: tokens.color.surfaceSoft,
    borderWidth: 1,
    borderColor: tokens.color.borderSubtle,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 9,
    paddingVertical: 4,
    maxWidth: "100%"
  },
  factUnverified: {
    backgroundColor: tokens.color.warningSurface,
    borderColor: tokens.color.warningBorderSoft
  },
  factText: {
    flexShrink: 1,
    fontSize: 12,
    fontWeight: "600",
    color: tokens.color.textGray
  },
  factTextUnverified: {
    color: tokens.color.warningText
  },
  noteBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: tokens.color.surfaceSoft,
    padding: 8,
    borderRadius: 8
  },
  noteText: {
    flex: 1,
    fontSize: 12,
    color: tokens.color.textSecondary,
    fontStyle: "italic"
  },
  sourceRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    minWidth: 0
  },
  sourceText: {
    flexShrink: 1,
    fontSize: 11,
    color: tokens.color.muted
  },
  checkHit: {
    position: "absolute",
    top: 4,
    right: 2,
    width: 48,
    height: 48,
    alignItems: "center",
    justifyContent: "center"
  },
  checkCircle: {
    width: CHECK_SIZE,
    height: CHECK_SIZE,
    borderRadius: CHECK_SIZE / 2,
    borderWidth: 2,
    borderColor: tokens.color.borderStrong,
    backgroundColor: tokens.color.white,
    alignItems: "center",
    justifyContent: "center"
  },
  checkCircleOn: {
    backgroundColor: tokens.color.success,
    borderColor: tokens.color.success
  },
  inlineViolationBox: {
    borderRadius: 8,
    padding: 8,
    gap: 4,
    borderWidth: 1
  },
  inlineViolationError: {
    backgroundColor: tokens.color.dangerSurface,
    borderColor: tokens.color.dangerBorderSoft
  },
  inlineViolationWarning: {
    backgroundColor: tokens.color.warningSurface,
    borderColor: tokens.color.warningBorderSoft
  },
  inlineViolationHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4
  },
  inlineViolationTitle: {
    fontSize: 12,
    fontWeight: "700"
  },
  textError: {
    color: tokens.color.dangerStrong
  },
  textWarning: {
    color: tokens.color.warningText
  },
  inlineViolationMessage: {
    fontSize: 12,
    color: tokens.color.textGray,
    lineHeight: 16
  },
  actionsRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 2,
    marginLeft: -8
  },
  iconButton: {
    width: 44,
    height: 44,
    borderRadius: 10,
    alignItems: "center",
    justifyContent: "center"
  },
  iconButtonPressed: {
    backgroundColor: tokens.color.primarySoft
  },
  iconButtonMapActive: {
    backgroundColor: tokens.color.surfacePink
  },
  detailButton: {
    minHeight: 44,
    marginLeft: "auto",
    flexDirection: "row",
    alignItems: "center",
    gap: 2,
    paddingLeft: 8
  },
  detailButtonText: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.primary
  }
});
