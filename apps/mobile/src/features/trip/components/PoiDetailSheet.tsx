import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useContext, useEffect, useRef, useState } from "react";
import { Animated, BackHandler, Easing, Image, Linking, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";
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
  TreePine,
  Utensils,
  Waves,
  Route
} from "lucide-react-native";
import type { DestinationRestrictionSummary } from "../../../api/client/tourGuideApi";
import type { PoiDisplayInfo, PoiMetadata } from "../models/itineraryContracts";
import {
  formatAccessStatusVi,
  formatPoiHighlightNote,
  formatPoiLicense,
  formatTicketPriceRuleLabel,
  formatVisitDurationVi,
  formatVnd,
  getCategoryLabelVi,
  isPoiImageVerified
} from "../models/itineraryContracts";
import { tokens } from "../../../theme/tokens";
import { USE_NATIVE_DRIVER } from "../../../theme/motion";
import { remoteImageSource } from "../../../components/remoteImageSource";
import { Badge } from "../../../components/Badge";
import { useUiLanguage } from "../../../config/uiLanguage";

interface PoiDetailSheetProps {
  poi: PoiDisplayInfo | null;
  visible: boolean;
  /** Close on the Android back button; pass false while another screen is pushed on top. */
  captureHardwareBack?: boolean;
  onClose: () => void;
  onLocateOnMap?: (poi: PoiDisplayInfo) => void;
  /** Opens this place's Cẩm nang article. */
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
  captureHardwareBack = true,
  onClose,
  onLocateOnMap,
  onOpenGuide,
  onAsk,
  onNarrate,
  onEdit,
  onCheckNearbyRestrictions
}: PoiDetailSheetProps) {
  // The overlay draws edge-to-edge, so keep controls clear of the status bar and the system nav bar.
  const insets = useContext(SafeAreaInsetsContext) ?? { top: 0, bottom: 0 };
  const { language } = useUiLanguage();
  const en = language === "en";
  const tr = (vi: string, english: string) => (en ? english : vi);
  const unverified = tr("Chưa xác minh", "Unverified");
  const { height: windowHeight } = useWindowDimensions();
  const slide = useRef(new Animated.Value(0)).current;
  const shown = visible && poi !== null;
  const shownPoiId = poi?.poi_id;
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

  // Slide in when a place opens. The sheet is an overlay inside the host screen (not a Modal),
  // so it stays in place under pushed screens and Back reveals it without re-opening.
  useEffect(() => {
    if (!shown) return;
    slide.setValue(windowHeight);
    const animation = Animated.timing(slide, { duration: 260, easing: Easing.out(Easing.cubic), toValue: 0, useNativeDriver: USE_NATIVE_DRIVER });
    animation.start();
    return () => animation.stop();
  }, [shown, shownPoiId, slide, windowHeight]);

  useEffect(() => {
    if (!shown || !captureHardwareBack) return;
    const subscription = BackHandler.addEventListener("hardwareBackPress", () => {
      onClose();
      return true;
    });
    return () => subscription.remove();
  }, [shown, captureHardwareBack, onClose]);

  if (!poi || !visible) return null;

  const handleCheckRestrictions = async () => {
    if (!onCheckNearbyRestrictions || checkingRestrictions) return;
    setCheckingRestrictions(true);
    setRestrictionError(null);
    try {
      const items = await onCheckNearbyRestrictions(poi, 50);
      setNearbyRestrictions(items);
    } catch {
      setNearbyRestrictions(null);
      setRestrictionError(tr("Không thể tải cảnh báo vùng hạn chế lúc này.", "Could not load restricted-area warnings right now."));
    } finally {
      setCheckingRestrictions(false);
    }
  };

  const extra = readExtendedPoiFields(poi);
  const accessStatusLabel = formatAccessStatusVi(extra.access_status, language);
  const visitDurationLabel = formatVisitDurationVi(poi, language);
  const hasMassSchedule = Boolean(
    extra.mass_schedule &&
      ((extra.mass_schedule.weekday?.length ?? 0) > 0 ||
        (extra.mass_schedule.sunday?.length ?? 0) > 0)
  );
  const categoryVi = getCategoryLabelVi(poi.category, language);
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

  const description = formatPoiHighlightNote(poi.highlight_note, language);
  const primaryName = en && poi.name_en ? poi.name_en : poi.name_vi;
  const secondaryName = en ? (poi.name_en ? poi.name_vi : null) : (poi.name_en ?? null);
  const priceBadge = isPriceVerified
    ? (poi.ticket_price_vnd !== null ? formatVnd(poi.ticket_price_vnd) : verifiedPriceRange ? `${formatVnd(verifiedPriceRange.min)} – ${formatVnd(verifiedPriceRange.max)}` : tr("Giá vé đã xác minh", "Verified ticket price"))
    : tr("Giá vé chưa xác minh", "Ticket price unverified");
  const openDirections = () => {
    if (!hasValidCoords) return;
    void Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${poi.lat},${poi.lon}`);
  };

  // 17-chi-tiet-dia-diem: full photo, ivory sheet sliding over it, outline narration + lime directions.
  return (
    <Animated.View style={[styles.root, { transform: [{ translateY: slide }] }]} testID="poi-detail-sheet">
        <View style={styles.hero}>
          {verifiedImageUrl ? (
            <Image accessibilityLabel={poi.name_vi} onError={() => setImageLoadFailed(true)} resizeMode="cover" source={remoteImageSource(verifiedImageUrl)} style={styles.heroImage} />
          ) : (
            <View style={styles.heroBannerFallback}>
              <HeroCategoryBanner category={poi.category} />
              <Text style={styles.heroBannerLabel}>{categoryVi}</Text>
            </View>
          )}
          <View style={[styles.heroBar, { top: Math.max(44, insets.top + 8) }]}>
            <Pressable accessibilityLabel={tr("Đóng", "Close")} accessibilityRole="button" onPress={onClose} style={styles.iconButton} testID="poi-detail-close-btn">
              <MaterialIcons color={tokens.color.inkSoft} name="arrow-back-ios-new" size={18} />
            </Pressable>
            <View style={styles.heroTag}>
              {poi.source_url ? <MaterialIcons color={tokens.color.verifiedGreen} name="verified" size={14} /> : null}
              <Text numberOfLines={1} style={styles.heroTagText}>{primaryName}</Text>
            </View>
            {onOpenGuide ? (
              <Pressable accessibilityLabel={tr("Xem trong Cẩm nang", "Open in Guide")} accessibilityRole="button" onPress={() => onOpenGuide(poi)} style={styles.iconButton} testID="poi-open-guide-btn">
                <MaterialIcons color={tokens.color.inkSoft} name="more-horiz" size={22} />
              </Pressable>
            ) : <View style={styles.iconSpacer} />}
          </View>
        </View>

        <View style={[styles.sheet, { paddingBottom: 24 + insets.bottom }]}>
          <View style={styles.grab} />
          <ScrollView contentContainerStyle={styles.sheetContent} showsVerticalScrollIndicator={false}>
            <View style={styles.metaRow}>
              <View style={styles.placeRow}>
                <MaterialIcons color={tokens.color.slateMuted} name="location-on" size={16} />
                <Text style={styles.placeText}>{categoryVi} · {poi.destination_id === "nha-trang" ? "Nha Trang" : en ? "Da Lat" : "Đà Lạt"}</Text>
              </View>
              {poi.source_url ? <Badge label={tr("Có nguồn", "Sourced")} tone="green" /> : null}
            </View>
            <Text accessibilityRole="header" style={styles.titleVi}>{primaryName}</Text>
            {secondaryName ? <Text style={styles.titleEn}>{secondaryName}</Text> : null}
            {description ? <Text style={styles.description}>{description}</Text> : null}

            {/* 3 info-tiles matching ITI-03 */}
            <View style={styles.infoTiles}>
              <View style={styles.infoTile}>
                <Text style={styles.infoTileLabel}>{tr("GIỜ MỞ", "HOURS")}</Text>
                <Text numberOfLines={2} style={[styles.infoTileVal, !isHoursVerified && styles.infoTileWarn]}>
                  {isHoursVerified ? (poi.opening_hours ?? unverified) : unverified}
                </Text>
              </View>
              <View style={styles.infoTile}>
                <Text style={styles.infoTileLabel}>{tr("GIÁ VÉ", "TICKET")}</Text>
                <Text numberOfLines={2} style={[styles.infoTileVal, !isPriceVerified && styles.infoTileWarn]}>
                  {isPriceVerified ? priceBadge : unverified}
                </Text>
              </View>
              <View style={styles.infoTile}>
                <Text style={styles.infoTileLabel}>{tr("THỜI LƯỢNG", "DURATION")}</Text>
                <Text numberOfLines={2} style={styles.infoTileVal}>
                  {visitDurationLabel ?? unverified}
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
                <Pressable accessibilityLabel={tr("Chỉ đường trên Google Maps", "Directions in Google Maps")} accessibilityRole="button" onPress={openDirections} style={styles.secondaryChip} testID="poi-open-google-maps-btn">
                  <Route color={tokens.color.roamBlue} size={16} strokeWidth={2} /><Text style={styles.secondaryChipText}>{tr("Chỉ đường", "Directions")}</Text>
                </Pressable>
              ) : null}
              {onLocateOnMap ? <Pressable accessibilityLabel={tr("Định vị trên bản đồ", "Show on map")} accessibilityRole="button" onPress={() => onLocateOnMap(poi)} style={styles.secondaryChip}><MapPin color={tokens.color.roamBlue} size={16} strokeWidth={2} /><Text style={styles.secondaryChipText}>{tr("Định vị trên bản đồ", "Show on map")}</Text></Pressable> : null}
              {onCheckNearbyRestrictions ? (
                <Pressable
                  accessibilityLabel={tr("Kiểm tra giới hạn hoặc nguy hiểm trong bán kính 50m", "Check restrictions or hazards within 50 m")}
                  accessibilityRole="button"
                  disabled={checkingRestrictions}
                  onPress={() => void handleCheckRestrictions()}
                  style={[styles.secondaryChip, styles.restrictionChip]}
                  testID="poi-check-nearby-restrictions-btn"
                >
                  <ShieldAlert color={tokens.color.alertRed} size={16} strokeWidth={2} />
                  <Text style={[styles.secondaryChipText, styles.restrictionChipText]}>
                    {checkingRestrictions ? tr("Đang kiểm tra (50m)...", "Checking (50 m)...") : tr("Giới hạn / nguy hiểm (50m)", "Restrictions / hazards (50 m)")}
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
                      ? tr(`Tìm thấy ${nearbyRestrictions.length} lưu ý hạn chế / nguy hiểm trong bán kính 50m`, `Found ${nearbyRestrictions.length} restriction / hazard notes within 50 m`)
                      : tr("Không có vùng hạn chế nào trong bán kính 50m", "No restricted areas within 50 m")}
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
                        ? tr("Nằm trong vùng cảnh báo", "Inside the warning area")
                        : tr(`Cách ranh giới ~${Math.round(area.distance_meters)} m`, `~${Math.round(area.distance_meters)} m from the boundary`)}
                    </Text>
                  </View>
                ))}
                {nearbyRestrictions.length > 0 ? (
                  <Text style={styles.restrictionAdvisory}>
                    {tr("Lưu ý an toàn khi tham quan — địa điểm vẫn được giữ trong lịch trình nếu bạn tuân thủ hướng dẫn.", "Visit safely — the place stays in your itinerary as long as you follow the guidance.")}
                  </Text>
                ) : null}
              </View>
            ) : null}

            {verifiedImageUrl && extra.imageCaptionVi ? <Text style={styles.imageCaptionText}>{extra.imageCaptionVi}</Text> : null}
            {verifiedImageUrl && (poi.imageSourceUrl || poi.imageLicense) ? (
              <Text style={styles.imageAttributionText}>{tr("Ảnh", "Photo")}: {poi.imageSourceUrl || tr("Nguồn đã xác minh", "Verified source")}{poi.imageLicense ? ` · ${formatPoiLicense(poi.imageLicense, language) ?? ""}` : ""}</Text>
            ) : null}

            {description ? (
              <View style={styles.highlightCard}>
                <View style={styles.highlightHeader}>
                  <Sparkles size={16} color={tokens.color.limeInk} />
                  <Text style={styles.highlightTitle}>{tr("Điểm nổi bật theo gợi ý AI", "AI-suggested highlights")}</Text>
                </View>
                <Text style={styles.highlightContent}>{description}</Text>
              </View>
            ) : null}

            {/* Information Grid */}
            <View style={styles.infoCard}>
              {/* Opening Hours */}
              <View style={styles.infoRow}>
                <Clock size={16} color={tokens.color.primary} />
                <View style={styles.infoCol}>
                  <Text style={styles.infoLabel}>{hoursAreReception ? tr("Giờ lễ tân", "Reception hours") : tr("Giờ mở cửa", "Opening hours")}</Text>
                  <Text
                    style={[
                      styles.infoValue,
                      !isHoursVerified && styles.textUnverified
                    ]}
                  >
                    {isHoursVerified ? poi.opening_hours : unverified}
                  </Text>
                  {extra.opening_hours_scope ? (
                    <Text style={styles.infoSubtle}>
                      {tr("Phạm vi giờ", "Hours apply to")}: {extra.opening_hours_scope}
                    </Text>
                  ) : null}
                  {extra.last_entry_time ? (
                    <Text style={styles.infoSubtle}>
                      {tr("Nhận khách cuối", "Last entry")}: {extra.last_entry_time}
                    </Text>
                  ) : null}
                  {extra.reception_hours && !hoursAreReception ? (
                    <Text style={styles.infoSubtle}>
                      {tr("Giờ lễ tân", "Reception hours")}: {extra.reception_hours}
                    </Text>
                  ) : null}
                  {extra.check_in_time || extra.check_out_time ? (
                    <Text style={styles.infoSubtle}>
                      {tr("Nhận phòng", "Check-in")}: {extra.check_in_time ?? unverified} · {tr("Trả phòng", "Check-out")}:{" "}
                      {extra.check_out_time ?? unverified}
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
                    {isHoursVerified ? tr("Đã xác minh", "Verified") : unverified}
                  </Text>
                </View>
              </View>

              <View style={styles.rowDivider} />

              {/* Ticket Price */}
              <View style={styles.infoRow}>
                <Ticket size={16} color={tokens.color.primary} />
                <View style={styles.infoCol}>
                  <Text style={styles.infoLabel}>{tr("Giá vé tham quan", "Admission")}</Text>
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
                        tr("Chưa xác minh giá", "Price unverified")
                      )
                    ) : (
                      tr("Chưa xác minh giá", "Price unverified")
                    )}
                  </Text>
                  {extra.ticket_price_scope ? (
                    <Text style={styles.infoSubtle}>
                      {tr("Áp dụng", "Applies to")}: {extra.ticket_price_scope}
                    </Text>
                  ) : null}
                  {extra.ticket_price_note ? (
                    <Text style={styles.infoSubtle}>
                      {tr("Lưu ý giá vé", "Ticket note")}: {extra.ticket_price_note}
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
                    {isPriceVerified ? tr("Đã xác minh", "Verified") : unverified}
                  </Text>
                </View>
              </View>

              {/* Visit duration is shown once, in the THỜI LƯỢNG summary tile above. */}

              {/* Best time to visit if available */}
              {poi.best_time_to_visit ? (
                <>
                  <View style={styles.rowDivider} />
                  <View style={styles.infoRow}>
                    <Calendar size={16} color={tokens.color.primary} />
                    <View style={styles.infoCol}>
                      <Text style={styles.infoLabel}>{tr("Thời điểm lý tưởng nhất", "Best time to visit")}</Text>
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
                      <Text style={styles.infoLabel}>{tr("Quy định vận hành", "Operating rules")}</Text>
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
                      <Text style={styles.infoLabel}>{tr("Lịch lễ", "Mass schedule")}</Text>
                      {extra.mass_schedule.weekday && extra.mass_schedule.weekday.length > 0 ? (
                        <Text style={styles.infoSubtle}>
                          {tr("Ngày thường", "Weekdays")}: {extra.mass_schedule.weekday.join(", ")}
                        </Text>
                      ) : null}
                      {extra.mass_schedule.sunday && extra.mass_schedule.sunday.length > 0 ? (
                        <Text style={styles.infoSubtle}>
                          {tr("Chủ nhật", "Sunday")}: {extra.mass_schedule.sunday.join(", ")}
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
                <Text style={styles.sectionLabel}>{tr("Thẻ chủ đề", "Tags")}</Text>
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
                <Text style={styles.attributionTitle}>{tr("Minh bạch nguồn dữ liệu", "Data sources")}</Text>
              </View>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>{tr("Nguồn", "Source")}: </Text>
                <Text style={styles.attrValue}>{poi.source_url || unverified}</Text>
              </Text>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>{tr("Giấy phép", "License")}: </Text>
                <Text style={styles.attrValue}>{formatPoiLicense(poi.license, language) || unverified}</Text>
              </Text>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>{tr("Ngày xác minh", "Verified on")}: </Text>
                <Text style={styles.attrValue}>{poi.verified_at || unverified}</Text>
              </Text>
            </View>
          </ScrollView>

          {/* Bottom CTA row matching ITI-03: Primary Thuyết minh + Tonal Forum + Tonal Edit */}
          <View style={styles.bottomCtaRow}>
            {onNarrate ? (
              <Pressable
                accessibilityLabel={tr("Đọc thuyết minh địa điểm", "Play place narration")}
                accessibilityRole="button"
                onPress={() => onNarrate(poi)}
                style={styles.narratePrimaryBtn}
                testID="poi-narrate-btn"
              >
                <MaterialIcons color={tokens.color.white} name="headphones" size={20} />
                <Text style={styles.narratePrimaryText}>{tr("Thuyết minh", "Narration")}</Text>
              </Pressable>
            ) : (
              <Pressable accessibilityLabel={tr("Đóng chi tiết địa điểm", "Close place details")} accessibilityRole="button" onPress={onClose} style={styles.closeActionBtn}>
                <Text style={styles.closeActionBtnText}>{tr("Đóng", "Close")}</Text>
              </Pressable>
            )}
            {onAsk ? (
              <Pressable
                accessibilityLabel={tr("Hỏi về địa điểm này", "Ask about this place")}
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
                accessibilityLabel={tr("Chỉnh sửa điểm dừng này", "Edit this stop")}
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
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  // 17-chi-tiet-dia-diem
  root: { ...StyleSheet.absoluteFill, backgroundColor: tokens.color.bg, elevation: 24, zIndex: 50 },
  hero: { backgroundColor: tokens.color.photoFallback, height: "52%", overflow: "hidden" },
  heroBar: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", left: 20, position: "absolute", right: 20, top: 44 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  iconSpacer: { height: 44, width: 44 },
  heroTag: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.pill, flexDirection: "row", flexShrink: 1, gap: 4, marginHorizontal: 10, paddingHorizontal: 12, paddingVertical: 6 },
  heroTagText: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.semibold, fontSize: 12 },
  sheet: { backgroundColor: tokens.color.card, borderTopLeftRadius: tokens.radius.sheet, borderTopRightRadius: tokens.radius.sheet, flex: 1, marginTop: -32, paddingBottom: 24, paddingHorizontal: 20, paddingTop: 12 },
  grab: { alignSelf: "center", backgroundColor: tokens.color.mistTrack, borderRadius: 99, height: 4, marginBottom: 16, width: 40 },
  infoTiles: { flexDirection: "row", gap: 8 },
  infoTile: { backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.lg, flex: 1, gap: 4, minWidth: 0, padding: 12 },
  infoTileLabel: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 10.5, letterSpacing: 0.7, textTransform: "uppercase" },
  infoTileVal: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 13.5, lineHeight: 19 },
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
  narratePrimaryText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 15 },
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
  description: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20.9, marginTop: -8 },
  shadowBadge: { ...tokens.shadow.card },
  ctaRow: { flexDirection: "row", gap: 10, marginTop: 6 },
  cta: { alignItems: "center", borderRadius: tokens.radius.pill, flexDirection: "row", gap: 8, height: 54, justifyContent: "center", paddingHorizontal: 18 },
  ctaOutline: { backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderWidth: 1.5, flex: 1 },
  ctaLime: { backgroundColor: tokens.color.lime, flex: 1.3 },
  ctaText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 14 },
  secondaryActions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  secondaryChip: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderRadius: tokens.radius.pill, borderWidth: 1.5, flexDirection: "row", gap: 6, height: 44, paddingHorizontal: 16 },
  secondaryChipText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13 },
  restrictionChip: { borderColor: tokens.color.red },
  restrictionChipText: { color: tokens.color.red },
  restrictionCard: { backgroundColor: tokens.color.card, borderColor: tokens.color.red, borderRadius: 16, borderWidth: 1, gap: 8, padding: 14 },
  restrictionHeader: { alignItems: "center", flexDirection: "row", gap: 8 },
  restrictionTitle: { color: tokens.color.red, flex: 1, fontFamily: tokens.font.bold, fontSize: 13 },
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
  titleVi: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.heading, letterSpacing: -0.4, lineHeight: 28.8, marginTop: -6 },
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
  highlightTitle: { color: tokens.color.limeInk, fontFamily: tokens.font.bold, fontSize: 13.5 },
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
    fontSize: 13.5,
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
    fontSize: 13.5,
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
    fontSize: 13.5,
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
    fontSize: 13.5,
    fontWeight: "700",
    color: tokens.color.primary
  },
  closeActionBtn: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.pill, height: 48, justifyContent: "center", marginTop: 8 },
  closeActionBtnText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 14 }
});
