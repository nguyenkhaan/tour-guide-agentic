import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useState, type ReactNode } from "react";
import { Pressable, Text, View } from "react-native";

import type { DestinationPoiSummary, GuideEntryDetail, GuideLanguage } from "../../../api/client/tourGuideApi";
import { StatusRow } from "../../../components/StatusRow";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { destinationLabel, uniqueImages } from "../../guide/guideCatalog";
import { poiCategoryMeta, type MaterialIconName } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { styles } from "./PoiDetailContent.styles";

type Props = {
  entry: GuideEntryDetail;
  language: GuideLanguage;
  /** Catalog POI (`GET /destinations/{id}/pois`): preferred source for facts and fallback image. */
  catalogPoi?: DestinationPoiSummary | null;
  /** Category when the entry carries no POI (e.g. labeled demo content). */
  category?: string | null;
  /** False hides corpus sections (catalog-only view); the screen explains why. */
  showCorpus?: boolean;
  /** Overlay controls on the full-bleed photo (back button left, `heroRight` right). */
  onBack?: () => void;
  heroRight?: ReactNode;
  /** Top inset so the overlay controls clear the status bar. */
  topInset?: number;
  /** Floating 64px blue play FAB overlapping the photo's bottom edge. */
  onPlay?: () => void;
  /** Rows rendered under the fact badges (narration / Q&A actions). */
  children?: ReactNode;
  /** Content after the corpus (sources). */
  footer?: ReactNode;
};

const UNVERIFIED = "chưa xác minh";
const COLLAPSE_AT = 420;

/** GD-02 (06-guide.html): 340px full-bleed photo with glass controls and a floating play FAB. */
export function PoiDetailContent({ entry, language, catalogPoi = null, category = null, showCorpus = true, onBack, heroRight, topInset = 0, onPlay, children, footer }: Props) {
  const poi = catalogPoi ?? entry.poi ?? null;
  const guideImages = uniqueImages([entry.poi?.primary_image, ...(entry.images ?? [])]);
  const images = guideImages.length ? guideImages : uniqueImages([catalogPoi?.primary_image]);
  const name = poi ? (language === "en" ? poi.name_en : poi.name_vi) : entry.title;
  const categoryMeta = poiCategoryMeta(poi?.category ?? category);
  const [failedUrls, setFailedUrls] = useState<string[]>([]);
  // A broken first photo (e.g. a blocked or stale URL) falls through to the next verified one.
  const hero = images.find((image) => !failedUrls.includes(image.image_url ?? "")) ?? null;
  const description = language === "vi" && hero?.caption_vi && hero.caption_vi !== name ? hero.caption_vi : null;
  const hasSources = entry.sources.length > 0;
  return (
    <View testID="poi-detail-content">
      <View style={[styles.hero, { height: 340 + topInset }]}>
        <VerifiedImage category={poi?.category ?? category} fallbackLabel={name} fill image={hero} onLoadError={(url) => setFailedUrls((current) => current.includes(url) ? current : [...current, url])} testID="poi-hero-image" />
        <View pointerEvents="none" style={styles.heroScrim} />
        {onBack || heroRight ? <View style={[styles.heroBar, { top: topInset + 12 }]}>
          {onBack ? <Pressable accessibilityLabel="Quay lại cẩm nang" accessibilityRole="button" hitSlop={4} onPress={onBack} style={styles.iconHit}>
            <View style={styles.glassButton}><MaterialIcons color={tokens.color.white} name="arrow-back-ios-new" size={18} /></View>
          </Pressable> : <View />}
          {heroRight ? <View style={styles.glassSwitch}>{heroRight}</View> : null}
        </View> : null}
        {onPlay ? <Pressable accessibilityLabel="Phát thuyết minh" accessibilityRole="button" onPress={onPlay} style={styles.play} testID="guide-play-button"><MaterialIcons color={tokens.color.white} name="play-arrow" size={32} /></Pressable> : null}
      </View>
      <View style={styles.body}>
        <Text style={styles.overline}>{`${destinationLabel(entry.destination_id)} · ${entry.kind === "topic" ? "Chủ đề địa phương" : categoryMeta.label}`.toUpperCase()}</Text>
        <Text accessibilityRole="header" style={styles.title}>{name}</Text>
        {description ? <Text style={styles.description}>{description}</Text> : null}
        <View style={styles.badges}>
          {hasSources ? <View style={[styles.factBadge, styles.factBadgeOk]}><MaterialIcons color={tokens.color.verifiedGreen} name="verified" size={13} /><Text style={[styles.factText, styles.factTextOk]}>Có nguồn</Text></View> : null}
          {poi ? <>
            <FactBadge icon="schedule" label="Giờ mở cửa" testID="poi-fact-hours" value={openingHoursLabel(poi)} />
            <FactBadge icon="confirmation-number" label={poi.category === "restaurant" ? "Chi phí" : "Giá vé"} testID="poi-fact-price" value={priceLabel(poi)} />
            <FactBadge icon="timer" label="Tham quan" testID="poi-fact-duration" value={durationLabel(poi)} />
          </> : null}
        </View>
        {hero?.attribution || hero?.license ? <Text numberOfLines={1} style={styles.credit}>Ảnh: © {hero.attribution ?? hero.license}</Text> : null}
        {children}
        {showCorpus ? entry.sections.map((section, index) => <CorpusSection content={section.content} heading={section.heading} key={`${section.heading}-${index}`} />) : null}
        {showCorpus && !entry.sections.length ? <View style={styles.notice}><StatusRow label="Nội dung chi tiết chưa khả dụng" variant="muted" /></View> : null}
        {footer}
      </View>
    </View>
  );
}

