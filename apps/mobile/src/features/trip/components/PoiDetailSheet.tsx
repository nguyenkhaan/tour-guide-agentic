import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useEffect, useState } from "react";
import { Image, Linking, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import {
  Calendar,
  Camera,
  Clock,
  Home,
  Info,
  Landmark,
  MapPin,
  Shield,
  ShieldAlert,
  Sparkles,
  Ticket,
  Timer,
  TreePine,
  Utensils,
  Waves,
  Route
} from "lucide-react-native";
import type { DestinationRestrictionSummary } from "../../../api/client/tourGuideApi";
import type { PoiDisplayInfo, PoiMetadata } from "../models/itineraryContracts";
import {
  formatAccessStatusVi,
  formatTicketPriceRuleLabel,
  formatVisitDurationVi,
  formatVnd,
  getCategoryLabelVi,
  isPoiImageVerified
} from "../models/itineraryContracts";
import { tokens } from "../../../theme/tokens";
import { remoteImageSource } from "../../../components/remoteImageSource";
import { Badge } from "../../../components/Badge";

interface PoiDetailSheetProps {
  poi: PoiDisplayInfo | null;
  visible: boolean;
  onClose: () => void;
  onLocateOnMap?: (poi: PoiDisplayInfo) => void;
  /** Opens this place in the Cẩm nang tab. */
  onOpenGuide?: (poi: PoiDisplayInfo) => void;
  onAsk?: (poi: PoiDisplayInfo) => void;
  onNarrate?: (poi: PoiDisplayInfo) => void;
  onEdit?: (poi: PoiDisplayInfo) => void;
  onCheckNearbyRestrictions?: (poi: PoiDisplayInfo, radiusM: number) => Promise<DestinationRestrictionSummary[]>;
}

function HeroCategoryBanner({ category }: { category: string }) {
  switch (category) {
    case "restaurant":
    case "food":
      return <Utensils size={28} color={tokens.color.warningText} />;
    case "accommodation":
      return <Home size={28} color={tokens.color.violet} />;
    case "nature":
      return <TreePine size={28} color={tokens.color.emerald} />;
    case "beach":
      return <Waves size={28} color={tokens.color.ocean} />;
    case "culture":
      return <Landmark size={28} color={tokens.color.purple} />;
    default:
      return <Camera size={28} color={tokens.color.primary} />;
  }
}

function readExtendedPoiFields(poi: PoiDisplayInfo): Partial<PoiMetadata> {
  return {
    opening_hours_scope: "opening_hours_scope" in poi ? poi.opening_hours_scope : null,
    last_entry_time: "last_entry_time" in poi ? poi.last_entry_time : null,
    reception_hours: "reception_hours" in poi ? poi.reception_hours : null,
    check_in_time: "check_in_time" in poi ? poi.check_in_time : null,
    check_out_time: "check_out_time" in poi ? poi.check_out_time : null,
    ticket_price_scope: "ticket_price_scope" in poi ? poi.ticket_price_scope : null,
    ticket_price_note: "ticket_price_note" in poi ? poi.ticket_price_note : null,
    access_status: "access_status" in poi ? poi.access_status : null,
    operating_rule_note: "operating_rule_note" in poi ? poi.operating_rule_note : null,
    mass_schedule: "mass_schedule" in poi ? poi.mass_schedule : null,
    imageCaptionVi: "imageCaptionVi" in poi ? poi.imageCaptionVi : null
  };
}

export function PoiDetailSheet({
  poi,
  visible,
  onClose,
  onLocateOnMap,
  onOpenGuide,
  onAsk,
  onNarrate,
  onEdit,
  onCheckNearbyRestrictions
}: PoiDetailSheetProps) {
  const [imageLoadFailed, setImageLoadFailed] = useState(false);
  const [checkingRestrictions, setCheckingRestrictions] = useState(false);
  const [nearbyRestrictions, setNearbyRestrictions] = useState<DestinationRestrictionSummary[] | null>(null);
  const [restrictionError, setRestrictionError] = useState<string | null>(null);

  useEffect(() => {
    setImageLoadFailed(false);
    setCheckingRestrictions(false);
    setNearbyRestrictions(null);
    setRestrictionError(null);
  }, [poi?.poi_id, poi?.imageUrl]);

  if (!poi) return null;

  const handleCheckRestrictions = async () => {
    if (!onCheckNearbyRestrictions || checkingRestrictions) return;
    setCheckingRestrictions(true);
    setRestrictionError(null);
    try {
      const items = await onCheckNearbyRestrictions(poi, 50);
      setNearbyRestrictions(items);
    } catch {
      setNearbyRestrictions(null);
      setRestrictionError("Không thể tải cảnh báo vùng hạn chế lúc này.");
    } finally {
      setCheckingRestrictions(false);
    }
  };

  const extra = readExtendedPoiFields(poi);
  const accessStatusLabel = formatAccessStatusVi(extra.access_status);
  const visitDurationLabel = formatVisitDurationVi(poi);
  const hasMassSchedule = Boolean(
    extra.mass_schedule &&
      ((extra.mass_schedule.weekday?.length ?? 0) > 0 ||
        (extra.mass_schedule.sunday?.length ?? 0) > 0)
  );
  const categoryVi = getCategoryLabelVi(poi.category);
  const isHoursVerified = poi.opening_hours_status === "verified" && poi.opening_hours !== null;
  const hoursAreReception = poi.category === "accommodation" && isHoursVerified &&
    extra.reception_hours === poi.opening_hours;
  const verifiedTicketPrices = (poi.ticket_prices ?? []).filter(
    (price) => price.price_status === "verified"
  );
  const verifiedPriceRange =
    poi.price_range_vnd?.price_status === "verified"
      ? poi.price_range_vnd
      : poi.ticket_price_range_vnd?.price_status === "verified"
        ? poi.ticket_price_range_vnd
        : null;
  const isPriceVerified =
    poi.price_status === "verified" &&
    (poi.ticket_price_vnd !== null || verifiedTicketPrices.length > 0 || verifiedPriceRange !== null);
  const hasValidCoords =
    typeof poi.lat === "number" &&
    Number.isFinite(poi.lat) &&
    typeof poi.lon === "number" &&
    Number.isFinite(poi.lon);
  const verifiedImageUrl =
    isPoiImageVerified(poi) && !imageLoadFailed ? poi.imageUrl : null;

  const description = poi.highlight_note ?? null;
  const priceBadge = isPriceVerified
    ? (poi.ticket_price_vnd !== null ? formatVnd(poi.ticket_price_vnd) : verifiedPriceRange ? `${formatVnd(verifiedPriceRange.min)} – ${formatVnd(verifiedPriceRange.max)}` : "Giá vé đã xác minh")
    : "Giá vé chưa xác minh";
  const openDirections = () => {
    if (!hasValidCoords) return;
    void Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${poi.lat},${poi.lon}`);
  };

  // 17-chi-tiet-dia-diem: full photo, ivory sheet sliding over it, outline narration + lime directions.
  return (
    <Modal animationType="slide" onRequestClose={onClose} presentationStyle="fullScreen" visible={visible}>
      <View style={styles.root} testID="poi-detail-sheet">
        <View style={styles.hero}>
          {verifiedImageUrl ? (
            <Image accessibilityLabel={poi.name_vi} onError={() => setImageLoadFailed(true)} resizeMode="cover" source={remoteImageSource(verifiedImageUrl)} style={styles.heroImage} />
          ) : (
            <View style={styles.heroBannerFallback}>
              <HeroCategoryBanner category={poi.category} />
              <Text style={styles.heroBannerLabel}>{categoryVi}</Text>
            </View>
          )}
          <View style={styles.heroBar}>
            <Pressable accessibilityLabel="Đóng" accessibilityRole="button" onPress={onClose} style={styles.iconButton} testID="poi-detail-close-btn">
              <MaterialIcons color={tokens.color.inkSoft} name="arrow-back-ios-new" size={18} />
            </Pressable>
            <View style={styles.heroTag}>
              {poi.source_url ? <MaterialIcons color={tokens.color.verifiedGreen} name="verified" size={14} /> : null}
              <Text numberOfLines={1} style={styles.heroTagText}>{poi.name_vi}</Text>
            </View>
            {onOpenGuide ? (
              <Pressable accessibilityLabel="Xem trong Cẩm nang" accessibilityRole="button" onPress={() => onOpenGuide(poi)} style={styles.iconButton} testID="poi-open-guide-btn">
                <MaterialIcons color={tokens.color.inkSoft} name="more-horiz" size={22} />
              </Pressable>
            ) : <View style={styles.iconSpacer} />}
          </View>
        </View>

        <View style={styles.sheet}>
          <View style={styles.grab} />
          <ScrollView contentContainerStyle={styles.sheetContent} showsVerticalScrollIndicator={false}>
            <View style={styles.metaRow}>
              <View style={styles.placeRow}>
                <MaterialIcons color={tokens.color.slateMuted} name="location-on" size={16} />
                <Text style={styles.placeText}>{categoryVi} · {poi.destination_id === "nha-trang" ? "Nha Trang" : "Đà Lạt"}</Text>
              </View>
              {poi.source_url ? <Badge label="Có nguồn" tone="green" /> : null}
            </View>
            <Text accessibilityRole="header" style={styles.titleVi}>{poi.name_vi}</Text>
            {poi.name_en ? <Text style={styles.titleEn}>{poi.name_en}</Text> : null}
            {description ? <Text style={styles.description}>{description}</Text> : null}

            {/* 3 info-tiles matching ITI-03 */}
            <View style={styles.infoTiles}>
              <View style={styles.infoTile}>
                <Text style={styles.infoTileLabel}>GIỜ MỞ</Text>
                <Text numberOfLines={2} style={[styles.infoTileVal, !isHoursVerified && styles.infoTileWarn]}>
                  {isHoursVerified ? (poi.opening_hours ?? "Chưa xác minh") : "Chưa xác minh"}
                </Text>
              </View>
              <View style={styles.infoTile}>
                <Text style={styles.infoTileLabel}>GIÁ VÉ</Text>
                <Text numberOfLines={2} style={[styles.infoTileVal, !isPriceVerified && styles.infoTileWarn]}>
                  {isPriceVerified ? priceBadge : "Chưa xác minh"}
                </Text>
              </View>
              <View style={styles.infoTile}>
                <Text style={styles.infoTileLabel}>THỜI LƯỢNG</Text>
                <Text numberOfLines={2} style={styles.infoTileVal}>
                  {visitDurationLabel ?? "Chưa xác minh"}
                </Text>
              </View>
            </View>

            {accessStatusLabel ? (
              <View style={styles.badgeRow}>
                <View style={styles.accessBadge} testID="poi-access-status-badge">
                  <Text style={styles.accessBadgeText}>{accessStatusLabel}</Text>
                </View>
              </View>
            ) : null}

            <View style={styles.secondaryActions}>
              {hasValidCoords ? (
                <Pressable accessibilityLabel="Chỉ đường trên Google Maps" accessibilityRole="button" onPress={openDirections} style={styles.secondaryChip} testID="poi-open-google-maps-btn">
                  <Route color={tokens.color.roamBlue} size={16} strokeWidth={2} /><Text style={styles.secondaryChipText}>Chỉ đường</Text>
                </Pressable>
              ) : null}
              {onLocateOnMap ? <Pressable accessibilityLabel="Định vị trên bản đồ" accessibilityRole="button" onPress={() => onLocateOnMap(poi)} style={styles.secondaryChip}><MapPin color={tokens.color.roamBlue} size={16} strokeWidth={2} /><Text style={styles.secondaryChipText}>Định vị trên bản đồ</Text></Pressable> : null}
              {onCheckNearbyRestrictions ? (
                <Pressable
                  accessibilityLabel="Kiểm tra giới hạn hoặc nguy hiểm trong bán kính 50m"
                  accessibilityRole="button"
                  disabled={checkingRestrictions}
                  onPress={() => void handleCheckRestrictions()}
                  style={[styles.secondaryChip, styles.restrictionChip]}
                  testID="poi-check-nearby-restrictions-btn"
                >
                  <ShieldAlert color={tokens.color.alertRed} size={16} strokeWidth={2} />
                  <Text style={[styles.secondaryChipText, styles.restrictionChipText]}>
                    {checkingRestrictions ? "Đang kiểm tra (50m)..." : "Giới hạn / nguy hiểm (50m)"}
                  </Text>
                </Pressable>
              ) : null}
            </View>

            {restrictionError ? (
              <View style={styles.restrictionCard} testID="poi-nearby-restrictions-error">
                <Text style={styles.restrictionTitle}>{restrictionError}</Text>
              </View>
            ) : null}

            {nearbyRestrictions !== null ? (
              <View style={styles.restrictionCard} testID="poi-nearby-restrictions-card">
                <View style={styles.restrictionHeader}>
                  <ShieldAlert color={tokens.color.red} size={16} strokeWidth={1.9} />
                  <Text style={styles.restrictionTitle}>
                    {nearbyRestrictions.length > 0
                      ? `Tìm thấy ${nearbyRestrictions.length} lưu ý hạn chế / nguy hiểm trong bán kính 50m`
                      : "Không có vùng hạn chế nào trong bán kính 50m"}
                  </Text>
                </View>
                {nearbyRestrictions.map((area) => (
                  <View key={area.area_id} style={styles.restrictionItem} testID={`poi-nearby-restriction-${area.area_id}`}>
                    <Text style={styles.restrictionItemName}>{area.name}</Text>
                    {area.warning_description ? (
                      <Text style={styles.restrictionItemDesc}>{area.warning_description}</Text>
                    ) : null}
                    <Text style={styles.restrictionItemMeta}>
                      {area.distance_meters === 0 || area.distance_meters == null
                        ? "Nằm trong vùng cảnh báo"
                        : `Cách ranh giới ~${Math.round(area.distance_meters)} m`}
                    </Text>
                  </View>
                ))}
                {nearbyRestrictions.length > 0 ? (
                  <Text style={styles.restrictionAdvisory}>
                    Lưu ý an toàn khi tham quan — địa điểm vẫn được giữ trong lịch trình nếu bạn tuân thủ hướng dẫn.
                  </Text>
                ) : null}
              </View>
            ) : null}

            {verifiedImageUrl && extra.imageCaptionVi ? <Text style={styles.imageCaptionText}>{extra.imageCaptionVi}</Text> : null}
            {verifiedImageUrl && (poi.imageSourceUrl || poi.imageLicense) ? (
              <Text style={styles.imageAttributionText}>Ảnh: {poi.imageSourceUrl || "Nguồn đã xác minh"}{poi.imageLicense ? ` · ${poi.imageLicense}` : ""}</Text>
            ) : null}

            {poi.highlight_note ? (
              <View style={styles.highlightCard}>
                <View style={styles.highlightHeader}>
                  <Sparkles size={16} color={tokens.color.limeInk} />
                  <Text style={styles.highlightTitle}>Điểm nổi bật theo gợi ý AI</Text>
                </View>
                <Text style={styles.highlightContent}>{poi.highlight_note}</Text>
              </View>
            ) : null}

            {/* Information Grid */}
            <View style={styles.infoCard}>
              {/* Opening Hours */}
              <View style={styles.infoRow}>
                <Clock size={16} color={tokens.color.primary} />
                <View style={styles.infoCol}>
                  <Text style={styles.infoLabel}>{hoursAreReception ? "Giờ lễ tân" : "Giờ mở cửa"}</Text>
                  <Text
                    style={[
                      styles.infoValue,
                      !isHoursVerified && styles.textUnverified
                    ]}
                  >
                    {isHoursVerified ? poi.opening_hours : "Chưa xác minh"}
                  </Text>
                  {extra.opening_hours_scope ? (
                    <Text style={styles.infoSubtle}>
                      Phạm vi giờ: {extra.opening_hours_scope}
                    </Text>
                  ) : null}
                  {extra.last_entry_time ? (
                    <Text style={styles.infoSubtle}>
                      Nhận khách cuối: {extra.last_entry_time}
                    </Text>
                  ) : null}
                  {extra.reception_hours && !hoursAreReception ? (
                    <Text style={styles.infoSubtle}>
                      Giờ lễ tân: {extra.reception_hours}
                    </Text>
                  ) : null}
                  {extra.check_in_time || extra.check_out_time ? (
                    <Text style={styles.infoSubtle}>
                      Nhận phòng: {extra.check_in_time ?? "Chưa xác minh"} · Trả phòng:{" "}
                      {extra.check_out_time ?? "Chưa xác minh"}
                    </Text>
                  ) : null}
                </View>
                <View
                  style={[
                    styles.verifyPill,
                    isHoursVerified ? styles.verifyPillOk : styles.verifyPillWarning
                  ]}
                >
                  <Text
                    style={[
                      styles.verifyPillText,
                      isHoursVerified ? styles.textOk : styles.textWarning
                    ]}
                  >
                    {isHoursVerified ? "Đã xác minh" : "Chưa xác minh"}
                  </Text>
                </View>
              </View>

              <View style={styles.rowDivider} />

              {/* Ticket Price */}
              <View style={styles.infoRow}>
                <Ticket size={16} color={tokens.color.primary} />
                <View style={styles.infoCol}>
                  <Text style={styles.infoLabel}>Giá vé tham quan</Text>
                  <Text
                    style={[
                      styles.infoValue,
                      !isPriceVerified && styles.textUnverified
                    ]}
                  >
                    {isPriceVerified ? (
                      poi.ticket_price_vnd !== null ? (
                        formatVnd(poi.ticket_price_vnd)
                      ) : verifiedTicketPrices.length > 0 ? (
                        verifiedTicketPrices.map((price) => (
                          <Text key={`${price.source_id}:${price.label_vn}`} style={styles.priceTier}>
                            {formatTicketPriceRuleLabel(price)}: {formatVnd(price.price_vnd)}
                          </Text>
                        ))
                      ) : verifiedPriceRange ? (
                        `${formatVnd(verifiedPriceRange.min)} – ${formatVnd(verifiedPriceRange.max)}`
                      ) : (
                        "Chưa xác minh giá"
                      )
                    ) : (
                      "Chưa xác minh giá"
                    )}
                  </Text>
                  {extra.ticket_price_scope ? (
                    <Text style={styles.infoSubtle}>
                      Áp dụng: {extra.ticket_price_scope}
                    </Text>
                  ) : null}
                  {extra.ticket_price_note ? (
                    <Text style={styles.infoSubtle}>
                      Lưu ý giá vé: {extra.ticket_price_note}
                    </Text>
                  ) : null}
                </View>
                <View
                  style={[
                    styles.verifyPill,
                    isPriceVerified ? styles.verifyPillOk : styles.verifyPillWarning
                  ]}
                >
                  <Text
                    style={[
                      styles.verifyPillText,
                      isPriceVerified ? styles.textOk : styles.textWarning
                    ]}
                  >
                    {isPriceVerified ? "Đã xác minh" : "Chưa xác minh"}
                  </Text>
                </View>
              </View>

              {/* Visit duration if available */}
              {visitDurationLabel ? (
                <>
                  <View style={styles.rowDivider} />
                  <View style={styles.infoRow}>
                    <Timer size={16} color={tokens.color.primary} />
                    <View style={styles.infoCol}>
                      <Text style={styles.infoLabel}>Thời lượng tham quan</Text>
                      <Text style={styles.infoValue}>{visitDurationLabel}</Text>
                    </View>
                  </View>
                </>
              ) : null}

              {/* Best time to visit if available */}
              {poi.best_time_to_visit ? (
                <>
                  <View style={styles.rowDivider} />
                  <View style={styles.infoRow}>
                    <Calendar size={16} color={tokens.color.primary} />
                    <View style={styles.infoCol}>
                      <Text style={styles.infoLabel}>Thời điểm lý tưởng nhất</Text>
                      <Text style={styles.infoValue}>{poi.best_time_to_visit}</Text>
                    </View>
                  </View>
                </>
              ) : null}

              {/* Operating rules if available */}
              {extra.operating_rule_note ? (
                <>
                  <View style={styles.rowDivider} />
                  <View style={styles.infoRow}>
                    <Info size={16} color={tokens.color.primary} />
                    <View style={styles.infoCol}>
                      <Text style={styles.infoLabel}>Quy định vận hành</Text>
                      <Text style={styles.infoValue}>{extra.operating_rule_note}</Text>
                    </View>
                  </View>
                </>
              ) : null}

              {/* Mass schedule if available */}
              {hasMassSchedule && extra.mass_schedule ? (
                <>
                  <View style={styles.rowDivider} />
                  <View style={styles.infoRow}>
                    <Clock size={16} color={tokens.color.primary} />
                    <View style={styles.infoCol}>
                      <Text style={styles.infoLabel}>Lịch lễ</Text>
                      {extra.mass_schedule.weekday && extra.mass_schedule.weekday.length > 0 ? (
                        <Text style={styles.infoSubtle}>
                          Ngày thường: {extra.mass_schedule.weekday.join(", ")}
                        </Text>
                      ) : null}
                      {extra.mass_schedule.sunday && extra.mass_schedule.sunday.length > 0 ? (
                        <Text style={styles.infoSubtle}>
                          Chủ nhật: {extra.mass_schedule.sunday.join(", ")}
                        </Text>
                      ) : null}
                    </View>
                  </View>
                </>
              ) : null}
            </View>

            {/* Tags */}
            {poi.tags && poi.tags.length > 0 ? (
              <View style={styles.tagsContainer}>
                <Text style={styles.sectionLabel}>Thẻ chủ đề</Text>
                <View style={styles.tagChipsWrapper}>
                  {poi.tags.map((t) => (
                    <View key={t} style={styles.tagChip}>
                      <Text style={styles.tagChipText}>#{t}</Text>
                    </View>
                  ))}
                </View>
              </View>
            ) : null}

            {/* Attribution & Data Verification Section */}
            <View style={styles.attributionCard}>
              <View style={styles.attributionHeader}>
                <Shield size={14} color={tokens.color.muted} />
                <Text style={styles.attributionTitle}>Minh bạch nguồn dữ liệu</Text>
              </View>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>Nguồn: </Text>
                <Text style={styles.attrValue}>{poi.source_url || "Chưa xác minh"}</Text>
              </Text>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>Giấy phép: </Text>
                <Text style={styles.attrValue}>{poi.license || "Chưa xác minh"}</Text>
              </Text>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>Ngày xác minh: </Text>
                <Text style={styles.attrValue}>{poi.verified_at || "Chưa xác minh"}</Text>
              </Text>
            </View>
          </ScrollView>

          {/* Bottom CTA row matching ITI-03: Primary Thuyết minh + Tonal Forum + Tonal Edit */}
          <View style={styles.bottomCtaRow}>
            {onNarrate ? (
              <Pressable
                accessibilityLabel="Đọc thuyết minh địa điểm"
                accessibilityRole="button"
                onPress={() => onNarrate(poi)}
                style={styles.narratePrimaryBtn}
                testID="poi-narrate-btn"
              >
                <MaterialIcons color={tokens.color.white} name="headphones" size={20} />
                <Text style={styles.narratePrimaryText}>Thuyết minh</Text>
              </Pressable>
            ) : (
              <Pressable accessibilityLabel="Đóng chi tiết địa điểm" accessibilityRole="button" onPress={onClose} style={styles.closeActionBtn}>
                <Text style={styles.closeActionBtnText}>Đóng</Text>
              </Pressable>
            )}
            {onAsk ? (
              <Pressable
                accessibilityLabel="Hỏi về địa điểm này"
                accessibilityRole="button"
                onPress={() => onAsk(poi)}
                style={styles.tonalSquareBtn}
                testID="poi-ask-btn"
              >
                <MaterialIcons color={tokens.color.roamBlue} name="forum" size={22} />
              </Pressable>
            ) : null}
            {onEdit ? (
              <Pressable
                accessibilityLabel="Chỉnh sửa điểm dừng này"
                accessibilityRole="button"
                onPress={() => onEdit(poi)}
                style={styles.tonalSquareBtn}
                testID="poi-edit-btn"
              >
                <MaterialIcons color={tokens.color.roamBlue} name="edit" size={22} />
              </Pressable>
            ) : null}
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  // 17-chi-tiet-dia-diem
  root: { backgroundColor: tokens.color.bg, flex: 1 },
  hero: { backgroundColor: tokens.color.photoFallback, height: "52%", overflow: "hidden" },
  heroBar: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", left: 20, position: "absolute", right: 20, top: 44 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  iconSpacer: { height: 44, width: 44 },
  heroTag: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.pill, flexShrink: 1, marginHorizontal: 10, paddingHorizontal: 12, paddingVertical: 6 },
  heroTagText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 12 },
  sheet: { backgroundColor: tokens.color.card, borderTopLeftRadius: tokens.radius.sheet, borderTopRightRadius: tokens.radius.sheet, flex: 1, marginTop: -32, paddingBottom: 24, paddingHorizontal: 20, paddingTop: 12 },
  grab: { alignSelf: "center", backgroundColor: tokens.color.mistTrack, borderRadius: 99, height: 4, marginBottom: 16, width: 40 },
  infoTiles: { flexDirection: "row", gap: 8 },
  infoTile: { backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.lg, flex: 1, gap: 4, minWidth: 0, padding: 12 },
  infoTileLabel: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 10.5, letterSpacing: 0.7, textTransform: "uppercase" },
  infoTileVal: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14, lineHeight: 19 },
  infoTileWarn: { color: tokens.color.cautionAmber },
  bottomCtaRow: { flexDirection: "row", gap: 8, paddingTop: 12 },
  narratePrimaryBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.md,
    flex: 1,
    flexDirection: "row",
    gap: 10,
    height: 56,
    justifyContent: "center",
    paddingHorizontal: 20,
    ...tokens.shadow.cta
  },
  narratePrimaryText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 16 },
  tonalSquareBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.md,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  sheetContent: { gap: 14, paddingBottom: 12 },
  metaRow: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  placeRow: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: 4 },
  placeText: { color: tokens.color.muted, flexShrink: 1, fontFamily: tokens.font.regular, fontSize: tokens.type.small },
  description: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 20.9, marginTop: -8 },
  shadowBadge: { ...tokens.shadow.card },
  ctaRow: { flexDirection: "row", gap: 10, marginTop: 6 },
  cta: { alignItems: "center", borderRadius: tokens.radius.pill, flexDirection: "row", gap: 8, height: 54, justifyContent: "center", paddingHorizontal: 18 },
  ctaOutline: { backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderWidth: 1.5, flex: 1 },
  ctaLime: { backgroundColor: tokens.color.lime, flex: 1.3 },
  ctaText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 15 },
  secondaryActions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  secondaryChip: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderRadius: tokens.radius.pill, borderWidth: 1.5, flexDirection: "row", gap: 6, height: 44, paddingHorizontal: 16 },
  secondaryChipText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  restrictionChip: { borderColor: tokens.color.red },
  restrictionChipText: { color: tokens.color.red },
  restrictionCard: { backgroundColor: tokens.color.card, borderColor: tokens.color.red, borderRadius: 16, borderWidth: 1, gap: 8, padding: 14 },
  restrictionHeader: { alignItems: "center", flexDirection: "row", gap: 8 },
  restrictionTitle: { color: tokens.color.red, flex: 1, fontFamily: tokens.font.bold, fontSize: 13.5 },
  restrictionItem: { borderTopColor: tokens.color.line, borderTopWidth: 1, gap: 3, paddingTop: 8 },
  restrictionItemName: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 13 },
  restrictionItemDesc: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 12.5, lineHeight: 18 },
  restrictionItemMeta: { color: tokens.color.red, fontFamily: tokens.font.semibold, fontSize: 11.5 },
  restrictionAdvisory: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 12, fontStyle: "italic", marginTop: 2 },
  overlay: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.45)",
    justifyContent: "flex-end"
  },
  backdrop: {
    flex: 1
  },
  sheetContainer: {
    backgroundColor: tokens.color.white,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    maxHeight: "88%",
    paddingTop: 16,
    paddingBottom: 24,
    paddingHorizontal: 20,
    gap: 14
  },
  header: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: 12
  },
  headerTitleCol: {
    flex: 1
  },
  titleVi: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.heading, letterSpacing: -0.4, lineHeight: 28.8, marginTop: -6 },
  titleEn: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, marginTop: -10 },
  closeBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 22,
    backgroundColor: tokens.color.surfaceMuted
  },
  scrollContent: {
    gap: 14
  },
  heroImageContainer: {
    borderRadius: 14,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: tokens.color.borderLight,
    marginBottom: 12,
    backgroundColor: tokens.color.surfaceMuted
  },
  heroImage: { height: "100%", width: "100%" },
  imageAttributionStrip: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    backgroundColor: tokens.color.surfaceSoft,
    borderTopWidth: 1,
    borderTopColor: tokens.color.borderLight,
    gap: 2
  },
  imageCaptionText: {
    fontSize: 12,
    fontWeight: "600",
    color: tokens.color.textTertiary
  },
  imageAttributionText: {
    fontSize: 11,
    color: tokens.color.muted
  },
  heroBannerFallback: { alignItems: "center", backgroundColor: tokens.color.greenSoft, gap: 6, height: "100%", justifyContent: "center" },
  heroBannerLabel: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.textTertiary
  },
  badgeRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 8 },
  categoryBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: tokens.color.primarySoft,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8
  },
  categoryBadgeText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  coordBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: tokens.color.surfaceMuted,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8
  },
  coordText: {
    fontSize: 11,
    color: tokens.color.textSecondary
  },
  accessBadge: {
    backgroundColor: tokens.color.successSurface,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8
  },
  accessBadgeText: {
    fontSize: 11,
    fontWeight: "700",
    color: tokens.color.successStrong
  },
  highlightCard: { backgroundColor: tokens.color.limeSoft, borderRadius: tokens.radius.alert, gap: 6, padding: 14 },
  highlightHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6
  },
  highlightTitle: { color: tokens.color.limeInk, fontFamily: tokens.font.bold, fontSize: 14 },
  highlightContent: { color: tokens.color.limeInk, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18.9 },
  infoCard: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, gap: 10, padding: 16, ...tokens.shadow.card },
  infoRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10
  },
  infoCol: {
    flex: 1
  },
  infoLabel: {
    fontSize: 11,
    color: tokens.color.muted
  },
  infoValue: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.textStrong,
    marginTop: 2
  },
  infoSubtle: {
    fontSize: 12,
    color: tokens.color.textSecondary,
    marginTop: 3,
    lineHeight: 17
  },
  priceTier: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.textStrong,
    marginTop: 2
  },
  textUnverified: {
    color: tokens.color.warningStrong
  },
  rowDivider: {
    height: 1,
    backgroundColor: tokens.color.borderLight
  },
  verifyPill: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6
  },
  verifyPillOk: {
    backgroundColor: tokens.color.successSurface
  },
  verifyPillWarning: {
    backgroundColor: tokens.color.warningSurface
  },
  verifyPillText: {
    fontSize: 10,
    fontWeight: "700"
  },
  textOk: {
    color: tokens.color.successStrong
  },
  textWarning: {
    color: tokens.color.warningStrong
  },
  tagsContainer: {
    gap: 6,
    marginBottom: 12
  },
  sectionLabel: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.textTertiary
  },
  tagChipsWrapper: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6
  },
  tagChip: {
    backgroundColor: tokens.color.surfaceMuted,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6
  },
  tagChipText: {
    fontSize: 11,
    color: tokens.color.textSecondary
  },
  attributionCard: { backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.lg, gap: 4, padding: 14 },
  attributionHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginBottom: 4
  },
  attributionTitle: {
    fontSize: 11,
    fontWeight: "700",
    color: tokens.color.muted
  },
  attrRow: {
    fontSize: 11,
    color: tokens.color.textSecondary,
    lineHeight: 16
  },
  attrLabel: {
    fontWeight: "600",
    color: tokens.color.textTertiary
  },
  attrValue: {
    color: tokens.color.muted
  },
  footer: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingTop: 4
  },
  googleMapsActionBtn: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    backgroundColor: tokens.color.primarySoft,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: tokens.color.border,
    paddingVertical: 11,
    paddingHorizontal: 14
  },
  googleMapsActionBtnText: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.primary
  },
  locateActionBtn: {
    flex: 1,
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    backgroundColor: tokens.color.primarySoft,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: tokens.color.borderIndigo,
    paddingVertical: 12,
    paddingHorizontal: 12
  },
  locateActionBtnText: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.primary
  },
  closeActionBtn: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.pill, height: 48, justifyContent: "center", marginTop: 8 },
  closeActionBtnText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 15 }
});
