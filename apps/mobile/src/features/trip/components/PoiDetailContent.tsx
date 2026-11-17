import { ScrollView, Text, View } from "react-native";

import type { GuideEntryDetail, GuideLanguage } from "../../../api/client/tourGuideApi";
import { StatusRow } from "../../../components/StatusRow";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { styles } from "./PoiDetailContent.styles";

type Props = { entry: GuideEntryDetail; language: GuideLanguage };

export function PoiDetailContent({ entry, language }: Props) {
  const poi = entry.poi;
  const images = entry.images?.length ? entry.images : (entry.poi?.primary_image ? [entry.poi.primary_image] : []);
  const name = poi ? (language === "en" ? poi.name_en : poi.name_vi) : entry.title;
  return (
    <View style={styles.container} testID="poi-detail-content">
      <View style={styles.hero}>
        <VerifiedImage aspectRatio={1.72} fallbackLabel={name} image={images[0]} testID="poi-hero-image" />
        <Text style={styles.meta}>{poi?.category ?? (entry.kind === "topic" ? "Chủ đề địa phương" : "Địa điểm")}</Text>
        <Text style={styles.title}>{name}</Text>
        <Text style={styles.excerpt}>{entry.sections[0]?.content ?? "Nội dung đang được cập nhật."}</Text>
      </View>
      {poi ? <View style={styles.facts}>
        {poi.opening_hours_status === "verified" && poi.opening_hours ? <Text style={styles.fact}><Text style={styles.factStrong}>Giờ mở cửa · </Text>{poi.opening_hours}</Text> : <StatusRow label="Chưa xác minh giờ mở cửa" />}
        {poi.price_status === "verified" && poi.ticket_price_note ? <Text style={styles.fact}><Text style={styles.factStrong}>Chi phí · </Text>{poi.ticket_price_note}</Text> : <StatusRow label="Chưa xác minh giá" />}
        {poi.avg_visit_minutes ? <Text style={styles.fact}><Text style={styles.factStrong}>Thời lượng · </Text>{poi.avg_visit_minutes} phút</Text> : null}
      </View> : null}
      {images.length > 1 ? <View style={styles.section}>
        <Text style={styles.sectionTitle}>Hình ảnh địa điểm</Text>
        <ScrollView horizontal contentContainerStyle={styles.galleryRow} showsHorizontalScrollIndicator={false}>
          {images.slice(1, 5).map((image, index) => <View key={image.poi_image_id ?? `${image.image_url}-${index}`} style={styles.galleryItem}><VerifiedImage aspectRatio={1.15} fallbackLabel={name} image={image} /></View>)}
        </ScrollView>
      </View> : null}
      {entry.sections.map((section, index) => <View key={`${section.heading}-${index}`} style={styles.section}>
        <Text style={styles.sectionTitle}>{section.heading}</Text>
        <Text style={styles.body}>{section.content}</Text>
      </View>)}
      {!entry.sections.length ? <Text style={styles.unavailable}>Nội dung chi tiết chưa khả dụng.</Text> : null}
    </View>
  );
}
