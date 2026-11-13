import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import {
  Calendar,
  Clock,
  MapPin,
  Shield,
  Sparkles,
  Tag,
  Ticket,
  X
} from "lucide-react-native";
import type { PoiDisplayInfo } from "../models/itineraryContracts";
import { formatVnd, getCategoryLabelVi } from "../models/itineraryContracts";
import { tokens } from "../../../theme/tokens";

interface PoiDetailSheetProps {
  poi: PoiDisplayInfo | null;
  visible: boolean;
  onClose: () => void;
}

export function PoiDetailSheet({ poi, visible, onClose }: PoiDetailSheetProps) {
  if (!poi) return null;

  const categoryVi = getCategoryLabelVi(poi.category);
  const isHoursVerified = poi.opening_hours_status === "verified" && poi.opening_hours !== null;
  const isPriceVerified = poi.price_status === "verified" && poi.ticket_price_vnd !== null;
  const isFree = poi.ticket_price_vnd === 0;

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
            >
              <X size={20} color="#111527" />
            </Pressable>
          </View>

          <ScrollView style={styles.scrollContent} showsVerticalScrollIndicator={false}>
            {/* Badges Row */}
            <View style={styles.badgeRow}>
              <View style={styles.categoryBadge}>
                <Tag size={12} color={tokens.color.primary} />
                <Text style={styles.categoryBadgeText}>{categoryVi}</Text>
              </View>

              <View style={styles.coordBadge}>
                <MapPin size={12} color="#687087" />
                <Text style={styles.coordText}>
                  {poi.lat.toFixed(4)}, {poi.lon.toFixed(4)}
                </Text>
              </View>
            </View>

            {/* AI Highlight Section */}
            {poi.highlight_note && (
              <View style={styles.highlightCard}>
                <View style={styles.highlightHeader}>
                  <Sparkles size={16} color="#B22459" />
                  <Text style={styles.highlightTitle}>Điểm nổi bật theo gợi ý AI</Text>
                </View>
                <Text style={styles.highlightContent}>{poi.highlight_note}</Text>
              </View>
            )}

            {/* Information Grid */}
            <View style={styles.infoCard}>
              {/* Opening Hours */}
              <View style={styles.infoRow}>
                <Clock size={16} color={tokens.color.primary} />
                <View style={styles.infoCol}>
                  <Text style={styles.infoLabel}>Giờ mở cửa</Text>
                  <Text
                    style={[
                      styles.infoValue,
                      !isHoursVerified && styles.textUnverified
                    ]}
                  >
                    {isHoursVerified ? poi.opening_hours : "Chưa xác minh"}
                  </Text>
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
                      poi.ticket_price_vnd === null && styles.textUnverified
                    ]}
                  >
                    {formatVnd(poi.ticket_price_vnd)}
                  </Text>
                </View>
                <View
                  style={[
                    styles.verifyPill,
                    isPriceVerified || isFree ? styles.verifyPillOk : styles.verifyPillWarning
                  ]}
                >
                  <Text
                    style={[
                      styles.verifyPillText,
                      isPriceVerified || isFree ? styles.textOk : styles.textWarning
                    ]}
                  >
                    {isPriceVerified || isFree ? "Đã xác minh" : "Chưa xác minh"}
                  </Text>
                </View>
              </View>

              {/* Best time to visit if available */}
              {poi.best_time_to_visit && (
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
              )}
            </View>

            {/* Tags */}
            {poi.tags && poi.tags.length > 0 && (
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
            )}

            {/* Attribution & Data Verification Section */}
            <View style={styles.attributionCard}>
              <View style={styles.attributionHeader}>
                <Shield size={14} color="#687087" />
                <Text style={styles.attributionTitle}>Minh bạch nguồn dữ liệu</Text>
              </View>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>Nguồn: </Text>
                <Text style={styles.attrValue}>{poi.source_url}</Text>
              </Text>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>Giấy phép: </Text>
                <Text style={styles.attrValue}>{poi.license}</Text>
              </Text>

              <Text style={styles.attrRow}>
                <Text style={styles.attrLabel}>Ngày xác minh: </Text>
                <Text style={styles.attrValue}>{poi.verified_at}</Text>
              </Text>
            </View>
          </ScrollView>

          {/* Bottom Close Button */}
          <View style={styles.footer}>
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
    backgroundColor: "#FFFFFF",
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    maxHeight: "85%",
    paddingTop: 16,
    paddingBottom: 24,
    paddingHorizontal: 20,
    gap: 16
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
    color: "#111527",
    lineHeight: 26
  },
  titleEn: {
    fontSize: 14,
    color: "#687087",
    marginTop: 2
  },
  closeBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 22,
    backgroundColor: "#F3F4F6"
  },
  scrollContent: {
    gap: 16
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
    backgroundColor: "#F2F4FC",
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
    backgroundColor: "#F3F4F6",
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8
  },
  coordText: {
    fontSize: 11,
    color: "#4B5563"
  },
  highlightCard: {
    backgroundColor: "#FDF2F8",
    borderColor: "#FBCFE8",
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
    color: "#B22459"
  },
  highlightContent: {
    fontSize: 13,
    color: "#831843",
    lineHeight: 19
  },
  infoCard: {
    backgroundColor: "#F9FAFB",
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: "#E5E7EB",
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
    color: "#687087"
  },
  infoValue: {
    fontSize: 14,
    fontWeight: "700",
    color: "#111527",
    marginTop: 2
  },
  textUnverified: {
    color: "#D97706"
  },
  rowDivider: {
    height: 1,
    backgroundColor: "#E5E7EB"
  },
  verifyPill: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6
  },
  verifyPillOk: {
    backgroundColor: "#ECFDF5"
  },
  verifyPillWarning: {
    backgroundColor: "#FFFBEB"
  },
  verifyPillText: {
    fontSize: 10,
    fontWeight: "700"
  },
  textOk: {
    color: "#059669"
  },
  textWarning: {
    color: "#D97706"
  },
  tagsContainer: {
    gap: 6,
    marginBottom: 12
  },
  sectionLabel: {
    fontSize: 12,
    fontWeight: "700",
    color: "#373B51"
  },
  tagChipsWrapper: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6
  },
  tagChip: {
    backgroundColor: "#F3F4F6",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6
  },
  tagChipText: {
    fontSize: 11,
    color: "#4B5563"
  },
  attributionCard: {
    backgroundColor: "#F9FAFB",
    borderRadius: 10,
    padding: 10,
    gap: 4,
    borderWidth: 1,
    borderColor: "#E5E7EB",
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
    color: "#687087"
  },
  attrRow: {
    fontSize: 11,
    color: "#4B5563",
    lineHeight: 16
  },
  attrLabel: {
    fontWeight: "600",
    color: "#373B51"
  },
  attrValue: {
    color: "#687087"
  },
  footer: {
    paddingTop: 8
  },
  closeActionBtn: {
    backgroundColor: tokens.color.primary,
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: "center"
  },
  closeActionBtnText: {
    fontSize: 15,
    fontWeight: "700",
    color: "#FFFFFF"
  }
});
