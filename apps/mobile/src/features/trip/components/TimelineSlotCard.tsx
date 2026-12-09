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
import { tokens } from "../../../theme/tokens";

interface TimelineSlotCardProps {
  slot: SlotContract;
  orderNumber: number;
  poi?: PoiDisplayInfo | null;
  violations: ViolationContract[];
  onOpenDetail: (poi: PoiDisplayInfo) => void;
  isSelected?: boolean;
  onEdit?: (slotId: string) => void;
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
  onEdit,
  isCompleted = false,
  hasRestrictionFinding = false
}: TimelineSlotCardProps) {
  const resolvedPoi = poi ?? buildFallbackPoiFromSlot(slot);
  const [imageFailed, setImageFailed] = useState(false);
  const isHoursVerified = slot.opening_hours_status === "verified" && slot.opening_hours !== null;
  const isPriceVerified = slot.price_status === "verified" && slot.cost_vnd !== null;
  const titleVi = poi?.name_vi || slot.poi_name || slot.poi_id;
  const categoryVi = getCategoryLabelVi(poi?.category || "sightseeing");
  const roleLabel = slot.slot_role ? LODGING_ROLE_LABELS[slot.slot_role] : undefined;
  const slotViolations = violations.filter((v) => v.slot_ref === slot.slot_id);
  const hasRestrictionViolation = slotViolations.some((v) => v.rule === "restricted_area_active");
  const hasErrors = slotViolations.some((v) => v.severity === "error") || hasRestrictionFinding;
  const accent = hasErrors ? tokens.color.red : isHoursVerified && isPriceVerified ? tokens.color.green : tokens.color.clay;
  const imageUrl = isPoiImageVerified(poi) && !imageFailed ? poi.imageUrl : null;
  const openDetail = () => onOpenDetail(resolvedPoi);

  // `.stop`: white card, 4px left accent, copy on the left and a 92px photo on the right.
  return (
    <Pressable
      accessibilityHint={onEdit && !isCompleted ? "Nhấn giữ để chỉnh sửa điểm dừng" : undefined}
      accessibilityLabel={`#${orderNumber} ${titleVi}, từ ${slot.start_time} đến ${slot.end_time}`}
      accessibilityRole="button"
      accessibilityState={{ selected: Boolean(isSelected) }}
      onLongPress={onEdit && !isCompleted ? () => onEdit(slot.slot_id) : undefined}
      onPress={openDetail}
      style={({ pressed }) => [styles.card, { borderLeftColor: accent }, isSelected && styles.cardSelected, pressed && styles.pressed]}
      testID="timeline-slot-card"
    >
      <View style={styles.main} testID={`slot-card-detail-press-${slot.slot_id}`}>
        <Text numberOfLines={2} style={[styles.poiTitle, isCompleted && styles.poiTitleCompleted]}>{titleVi}</Text>
        <Text numberOfLines={3} style={styles.note}>{slot.note || `${categoryVi} · ${slot.is_outdoor ? "Ngoài trời" : "Trong nhà"}`}</Text>
        <View style={styles.badges}>
          {roleLabel ? <Badge label={roleLabel} testID={`slot-role-badge-${slot.slot_id}`} tone="sky" /> : null}
          {isCompleted ? <Badge label="Đã đi" tone="green" /> : null}
          {isHoursVerified && isPriceVerified ? <Badge label="Có nguồn" tone="green" /> : null}
          {isPriceVerified ? <Badge label={formatVnd(slot.cost_vnd)} tone="green" /> : <Badge label="Giá chưa xác minh" tone="red" />}
          {!isHoursVerified ? <Badge label="Giờ mở cửa: chưa rõ" tone="neutral" /> : null}
          {hasRestrictionFinding && !hasRestrictionViolation ? (
            <Badge label={describeRule("active_restriction").title} testID={`slot-restriction-badge-${slot.slot_id}`} tone="red" />
          ) : null}
          {groupByRule(slotViolations).map((group) => <Badge key={`v-${group.rule}`} label={group.copy.title} tone={group.tone === "danger" ? "red" : "clay"} />)}
        </View>
      </View>
      <View style={styles.photo}>
        {imageUrl ? <Image accessibilityLabel={titleVi} onError={() => setImageFailed(true)} resizeMode="cover" source={remoteImageSource(imageUrl)} style={styles.image} /> : null}
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: tokens.color.card, borderLeftWidth: 4, borderRadius: tokens.radius.listItem, flexDirection: "row", overflow: "hidden", ...tokens.shadow.card },
  cardSelected: { borderColor: tokens.color.green, borderWidth: 1.5, borderLeftWidth: 4 },
  pressed: { opacity: 0.9 },
  main: { flex: 1, minWidth: 0, paddingBottom: 14, paddingLeft: 16, paddingRight: 14, paddingTop: 14 },
  poiTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 16, letterSpacing: -0.2 },
  poiTitleCompleted: { color: tokens.color.muted, textDecorationLine: "line-through" },
  note: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 18.1, marginBottom: 10, marginTop: 4 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  // The photo fills the card's height like the mock's background image; it must never size the card.
  photo: { backgroundColor: tokens.color.photoFallback, flexShrink: 0, overflow: "hidden", width: 92 },
  image: { bottom: 0, left: 0, position: "absolute", right: 0, top: 0 }
});