/** `.badge.ok` for a verified fact; `.badge.mist` with "chưa xác minh" when the value is missing. */
function FactBadge({ icon, label, value, testID }: { icon: MaterialIconName; label: string; value: string | null; testID: string }) {
  const ok = value !== null;
  return (
    <View accessibilityLabel={`${label}: ${value ?? UNVERIFIED}`} style={[styles.factBadge, ok ? styles.factBadgeOk : styles.factBadgeMuted]} testID={testID}>
      <MaterialIcons color={ok ? tokens.color.verifiedGreen : tokens.color.slate} name={icon} size={13} />
      <Text style={[styles.factText, ok ? styles.factTextOk : styles.factTextMuted]}>{ok ? value : <>{label}: <Text>{UNVERIFIED}</Text></>}</Text>
    </View>
  );
}

function CorpusSection({ heading, content }: { heading: string; content: string }) {
  const long = content.length > COLLAPSE_AT;
  const [expanded, setExpanded] = useState(false);
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{heading}</Text>
      <Text numberOfLines={long && !expanded ? 6 : undefined} style={styles.corpusText}>{content}</Text>
      {long ? <Pressable accessibilityRole="button" accessibilityState={{ expanded }} hitSlop={12} onPress={() => setExpanded((value) => !value)} style={styles.more}>
        <Text style={styles.moreText}>{expanded ? "Thu gọn" : "Xem thêm"}</Text>
        <MaterialIcons color={tokens.color.roamBlue} name={expanded ? "expand-less" : "expand-more"} size={18} />
      </Pressable> : null}
    </View>
  );
}

const dayLabels: Record<string, string> = { Mo: "T2", Tu: "T3", We: "T4", Th: "T5", Fr: "T6", Sa: "T7", Su: "CN" };

/** Verified opening hours in Vietnamese ("Mo-Su 07:30-16:30" → "Hằng ngày 07:30–16:30"); null when unverified. */
export function openingHoursLabel(poi: Pick<DestinationPoiSummary, "opening_hours" | "opening_hours_status">): string | null {
  const raw = poi.opening_hours?.trim();
  if (poi.opening_hours_status !== "verified" || !raw) return null;
  if (raw === "24/7" || raw === "Mo-Su 00:00-24:00" || raw === "Mo-Su 00:00-23:59") return "Mở cả ngày";
  return raw
    .replace(/\bMo-Su\b/g, "Hằng ngày")
    .replace(/\b(Mo|Tu|We|Th|Fr|Sa|Su)\b/g, (day) => dayLabels[day] ?? day)
    .replace(/-/g, "–")
    .replace(/\s*;\s*/g, " · ")
    .replace(/,(?=\S)/g, ", ");
}

function vnd(amount: number): string {
  return `${amount.toLocaleString("vi-VN")} ₫`;
}

/** Verified price only: 0 → "Miễn phí", rules/range/single price formatted; null when unverified. */
export function priceLabel(poi: DestinationPoiSummary): string | null {
  if (poi.price_status !== "verified") return null;
  const rules = (poi.ticket_prices ?? []).filter((rule) => rule.price_status === "verified");
  if (rules.length) {
    if (rules.every((rule) => rule.price_vnd === 0)) return "Miễn phí";
    return rules.slice(0, 3).map((rule) => `${rule.label_vn}: ${rule.price_vnd === 0 ? "Miễn phí" : vnd(rule.price_vnd)}`).join(" · ");
  }
  if (typeof poi.ticket_price_vnd === "number") return poi.ticket_price_vnd === 0 ? "Miễn phí" : vnd(poi.ticket_price_vnd);
  const range = [poi.ticket_price_range_vnd, poi.price_range_vnd].find((item) => item?.price_status === "verified");
  if (range) return range.min === range.max ? vnd(range.min) : `${vnd(range.min)} – ${vnd(range.max)}`;
  return null;
}

export function durationLabel(poi: DestinationPoiSummary): string | null {
  const range = poi.visit_duration_range_minutes;
  if (range) return range.min === range.max ? `${range.min} phút` : `${range.min}–${range.max} phút`;
  if (typeof poi.avg_visit_minutes === "number" && poi.avg_visit_minutes > 0) return `Khoảng ${poi.avg_visit_minutes} phút`;
  return null;
}
