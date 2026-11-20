import { useEffect, useState } from "react";
import { Image, Pressable, StyleSheet, Text, View } from "react-native";
import {
  Camera,
  Check,
  ChevronRight,
  Clock,
  Compass,
  FileText,
  Home,
  Landmark,
  MapPin,
  Pencil,
  RefreshCw,
  Sun,
  Tag,
  TreePine,
  Utensils,
  Waves
} from "lucide-react-native";
import type {
  PoiDisplayInfo,
  SlotContract,
  ViolationContract
} from "../models/itineraryContracts";
import {
  formatVnd,
  getCategoryLabelVi,
  isPoiImageVerified
} from "../models/itineraryContracts";
import { groupByRule } from "../models/violationCopy";
import { tokens } from "../../../theme/tokens";
import { remoteImageSource } from "../../../components/remoteImageSource";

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

function getCategoryTileStyle(category: string): {
  bg: string;
  fg: string;
} {
  switch (category) {
    case "restaurant":
    case "food":
      return { bg: tokens.color.warningSurfaceDeep, fg: tokens.color.warningText };
    case "accommodation":
      return { bg: tokens.color.primarySoft, fg: tokens.color.violet };
    case "nature":
      return { bg: tokens.color.successSurface, fg: tokens.color.emerald };
    case "beach":
      return { bg: tokens.color.infoSurfaceBright, fg: tokens.color.ocean };
    case "culture":
      return { bg: tokens.color.accentSurface, fg: tokens.color.purple };
    default:
      return { bg: tokens.color.primarySoft, fg: tokens.color.primary };
  }
}

