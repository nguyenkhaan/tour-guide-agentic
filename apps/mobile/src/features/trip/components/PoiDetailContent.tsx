import { ChevronDown, ChevronLeft, ChevronUp, Clock, Play, Ticket, Timer, type LucideIcon } from "lucide-react-native";
import { useState, type ReactNode } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";

import type { DestinationPoiSummary, GuideEntryDetail, GuideLanguage } from "../../../api/client/tourGuideApi";
import { Badge } from "../../../components/Badge";
import { MonoLabel } from "../../../components/MonoLabel";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { destinationLabel, uniqueImages } from "../../guide/guideCatalog";
import { poiCategoryMeta } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { styles } from "./PoiDetailContent.styles";

type Props = {
  entry: GuideEntryDetail;
  language: GuideLanguage;
  /** Catalog POI (`GET /destinations/{id}/pois`): preferred source for facts and the licensed primary image. */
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
  /** Floating lime play button on the sheet edge. */
  onPlay?: () => void;
  /** Rows rendered under the fact badges (narration / Q&A actions). */
  children?: ReactNode;
  /** Content after the corpus (sources). */
  footer?: ReactNode;
};

const UNVERIFIED = "chưa xác minh";
const COLLAPSE_AT = 420;

/** 25-chi-tiet-dia-diem: full-bleed photo, ivory sheet with a floating lime play button. */
export function PoiDetailContent({ entry, language, catalogPoi = null, category = null, showCorpus = true, onBack, heroRight, topInset = 0, onPlay, children, footer }: Props) {
  const poi = catalogPoi ?? entry.poi ?? null;
  const images = uniqueImages([catalogPoi?.primary_image, entry.poi?.primary_image, ...(entry.images ?? [])]);
  const name = poi ? (language === "en" ? poi.name_en : poi.name_vi) : entry.title;
  const categoryMeta = poiCategoryMeta(poi?.category ?? category);
  const [failedUrls, setFailedUrls] = useState<string[]>([]);
  // A broken first photo (e.g. a blocked or stale URL) falls through to the next verified one.
  const hero = images.find((image) => !failedUrls.includes(image.image_url ?? "")) ?? null;
  const description = language === "vi" && hero?.caption_vi && hero.caption_vi !== name ? hero.caption_vi : null;
  const hasSources = entry.sources.length > 0;
  return (
    <View testID="poi-detail-content">
      <View style={[styles.hero, { height: 330 + topInset }]}>
        <VerifiedImage category={poi?.category ?? category} fallbackLabel={name} fill image={hero} onLoadError={(url) => setFailedUrls((current) => current.includes(url) ? current : [...current, url])} testID="poi-hero-image" />
        {onBack || heroRight ? <View style={[styles.heroBar, { top: topInset + 12 }]}>
          {onBack ? <Pressable accessibilityLabel="Quay lại cẩm nang" accessibilityRole="button" hitSlop={6} onPress={onBack} style={styles.iconButton}><ChevronLeft color={tokens.color.ink} size={22} strokeWidth={1.9} /></Pressable> : <View />}
          {heroRight}
        </View> : null}
      </View>
      <View style={styles.sheet}>
        {onPlay ? <Pressable accessibilityLabel="Phát thuyết minh" accessibilityRole="button" onPress={onPlay} style={styles.play} testID="guide-play-button"><Play color={tokens.color.ink} size={22} strokeWidth={1.9} /></Pressable> : null}
        <MonoLabel>{`${destinationLabel(entry.destination_id)} · ${entry.kind === "topic" ? "Chủ đề địa phương" : categoryMeta.label}`}</MonoLabel>
        <Text accessibilityRole="header" style={styles.title}>{name}</Text>
        {description ? <Text style={styles.description}>{description}</Text> : null}
        <View style={styles.badges}>
          {poi ? <>
            <FactBadge Icon={Clock} label="Giờ mở cửa" testID="poi-fact-hours" value={openingHoursLabel(poi)} />
            <FactBadge Icon={Ticket} label={poi.category === "restaurant" ? "Chi phí" : "Giá vé"} testID="poi-fact-price" value={priceLabel(poi)} />
            <FactBadge Icon={Timer} label="Tham quan" testID="poi-fact-duration" value={durationLabel(poi)} />
          </> : null}
          {hasSources ? <Badge label="Có nguồn" tone="green" /> : null}
        </View>
        {hero?.attribution || hero?.license ? <Text numberOfLines={1} style={styles.credit}>Ảnh: © {hero.attribution ?? hero.license}</Text> : null}
        {children}
      </View>
      {images.filter((image) => image !== hero && !failedUrls.includes(image.image_url ?? "")).length > 0 ? <>
        <SectionHeader spaced title="Hình ảnh địa điểm" />
        <ScrollView horizontal contentContainerStyle={styles.galleryRow} showsHorizontalScrollIndicator={false} style={styles.bleed}>
          {images.filter((image) => image !== hero && !failedUrls.includes(image.image_url ?? "")).slice(0, 5).map((image, index) => <View key={image.poi_image_id ?? `${image.image_url}-${index}`} style={styles.galleryItem}><VerifiedImage category={poi?.category ?? category} compact fallbackLabel={name} fill image={image} /></View>)}
        </ScrollView>
      </> : null}
      {showCorpus ? entry.sections.map((section, index) => <CorpusSection content={section.content} heading={section.heading} key={`${section.heading}-${index}`} />) : null}
      {showCorpus && !entry.sections.length ? <View style={styles.notice}><StatusRow label="Nội dung chi tiết chưa khả dụng" variant="muted" /></View> : null}
      {footer}
    </View>
  );
}

function FactBadge({ Icon, label, value, testID }: { Icon: LucideIcon; label: string; value: string | null; testID: string }) {
  return (
    <View style={[styles.factBadge, value === null && styles.factBadgeMuted]} testID={testID}>
      <Icon color={tokens.color.ink} size={16} strokeWidth={1.9} />
      <Text style={styles.factText}>{label}: <Text>{value ?? UNVERIFIED}</Text></Text>
    </View>
  );
}

function CorpusSection({ heading, content }: { heading: string; content: string }) {
  const long = content.length > COLLAPSE_AT;
  const [expanded, setExpanded] = useState(false);
  const Toggle = expanded ? ChevronUp : ChevronDown;
  return (
    <View>
      <SectionHeader spaced title={heading} />
      <Text numberOfLines={long && !expanded ? 6 : undefined} style={styles.body}>{content}</Text>
      {long ? <Pressable accessibilityRole="button" accessibilityState={{ expanded }} hitSlop={12} onPress={() => setExpanded((value) => !value)} style={styles.more}>
        <Text style={styles.moreText}>{expanded ? "Thu gọn" : "Xem thêm"}</Text>
        <Toggle color={tokens.color.primary} size={16} />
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
