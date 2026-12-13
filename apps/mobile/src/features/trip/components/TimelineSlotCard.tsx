import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useState } from "react";
import { Image, Pressable, StyleSheet, Text, View } from "react-native";
import type {
  PoiDisplayInfo,
  SlotContract,
  ViolationContract
} from "../models/itineraryContracts";
import { formatVnd, getCategoryLabelVi, isPoiImageVerified } from "../models/itineraryContracts";
import { Badge } from "../../../components/Badge";
import { remoteImageSource } from "../../../components/remoteImageSource";
import { describeRule, groupByRule } from "../models/violationCopy";
import { useUiLanguage } from "../../../config/uiLanguage";
import { materialIcon } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";

const VerifiedIcon = materialIcon("verified");
const HelpIcon = materialIcon("help");
const CheckCircleIcon = materialIcon("check-circle");
const WarningIcon = materialIcon("warning");

interface TimelineSlotCardProps {
  slot: SlotContract;
  orderNumber: number;
  poi?: PoiDisplayInfo | null;
  violations: ViolationContract[];
  onOpenDetail: (poi: PoiDisplayInfo) => void;
  isSelected?: boolean;
  isCurrent?: boolean;
  onEdit?: (slotId: string) => void;
  onNarrate?: (poi: PoiDisplayInfo) => void;
  onMarkVisited?: () => void;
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

const LODGING_ROLE_LABELS_VI: Partial<Record<NonNullable<SlotContract["slot_role"]>, string>> = {
  lodging_checkin: "Nhận phòng",
  lodging_luggage_dropoff: "Gửi hành lý",
  lodging_departure: "Xuất phát",
  lodging_return: "Về chỗ nghỉ",
  lodging_checkout: "Trả phòng"
};
const LODGING_ROLE_LABELS_EN: Partial<Record<NonNullable<SlotContract["slot_role"]>, string>> = {
  lodging_checkin: "Check-in",
  lodging_luggage_dropoff: "Luggage drop-off",
  lodging_departure: "Departure",
  lodging_return: "Return to lodging",
  lodging_checkout: "Check-out"
};
const CATEGORY_LABELS_EN: Record<string, string> = {
  sightseeing: "Sightseeing",
  food: "Dining",
  cafe: "Cafe",
  nature: "Nature",
  culture: "Culture",
  shopping: "Shopping",
  nightlife: "Nightlife",
  lodging: "Lodging",
  beach: "Beach",
  wellness: "Wellness"
};

export function TimelineSlotCard({
  slot,
  orderNumber,
  poi,
  violations,
  onOpenDetail,
  isSelected = false,
  isCurrent = false,
  onEdit,
  onNarrate,
  onMarkVisited,
  isCompleted = false,
  hasRestrictionFinding = false
}: TimelineSlotCardProps) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const resolvedPoi = poi ?? buildFallbackPoiFromSlot(slot);
  const [imageFailed, setImageFailed] = useState(false);
  const isHoursVerified = slot.opening_hours_status === "verified" && slot.opening_hours !== null;
  const isPriceVerified = slot.price_status === "verified" && slot.cost_vnd !== null;
  const titleText = (en ? poi?.name_en || poi?.name_vi : poi?.name_vi) || slot.poi_name || slot.poi_id;
  const categoryLabel = en
    ? (CATEGORY_LABELS_EN[poi?.category || "sightseeing"] ?? "Sightseeing")
    : getCategoryLabelVi(poi?.category || "sightseeing");
  const roleLabel = slot.slot_role
    ? (en ? LODGING_ROLE_LABELS_EN : LODGING_ROLE_LABELS_VI)[slot.slot_role]
    : undefined;
  const slotViolations = violations.filter((v) => v.slot_ref === slot.slot_id);
  const hasRestrictionViolation = slotViolations.some((v) => v.rule === "restricted_area_active");
  const imageUrl = isPoiImageVerified(poi) && !imageFailed ? poi.imageUrl : null;
  const openDetail = () => onOpenDetail(resolvedPoi);
  const highlighted = isSelected || (isCurrent && !isCompleted);