function CategoryTileIcon({ category, color }: { category: string; color: string }) {
  switch (category) {
    case "restaurant":
    case "food":
      return <Utensils size={20} color={color} />;
    case "accommodation":
      return <Home size={20} color={color} />;
    case "nature":
      return <TreePine size={20} color={color} />;
    case "beach":
      return <Waves size={20} color={color} />;
    case "culture":
      return <Landmark size={20} color={color} />;
    default:
      return <Camera size={20} color={color} />;
  }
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
  isCompleted = false
}: TimelineSlotCardProps) {
  const resolvedPoi = poi ?? buildFallbackPoiFromSlot(slot);
  const isHoursVerified =
    slot.opening_hours_status === "verified" && slot.opening_hours !== null;
  const isPriceVerified =
    slot.price_status === "verified" && slot.cost_vnd !== null;

  const titleVi = poi?.name_vi || slot.poi_name || slot.poi_id;
  const category = poi?.category || "sightseeing";
  const categoryVi = getCategoryLabelVi(category);
  const roleLabel = slot.slot_role ? LODGING_ROLE_LABELS[slot.slot_role] : undefined;
  const tileStyle = getCategoryTileStyle(category);
  const [imageLoadFailed, setImageLoadFailed] = useState(false);

  useEffect(() => {
    setImageLoadFailed(false);
  }, [poi?.poi_id, poi?.imageUrl]);

  const verifiedImageUrl =
    isPoiImageVerified(poi) && !imageLoadFailed ? poi.imageUrl : null;

  const slotViolations = violations.filter((v) => v.slot_ref === slot.slot_id);
  const hasErrors = slotViolations.some((v) => v.severity === "error");

  const verifiedAt = poi?.verified_at || null;
  const rawSource = slot.cost_source || poi?.source_url || "data/destinations";
  const sourceSummary = formatSourceSummary(rawSource);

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
      <Pressable
        accessibilityLabel={`Mở thông tin chi tiết ${titleVi}`}
        accessibilityRole="button"
        onPress={() => onOpenDetail(resolvedPoi)}
        style={styles.cardSummaryPress}
        testID={`slot-card-detail-press-${slot.slot_id}`}
      >
        {/* Top Header: Order Number, Time Window, and Indoor/Outdoor Badge */}
        <View style={styles.headerRow}>
        <View style={[styles.orderBadge, isSelected && styles.orderBadgeSelected]}>
          <Text style={styles.orderText}>#{orderNumber}</Text>
        </View>

        <View style={styles.timeBadge}>
          <Clock size={13} color={tokens.color.textSecondary} />
          <Text style={styles.timeText}>
            {slot.start_time} - {slot.end_time}
          </Text>
        </View>

        <View
          style={[
            styles.environmentBadge,
            slot.is_outdoor ? styles.badgeOutdoor : styles.badgeIndoor
          ]}
        >
          {slot.is_outdoor ? (
            <Sun size={12} color={tokens.color.warningStrong} />
          ) : (
            <Home size={12} color={tokens.color.violet} />
          )}
          <Text
            style={[
              styles.environmentText,
              slot.is_outdoor ? styles.textOutdoor : styles.textIndoor
            ]}
          >
            {slot.is_outdoor ? "Ngoài trời" : "Trong nhà"}
          </Text>
        </View>
      </View>

      {/* Main Content Row: Left Media Thumbnail / Category Tile + Title & Category */}
      <View style={styles.heroRow}>
        {verifiedImageUrl ? (
          <Image
            accessibilityLabel={titleVi}
            onError={() => setImageLoadFailed(true)}
            resizeMode="cover"
            source={remoteImageSource(verifiedImageUrl)}
            style={styles.poiThumbnail}
          />
        ) : (
          <View style={[styles.categoryTile, { backgroundColor: tileStyle.bg }]}>
            <CategoryTileIcon category={category} color={tileStyle.fg} />
          </View>
        )}

        <View style={styles.titleCol}>
          <Text style={styles.poiTitle}>{titleVi}</Text>
          <View style={styles.categoryBadges}>
            <View style={styles.categoryBadge}>
              <Tag size={11} color={tokens.color.primary} />
              <Text style={styles.categoryText}>{categoryVi}</Text>
            </View>
            {roleLabel ? (
              <View style={styles.categoryBadge}>
                <Text style={styles.categoryText} testID={`slot-role-badge-${slot.slot_id}`}>{roleLabel}</Text>
              </View>
            ) : null}
          </View>
        </View>
      </View>

      {/* Opening Hours Section */}
      <View style={styles.metaRow}>
        <Clock size={14} color={tokens.color.muted} />
        <Text style={styles.metaLabel}>Giờ mở cửa:</Text>
        <Text
          style={[
            styles.metaValue,
            !isHoursVerified && styles.unverifiedMetaValue
          ]}
        >
          {isHoursVerified ? slot.opening_hours : "Chưa xác minh"}
        </Text>
        {isHoursVerified ? <View style={[styles.statusPill, styles.statusPillVerified]}><Text style={[styles.statusPillText, styles.statusTextVerified]}>Đã xác minh</Text></View> : null}
      </View>

      {/* Cost / Price Section */}
      <View style={styles.metaRow}>
        <Compass size={14} color={tokens.color.muted} />
        <Text style={styles.metaLabel}>Chi phí:</Text>
        <Text
          style={[
            styles.costValue,
            !isPriceVerified && styles.unverifiedCostValue
          ]}
        >
          {isPriceVerified ? formatVnd(slot.cost_vnd) : "Chưa xác minh giá"}
        </Text>
        <View style={[styles.statusPill, isPriceVerified ? styles.statusPillVerified : styles.statusPillUnverified]}>
          <Text style={[styles.statusPillText, isPriceVerified ? styles.statusTextVerified : styles.statusTextUnverified]}>{isPriceVerified ? "Đã xác minh" : "Chưa xác minh"}</Text>
        </View>
      </View>

      {/* Source attribution & Verification Date */}
      <View style={styles.sourceFooter}>
        <Text style={styles.sourceText} numberOfLines={1}>
          Nguồn: {sourceSummary}
        </Text>
        <Text style={styles.dateText}>
          Kiểm tra: {verifiedAt ?? "Chưa xác minh"}
        </Text>
      </View>

        {/* Note if present */}
        {slot.note ? (
          <View style={styles.noteBox}>
            <FileText size={12} color={tokens.color.muted} />
            <Text style={styles.noteText}>{slot.note}</Text>
          </View>
        ) : null}
      </Pressable>

      {/* Inline slot findings: Vietnamese rule copy only, one line per rule */}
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

      {/* Actions Row: Edit, Replace POI, Focus on Map & View POI Details */}
      <View style={styles.actionsRow}>
        {onToggleComplete ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={isCompleted ? `${titleVi} đã hoàn tất` : `Đánh dấu đã đi ${titleVi}`}
            onPress={() => onToggleComplete(slot.slot_id, !isCompleted)}
            style={styles.completeButton}
            testID={`slot-complete-btn-${slot.slot_id}`}
          >
            <Check size={14} color={isCompleted ? tokens.color.success : tokens.color.primary} />
            <Text style={[styles.editButtonText, isCompleted && styles.completeButtonText]}>{isCompleted ? "Đã đi" : "Đánh dấu đã đi"}</Text>
          </Pressable>
        ) : null}
        {onEdit ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={isCompleted ? `${titleVi} đã hoàn tất` : `Chỉnh sửa ${titleVi}`}
            disabled={isCompleted}
            onPress={() => onEdit(slot.slot_id)}
            style={[styles.editButton, isCompleted && styles.editButtonDisabled]}
            testID={`slot-edit-btn-${slot.slot_id}`}
          >
            <Pencil size={14} color={isCompleted ? tokens.color.muted : tokens.color.primary} />
            <Text style={[styles.editButtonText, isCompleted && styles.editButtonTextDisabled]}>
              {isCompleted ? "Đã hoàn tất" : "Chỉnh sửa"}
            </Text>
          </Pressable>
        ) : null}
        {onReplacePoi && !isCompleted ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Đổi địa điểm ${titleVi}`}
            onPress={() => onReplacePoi(slot.slot_id)}
            style={styles.editButton}
            testID={`slot-replace-poi-btn-${slot.slot_id}`}
          >
            <RefreshCw size={14} color={tokens.color.primary} />
            <Text style={styles.editButtonText}>Đổi địa điểm</Text>
          </Pressable>
        ) : null}
        {onFocusMap ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Xem trên bản đồ"
            onPress={() => onFocusMap(slot.slot_id)}
            style={styles.focusMapButton}
            testID={`slot-focus-map-btn-${slot.slot_id}`}
          >
            <MapPin size={14} color={isSelected ? tokens.color.accentStrong : tokens.color.primary} />
            <Text
              style={[
                styles.focusMapButtonText,
                isSelected && styles.focusMapButtonTextSelected
              ]}
            >
              Định vị
            </Text>
          </Pressable>
        ) : null}

        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Xem chi tiết ${titleVi}`}
          onPress={() => onOpenDetail(resolvedPoi)}
          style={styles.detailButton}
        >
          <Text style={styles.detailButtonText}>Xem chi tiết</Text>
          <ChevronRight size={15} color={tokens.color.primary} />
        </Pressable>
      </View>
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
    gap: 10,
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
  cardSummaryPress: {
    gap: 10
  },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    flexWrap: "wrap"
  },
  orderBadge: {
    backgroundColor: tokens.color.primary,
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 3
  },
  orderBadgeSelected: {
    backgroundColor: tokens.color.accentStrong
  },
  orderText: {
    color: tokens.color.white,
    fontSize: 12,
    fontWeight: "800"
  },
  timeBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: tokens.color.surfaceMuted,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8
  },
  timeText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.textGray
  },
  environmentBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8
  },
  badgeOutdoor: {
    backgroundColor: tokens.color.warningSurfaceDeep
  },
  badgeIndoor: {
    backgroundColor: tokens.color.primarySoft
  },
  environmentText: {
    fontSize: 11,
    fontWeight: "700"
  },
  textOutdoor: {
    color: tokens.color.warningText
  },
  textIndoor: {
    color: tokens.color.violet
  },
  heroRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12
  },
  poiThumbnail: {
    width: 56,
    height: 56,
    borderRadius: 12,
    backgroundColor: tokens.color.borderLight
  },
  categoryTile: {
    width: 56,
    height: 56,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center"
  },
  titleCol: {
    flex: 1,
    gap: 5
  },
  poiTitle: {
    fontSize: 16,
    fontWeight: "800",
    color: tokens.color.textStrong
  },
  categoryBadges: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 5
  },
  categoryBadge: {
    alignSelf: "flex-start",
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: tokens.color.primarySoft,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6
  },
  categoryText: {
    fontSize: 11,
    fontWeight: "600",
    color: tokens.color.primary
  },
  metaRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    flexWrap: "wrap"
  },
  metaLabel: {
    fontSize: 13,
    color: tokens.color.muted
  },
  metaValue: {
    fontSize: 13,
    fontWeight: "600",
    color: tokens.color.textStrong
  },
  unverifiedMetaValue: {
    color: tokens.color.warningStrong,
    fontWeight: "600"
  },
  costValue: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.primary
  },
  unverifiedCostValue: {
    color: tokens.color.warningStrong
  },
  statusPill: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4
  },
  statusPillVerified: {
    backgroundColor: tokens.color.successSurface
  },
  statusPillUnverified: {
    backgroundColor: tokens.color.warningSurface
  },
  statusPillText: {
    fontSize: 10,
    fontWeight: "700"
  },
  statusTextVerified: {
    color: tokens.color.successStrong
  },
  statusTextUnverified: {
    color: tokens.color.warningStrong
  },
  sourceFooter: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingTop: 6,
    borderTopWidth: 1,
    borderTopColor: tokens.color.surfaceMuted,
    flexWrap: "wrap",
    gap: 4
  },
  sourceText: {
    flex: 1,
    fontSize: 11,
    color: tokens.color.muted
  },
  dateText: {
    fontSize: 11,
    color: tokens.color.muted
  },
  noteBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: tokens.color.surfaceSoft,
    padding: 8,
    borderRadius: 6
  },
  noteText: {
    flex: 1,
    fontSize: 12,
    color: tokens.color.textSecondary,
    fontStyle: "italic"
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
    color: tokens.color.warningStrong
  },
  inlineViolationMessage: {
    fontSize: 12,
    color: tokens.color.textGray,
    lineHeight: 16
  },
  inlineViolationSuggestion: {
    fontSize: 11,
    color: tokens.color.textSecondary,
    lineHeight: 15
  },
  actionsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
    paddingTop: 2
  },
  editButton: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 10,
    borderRadius: 10,
    backgroundColor: tokens.color.primarySoft,
    borderWidth: 1,
    borderColor: tokens.color.border
  },
  completeButton: {
    minHeight: 40,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 5,
    paddingHorizontal: 9,
    borderRadius: 10,
    backgroundColor: tokens.color.successSurface
  },
  completeButtonText: {
    color: tokens.color.success
  },
  editButtonText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  editButtonDisabled: {
    backgroundColor: tokens.color.surfaceMuted,
    borderColor: tokens.color.borderLight
  },
  editButtonTextDisabled: {
    color: tokens.color.muted
  },
  focusMapButton: {
    minHeight: 44,
    minWidth: 44,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: 10,
    backgroundColor: tokens.color.primarySoft,
    borderWidth: 1,
    borderColor: tokens.color.border
  },
  focusMapButtonText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  focusMapButtonTextSelected: {
    color: tokens.color.accentStrong
  },
  detailButton: {
    minHeight: 44,
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "flex-end",
    gap: 2,
    paddingHorizontal: 8
  },
  detailButtonText: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.primary
  }
});
