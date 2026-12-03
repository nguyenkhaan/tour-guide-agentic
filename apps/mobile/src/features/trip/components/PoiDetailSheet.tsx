import { useEffect, useState } from "react";
import { Image, Linking, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import {
  BookOpenText,
  Calendar,
  Camera,
  Clock,
  ExternalLink,
  Home,
  Info,
  Landmark,
  MapPin,
  Shield,
  Sparkles,
  Tag,
  Ticket,
  Timer,
  TreePine,
  Utensils,
  Waves,
  X
} from "lucide-react-native";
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

interface PoiDetailSheetProps {
  poi: PoiDisplayInfo | null;
  visible: boolean;
  onClose: () => void;
  onLocateOnMap?: (poi: PoiDisplayInfo) => void;
  /** Opens this place in the Cẩm nang tab. */
  onOpenGuide?: (poi: PoiDisplayInfo) => void;
  onAsk?: (poi: PoiDisplayInfo) => void;
  onNarrate?: (poi: PoiDisplayInfo) => void;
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
  onNarrate
}: PoiDetailSheetProps) {
  const [imageLoadFailed, setImageLoadFailed] = useState(false);

  useEffect(() => {
    setImageLoadFailed(false);
  }, [poi?.poi_id, poi?.imageUrl]);

  if (!poi) return null;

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

  return (
    <Modal
      animationType="slide"
      transparent
      visible={visible}
      onRequestClose={onClose}
    >
      <View style={styles.overlay}>
        <Pressable style={styles.backdrop} onPress={onClose} />

        <View style={styles.sheetContainer} testID="poi-detail-sheet">
          {/* Header */}
          <View style={styles.header}>
            <View style={styles.headerTitleCol}>
              <Text style={styles.titleVi}>{poi.name_vi}</Text>
              {poi.name_en ? <Text style={styles.titleEn}>{poi.name_en}</Text> : null}
            </View>

            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Đóng"
              onPress={onClose}
              style={styles.closeBtn}
              testID="poi-detail-close-btn"
            >
              <X size={20} color={tokens.color.textStrong} />
            </Pressable>
          </View>

          <ScrollView style={styles.scrollContent} showsVerticalScrollIndicator={false}>
            {/* Hero Media: Verified Photo OR Clean Category Banner (never unverified <Image>) */}
            {verifiedImageUrl ? (
              <View style={styles.heroImageContainer}>
                <Image
                  accessibilityLabel={poi.name_vi}
                  onError={() => setImageLoadFailed(true)}
                  resizeMode="cover"
                  source={remoteImageSource(verifiedImageUrl)}
                  style={styles.heroImage}
                />
                {(extra.imageCaptionVi || poi.imageSourceUrl || poi.imageLicense) ? (
                  <View style={styles.imageAttributionStrip}>
                    {extra.imageCaptionVi ? (
                      <Text style={styles.imageCaptionText} numberOfLines={2}>
                        {extra.imageCaptionVi}
                      </Text>
                    ) : null}
                    {(poi.imageSourceUrl || poi.imageLicense) ? (
                      <Text style={styles.imageAttributionText} numberOfLines={2}>
                        Ảnh: {poi.imageSourceUrl || "Nguồn đã xác minh"}
                        {poi.imageLicense ? ` · ${poi.imageLicense}` : ""}
                      </Text>
                    ) : null}
                  </View>
                ) : null}
              </View>
            ) : (
              <View style={styles.heroBannerFallback}>
                <HeroCategoryBanner category={poi.category} />
                <Text style={styles.heroBannerLabel}>{categoryVi}</Text>
              </View>
            )}

            {/* Badges Row */}
            <View style={styles.badgeRow}>
              <View style={styles.categoryBadge}>
                <Tag size={12} color={tokens.color.primary} />
                <Text style={styles.categoryBadgeText}>{categoryVi}</Text>
              </View>

              <View style={styles.coordBadge}>
                <MapPin size={12} color={tokens.color.muted} />
                <Text style={styles.coordText}>
                  {hasValidCoords
                    ? `${poi.lat.toFixed(4)}, ${poi.lon.toFixed(4)}`
                    : "Chưa xác minh toạ độ"}
                </Text>
              </View>

              {accessStatusLabel ? (
                <View style={styles.accessBadge} testID="poi-access-status-badge">
                  <Text style={styles.accessBadgeText}>{accessStatusLabel}</Text>
                </View>
              ) : null}
            </View>

            {/* AI Highlight Section */}
            {poi.highlight_note ? (
              <View style={styles.highlightCard}>
                <View style={styles.highlightHeader}>
                  <Sparkles size={16} color={tokens.color.accentStrong} />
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

          {/* External Google Maps CTA (only when coordinates are finite) */}
          {hasValidCoords ? (
            <Pressable
              accessibilityLabel="Mở trên Google Maps"
              accessibilityRole="button"
              onPress={() => {
                void Linking.openURL(
                  `https://www.google.com/maps/search/?api=1&query=${poi.lat},${poi.lon}`
                );
              }}
              style={styles.googleMapsActionBtn}
              testID="poi-open-google-maps-btn"
            >
              <ExternalLink size={16} color={tokens.color.primary} />
              <Text style={styles.googleMapsActionBtnText}>Mở trên Google Maps</Text>
            </Pressable>
          ) : null}

          {onNarrate ? <Pressable accessibilityRole="button" accessibilityLabel="Đọc thuyết minh địa điểm" onPress={() => onNarrate(poi)} style={styles.googleMapsActionBtn} testID="poi-narrate-btn"><BookOpenText size={16} color={tokens.color.primary} /><Text style={styles.googleMapsActionBtnText}>Thuyết minh · Ngắn / Chi tiết</Text></Pressable> : null}
          {onAsk ? <Pressable accessibilityRole="button" accessibilityLabel="Hỏi về địa điểm này" onPress={() => onAsk(poi)} style={styles.googleMapsActionBtn} testID="poi-ask-btn"><Sparkles size={16} color={tokens.color.primary} /><Text style={styles.googleMapsActionBtnText}>Hỏi về địa điểm này</Text></Pressable> : null}
          {onOpenGuide ? (
            <Pressable
              accessibilityLabel="Xem trong Cẩm nang"
              accessibilityRole="button"
              onPress={() => onOpenGuide(poi)}
              style={styles.googleMapsActionBtn}
              testID="poi-open-guide-btn"
            >
              <BookOpenText size={16} color={tokens.color.primary} />
              <Text style={styles.googleMapsActionBtnText}>Xem trong Cẩm nang</Text>
            </Pressable>
          ) : null}

          {/* Footer CTA Row: Locate on Map + Close */}
          <View style={styles.footer}>
            {onLocateOnMap ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Định vị trên bản đồ"
                onPress={() => onLocateOnMap(poi)}
                style={styles.locateActionBtn}
              >
                <MapPin size={16} color={tokens.color.primary} />
                <Text style={styles.locateActionBtnText}>Định vị trên bản đồ</Text>
              </Pressable>
            ) : null}

            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Đóng chi tiết địa điểm"
              onPress={onClose}
              style={styles.closeActionBtn}
            >
              <Text style={styles.closeActionBtnText}>Đóng</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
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
  titleVi: {
    fontSize: 20,
    fontWeight: "800",
    color: tokens.color.textStrong,
    lineHeight: 26
  },
  titleEn: {
    fontSize: 14,
    color: tokens.color.muted,
    marginTop: 2
  },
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
  heroImage: {
    width: "100%",
    height: 170
  },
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
  heroBannerFallback: {
    height: 92,
    borderRadius: 14,
    backgroundColor: tokens.color.primarySoft,
    borderWidth: 1,
    borderColor: tokens.color.border,
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    marginBottom: 12
  },
  heroBannerLabel: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.textTertiary
  },
  badgeRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    flexWrap: "wrap",
    marginBottom: 12
  },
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
  highlightCard: {
    backgroundColor: tokens.color.surfacePink,
    borderColor: tokens.color.accentBorder,
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
    gap: 6,
    marginBottom: 12
  },
  highlightHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6
  },
  highlightTitle: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.accentStrong
  },
  highlightContent: {
    fontSize: 13,
    color: tokens.color.accentDark,
    lineHeight: 19
  },
  infoCard: {
    backgroundColor: tokens.color.surfaceSoft,
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: tokens.color.borderLight,
    gap: 10,
    marginBottom: 12
  },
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
  attributionCard: {
    backgroundColor: tokens.color.surfaceSoft,
    borderRadius: 10,
    padding: 10,
    gap: 4,
    borderWidth: 1,
    borderColor: tokens.color.borderLight,
    marginBottom: 8
  },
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
  closeActionBtn: {
    flex: 1,
    minHeight: 44,
    backgroundColor: tokens.color.primary,
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: "center",
    justifyContent: "center"
  },
  closeActionBtnText: {
    fontSize: 15,
    fontWeight: "700",
    color: tokens.color.white
  }
});
