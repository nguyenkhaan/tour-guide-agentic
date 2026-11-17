import {
  BookOpenText,
  ChevronDown,
  ChevronUp,
  Clock,
  History,
  Images,
  Landmark,
  Lightbulb,
  MapPin,
  Route,
  Sparkles,
  Ticket,
  Timer,
  UtensilsCrossed,
  type LucideIcon
} from "lucide-react-native";
import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";

import type { DestinationPoiSummary, GuideEntryDetail, GuideLanguage } from "../../../api/client/tourGuideApi";
import { IconBadge } from "../../../components/IconBadge";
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
};

const UNVERIFIED = "Chưa xác minh";
const COLLAPSE_AT = 420;

export function PoiDetailContent({ entry, language, catalogPoi = null, category = null, showCorpus = true }: Props) {
  const poi = catalogPoi ?? entry.poi ?? null;
  const images = uniqueImages([catalogPoi?.primary_image, entry.poi?.primary_image, ...(entry.images ?? [])]);
  const name = poi ? (language === "en" ? poi.name_en : poi.name_vi) : entry.title;
  const categoryMeta = poiCategoryMeta(poi?.category ?? category);
  const CategoryIcon = categoryMeta.Icon;
  const hero = images[0] ?? null;
  return (
    <View style={styles.container} testID="poi-detail-content">
      <VerifiedImage aspectRatio={16 / 9} category={poi?.category ?? category} fallbackLabel={name} image={hero} showAttribution testID="poi-hero-image" />
      <View style={styles.hero}>
        <View style={styles.chipRow}>
          <View style={styles.chip}><CategoryIcon color={tokens.color.primary} size={14} /><Text numberOfLines={1} style={styles.chipText}>{entry.kind === "topic" ? "Chủ đề địa phương" : categoryMeta.label}</Text></View>
          <View style={styles.chip}><MapPin color={tokens.color.primary} size={14} /><Text numberOfLines={1} style={styles.chipText}>{destinationLabel(entry.destination_id)}</Text></View>
        </View>
        <Text accessibilityRole="header" style={styles.title}>{name}</Text>
        {hero?.caption_vi && language === "vi" && hero.caption_vi !== name ? <Text style={styles.caption}>{hero.caption_vi}</Text> : null}
      </View>
      {poi ? <View style={styles.facts} testID="poi-facts">
        <FactRow Icon={Clock} label="Giờ mở cửa" testID="poi-fact-hours" value={openingHoursLabel(poi)} />
        <FactRow Icon={Ticket} label={poi.category === "restaurant" ? "Chi phí tham khảo" : "Giá vé"} testID="poi-fact-price" value={priceLabel(poi)} />
        <FactRow Icon={Timer} label="Thời gian tham quan" testID="poi-fact-duration" value={durationLabel(poi)} />
      </View> : null}
      {images.length > 1 ? <View style={styles.section}>
        <SectionHeader Icon={Images} title="Hình ảnh địa điểm" />
        <ScrollView horizontal contentContainerStyle={styles.galleryRow} showsHorizontalScrollIndicator={false}>
          {images.slice(1, 6).map((image, index) => <View key={image.poi_image_id ?? `${image.image_url}-${index}`} style={styles.galleryItem}><VerifiedImage aspectRatio={4 / 3} category={poi?.category ?? category} compact fallbackLabel={name} image={image} /></View>)}
        </ScrollView>
      </View> : null}
      {showCorpus ? entry.sections.map((section, index) => <CorpusSection content={section.content} heading={section.heading} key={`${section.heading}-${index}`} />) : null}
      {showCorpus && !entry.sections.length ? <StatusRow label="Nội dung chi tiết chưa khả dụng" variant="muted" /> : null}
    </View>
  );
}

function FactRow({ Icon, label, value, testID }: { Icon: LucideIcon; label: string; value: string | null; testID: string }) {
  const known = value !== null;
  return (
    <View style={styles.factRow} testID={testID}>
      <IconBadge Icon={Icon} size="sm" tone={known ? "primary" : "neutral"} />
      <View style={styles.factCopy}>
        <Text style={styles.factLabel}>{label}</Text>
        <Text style={[styles.factValue, !known && styles.factUnverified]}>{value ?? UNVERIFIED}</Text>
      </View>
    </View>
  );
}

function CorpusSection({ heading, content }: { heading: string; content: string }) {
  const long = content.length > COLLAPSE_AT;
  const [expanded, setExpanded] = useState(false);
  const Toggle = expanded ? ChevronUp : ChevronDown;
  return (
    <View style={styles.section}>
      <SectionHeader Icon={sectionIcon(heading)} title={heading} />
      <Text numberOfLines={long && !expanded ? 6 : undefined} style={styles.body}>{content}</Text>
      {long ? <Pressable accessibilityRole="button" accessibilityState={{ expanded }} hitSlop={12} onPress={() => setExpanded((value) => !value)} style={styles.more}>
        <Text style={styles.moreText}>{expanded ? "Thu gọn" : "Xem thêm"}</Text>
        <Toggle color={tokens.color.primary} size={16} />
      </Pressable> : null}
    </View>
  );
}

const sectionIconRules: Array<{ pattern: RegExp; Icon: LucideIcon }> = [
  { pattern: /lich su|history|nguon goc|origin/, Icon: History },
  { pattern: /kien truc|architecture|cong trinh/, Icon: Landmark },
  { pattern: /am thuc|mon an|food|dish|thuc don|menu/, Icon: UtensilsCrossed },
  { pattern: /luu y|meo|tips?|kinh nghiem|note|advice/, Icon: Lightbulb },
  { pattern: /di chuyen|duong di|getting|how to get|vi tri|location/, Icon: Route },
  { pattern: /gio|thoi gian|hours|time/, Icon: Clock },
  { pattern: /noi bat|trai nghiem|highlight|experience|hoat dong/, Icon: Sparkles }
];

function sectionIcon(heading: string): LucideIcon {
  const key = heading.toLocaleLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d");
  return sectionIconRules.find((rule) => rule.pattern.test(key))?.Icon ?? BookOpenText;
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
