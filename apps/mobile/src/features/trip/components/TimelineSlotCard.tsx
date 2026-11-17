import { useEffect, useState } from "react";
import { Image, Pressable, StyleSheet, Text, View } from "react-native";
import {
  AlertCircle,
  AlertTriangle,
  Camera,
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
import { VIOLATION_RULE_NAMES_VI } from "./ViolationBanner";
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
      return { bg: "#FEF3C7", fg: "#B45309" };
    case "accommodation":
      return { bg: "#EEF2FF", fg: "#4338CA" };
    case "nature":
      return { bg: "#ECFDF5", fg: "#047857" };
    case "beach":
      return { bg: "#E0F2FE", fg: "#0369A1" };
    case "culture":
      return { bg: "#F3E8FF", fg: "#7E22CE" };
    default:
      return { bg: "#F2F4FC", fg: tokens.color.primary };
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
          <Clock size={13} color="#4B5563" />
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
            <Sun size={12} color="#D97706" />
          ) : (
            <Home size={12} color="#4338CA" />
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
            source={{ uri: verifiedImageUrl }}
            style={styles.poiThumbnail}
          />
        ) : (
          <View style={[styles.categoryTile, { backgroundColor: tileStyle.bg }]}>
            <CategoryTileIcon category={category} color={tileStyle.fg} />
          </View>
        )}

        <View style={styles.titleCol}>
          <Text style={styles.poiTitle}>{titleVi}</Text>
          <View style={styles.categoryBadge}>
            <Tag size={11} color={tokens.color.primary} />
            <Text style={styles.categoryText}>{categoryVi}</Text>
          </View>
        </View>
      </View>

      {/* Opening Hours Section */}
      <View style={styles.metaRow}>
        <Clock size={14} color="#687087" />
        <Text style={styles.metaLabel}>Giờ mở cửa:</Text>
        <Text
          style={[
            styles.metaValue,
            !isHoursVerified && styles.unverifiedMetaValue
          ]}
        >
          {isHoursVerified ? slot.opening_hours : "Chưa xác minh"}
        </Text>
        <View
          style={[
            styles.statusPill,
            isHoursVerified ? styles.statusPillVerified : styles.statusPillUnverified
          ]}
        >
          <Text
            style={[
              styles.statusPillText,
              isHoursVerified ? styles.statusTextVerified : styles.statusTextUnverified
            ]}
          >
            {isHoursVerified ? "Đã xác minh" : "Chưa xác minh"}
          </Text>
        </View>
      </View>

      {/* Cost / Price Section */}
      <View style={styles.metaRow}>
        <Compass size={14} color="#687087" />
        <Text style={styles.metaLabel}>Chi phí:</Text>
        <Text
          style={[
            styles.costValue,
            !isPriceVerified && styles.unverifiedCostValue
          ]}
        >
          {isPriceVerified ? formatVnd(slot.cost_vnd) : "Chưa xác minh giá"}
        </Text>
        <View
          style={[
            styles.statusPill,
            isPriceVerified
              ? styles.statusPillVerified
              : styles.statusPillUnverified
          ]}
        >
          <Text
            style={[
              styles.statusPillText,
              isPriceVerified
                ? styles.statusTextVerified
                : styles.statusTextUnverified
            ]}
          >
            {isPriceVerified ? "Đã xác minh" : "Chưa xác minh"}
          </Text>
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
            <FileText size={12} color="#687087" />
            <Text style={styles.noteText}>{slot.note}</Text>
          </View>
        ) : null}
      </Pressable>

      {/* Inline Slot Violations */}
      {slotViolations.map((violation, i) => {
        const isError = violation.severity === "error";
        return (
          <View
            key={`inline-v-${i}`}
            style={[
              styles.inlineViolationBox,
              isError ? styles.inlineViolationError : styles.inlineViolationWarning
            ]}
          >
            <View style={styles.inlineViolationHeader}>
              {isError ? (
                <AlertCircle size={14} color="#DC2626" />
              ) : (
                <AlertTriangle size={14} color="#D97706" />
              )}
              <Text
                style={[
                  styles.inlineViolationTitle,
                  isError ? styles.textError : styles.textWarning
                ]}
              >
                {VIOLATION_RULE_NAMES_VI[violation.rule] ||
                  (isError ? "Lỗi lịch trình:" : "Lưu ý:")}
              </Text>
            </View>
            <Text style={styles.inlineViolationMessage}>{violation.message}</Text>
            {violation.suggestion ? (
              <Text style={styles.inlineViolationSuggestion}>
                Gợi ý: {violation.suggestion}
              </Text>
            ) : null}
          </View>
        );
      })}

      {/* Actions Row: Edit, Replace POI, Focus on Map & View POI Details */}
      <View style={styles.actionsRow}>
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
            <MapPin size={14} color={isSelected ? "#B22459" : tokens.color.primary} />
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
          <Text style={styles.detailButtonText}>Xem chi tiết địa điểm</Text>
          <ChevronRight size={15} color={tokens.color.primary} />
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: "#D1D3DB",
    gap: 10,
    shadowColor: "#000000",
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
    elevation: 1
  },
  cardSelected: {
    borderColor: "#B22459",
    borderWidth: 2,
    backgroundColor: "#FFF9FB",
    shadowColor: "#B22459",
    shadowOpacity: 0.1,
    elevation: 3
  },
  cardErrorBorder: {
    borderColor: "#FCA5A5"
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
    backgroundColor: "#B22459"
  },
  orderText: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "800"
  },
  timeBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: "#F3F4F6",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8
  },
  timeText: {
    fontSize: 12,
    fontWeight: "700",
    color: "#374151"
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
    backgroundColor: "#FEF3C7"
  },
  badgeIndoor: {
    backgroundColor: "#EEF2FF"
  },
  environmentText: {
    fontSize: 11,
    fontWeight: "700"
  },
  textOutdoor: {
    color: "#B45309"
  },
  textIndoor: {
    color: "#4338CA"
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
    backgroundColor: "#E5E7EB"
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
    color: "#111527"
  },
  categoryBadge: {
    alignSelf: "flex-start",
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: "#F2F4FC",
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
    color: "#687087"
  },
  metaValue: {
    fontSize: 13,
    fontWeight: "600",
    color: "#111527"
  },
  unverifiedMetaValue: {
    color: "#D97706",
    fontWeight: "600"
  },
  costValue: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.primary
  },
  unverifiedCostValue: {
    color: "#D97706"
  },
  statusPill: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4
  },
  statusPillVerified: {
    backgroundColor: "#ECFDF5"
  },
  statusPillUnverified: {
    backgroundColor: "#FFFBEB"
  },
  statusPillText: {
    fontSize: 10,
    fontWeight: "700"
  },
  statusTextVerified: {
    color: "#059669"
  },
  statusTextUnverified: {
    color: "#D97706"
  },
  sourceFooter: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingTop: 6,
    borderTopWidth: 1,
    borderTopColor: "#F3F4F6",
    flexWrap: "wrap",
    gap: 4
  },
  sourceText: {
    flex: 1,
    fontSize: 11,
    color: "#687087"
  },
  dateText: {
    fontSize: 11,
    color: "#687087"
  },
  noteBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "#F9FAFB",
    padding: 8,
    borderRadius: 6
  },
  noteText: {
    flex: 1,
    fontSize: 12,
    color: "#4B5563",
    fontStyle: "italic"
  },
  inlineViolationBox: {
    borderRadius: 8,
    padding: 8,
    gap: 4,
    borderWidth: 1
  },
  inlineViolationError: {
    backgroundColor: "#FEF2F2",
    borderColor: "#FECACA"
  },
  inlineViolationWarning: {
    backgroundColor: "#FFFBEB",
    borderColor: "#FDE68A"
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
    color: "#DC2626"
  },
  textWarning: {
    color: "#D97706"
  },
  inlineViolationMessage: {
    fontSize: 12,
    color: "#374151",
    lineHeight: 16
  },
  inlineViolationSuggestion: {
    fontSize: 11,
    color: "#4B5563",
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
  editButtonText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  editButtonDisabled: {
    backgroundColor: "#F3F4F6",
    borderColor: "#E5E7EB"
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
    backgroundColor: "#F2F4FC",
    borderWidth: 1,
    borderColor: "#D9DDEC"
  },
  focusMapButtonText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  focusMapButtonTextSelected: {
    color: "#B22459"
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