  // `.scard` in 04-itinerary.html: white rounded-24px card, blue shadow, right 104px photo, no left border.
  return (
    <Pressable
      accessibilityHint={onEdit && !isCompleted ? (en ? "Long press to edit stop" : "Nhấn giữ để chỉnh sửa điểm dừng") : undefined}
      accessibilityLabel={en ? `#${orderNumber} ${titleText}, from ${slot.start_time} to ${slot.end_time}` : `#${orderNumber} ${titleText}, từ ${slot.start_time} đến ${slot.end_time}`}
      accessibilityRole="button"
      accessibilityState={{ selected: Boolean(isSelected) }}
      onLongPress={onEdit && !isCompleted ? () => onEdit(slot.slot_id) : undefined}
      onPress={openDetail}
      style={({ pressed }) => [styles.card, highlighted && styles.cardSelected, isCompleted && styles.cardCompleted, pressed && styles.pressed]}
      testID="timeline-slot-card"
    >
      <View style={styles.main} testID={`slot-card-detail-press-${slot.slot_id}`}>
        <Text numberOfLines={2} style={[styles.poiTitle, isCompleted && styles.poiTitleCompleted]}>{titleText}</Text>
        <Text numberOfLines={3} style={styles.note}>{slot.note || `${categoryLabel} · ${slot.is_outdoor ? (en ? "Outdoor" : "Ngoài trời") : (en ? "Indoor" : "Trong nhà")}`}</Text>
        <View style={styles.badges}>
          {roleLabel ? <Badge label={roleLabel} testID={`slot-role-badge-${slot.slot_id}`} tone="sky" /> : null}
          {isCompleted ? <Badge Icon={CheckCircleIcon} label={en ? "Visited" : "Đã đi"} tone="green" /> : null}
          {isHoursVerified && isPriceVerified ? <Badge Icon={VerifiedIcon} label={en ? "Verified" : "Có nguồn"} tone="green" /> : null}
          {isPriceVerified ? <Badge Icon={VerifiedIcon} label={formatVnd(slot.cost_vnd)} tone="green" /> : <Badge Icon={HelpIcon} label={en ? "Unverified price" : "Giá chưa xác minh"} tone="clay" />}
          {!isHoursVerified ? <Badge label={en ? "Hours: unknown" : "Giờ mở cửa: chưa rõ"} tone="neutral" /> : null}
          {hasRestrictionFinding && !hasRestrictionViolation ? (
            <Badge Icon={WarningIcon} label={describeRule("active_restriction").title} testID={`slot-restriction-badge-${slot.slot_id}`} tone="red" />
          ) : null}
          {groupByRule(slotViolations).map((group) => <Badge Icon={WarningIcon} key={`v-${group.rule}`} label={group.copy.title} tone={group.tone === "danger" ? "red" : "clay"} />)}
        </View>
        {isCurrent && !isCompleted && (onNarrate || onMarkVisited) ? (
          <View style={styles.inlineActions}>
            {onNarrate ? (
              <Pressable accessibilityRole="button" onPress={() => onNarrate(resolvedPoi)} style={[styles.inlineChip, styles.inlineChipSoft]} testID={`slot-narrate-chip-${slot.slot_id}`}>
                <MaterialIcons color={tokens.color.roamBlue} name="headphones" size={15} />
                <Text style={[styles.inlineChipText, styles.inlineChipTextSoft]}>{en ? "Narration" : "Thuyết minh"}</Text>
              </Pressable>
            ) : null}
            {onMarkVisited ? (
              <Pressable accessibilityRole="button" onPress={onMarkVisited} style={styles.inlineChip} testID={`slot-visited-chip-${slot.slot_id}`}>
                <MaterialIcons color={tokens.color.inkSoft} name="check" size={15} />
                <Text style={styles.inlineChipText}>{en ? "Arrived" : "Đã đến"}</Text>
              </Pressable>
            ) : null}
          </View>
        ) : null}
      </View>
      <View style={styles.photo}>
        {imageUrl ? <Image accessibilityLabel={titleText} onError={() => setImageFailed(true)} resizeMode="cover" source={remoteImageSource(imageUrl)} style={styles.image} /> : null}
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: tokens.color.card, borderColor: tokens.color.skyGround, borderRadius: tokens.radius.xl, borderWidth: 1, flexDirection: "row", minHeight: 116, overflow: "hidden", ...tokens.shadow.card },
  cardSelected: { borderColor: tokens.color.roamBlue, borderWidth: 2 },
  cardCompleted: { opacity: 0.6 },
  pressed: { opacity: 0.9 },
  main: { flex: 1, minWidth: 0, paddingBottom: 14, paddingLeft: 16, paddingRight: 14, paddingTop: 14 },
  poiTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.subtitle, lineHeight: 22 },
  poiTitleCompleted: { color: tokens.color.slateMuted },
  note: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18, marginBottom: 10, marginTop: 4 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  inlineActions: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 10 },
  inlineChip: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 5,
    height: 30,
    paddingHorizontal: 10
  },
  inlineChipSoft: {
    backgroundColor: tokens.color.roamBlueWash,
    borderColor: "transparent"
  },
  inlineChipText: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 12 },
  inlineChipTextSoft: { color: tokens.color.roamBlue },
  photo: { backgroundColor: tokens.color.mist, flexShrink: 0, overflow: "hidden", width: 104 },
  image: { bottom: 0, left: 0, position: "absolute", right: 0, top: 0 }
});
