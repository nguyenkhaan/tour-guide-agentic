import { useEffect, useMemo, useState } from "react";
import {
  Image,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Clock, List, MapPin, Search, Tag, Ticket, Timer, X } from "lucide-react-native";

import { AppButton } from "../../../components/AppButton";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { ChoiceChip } from "../../../components/FormControls";
import { tokens } from "../../../theme/tokens";
import {
  formatAccessStatusVi,
  formatPoiPriceSummaryVi,
  formatVisitDurationVi,
  getCategoryLabelVi,
  isPoiImageVerified,
  type DestinationId,
  type PoiMetadata
} from "../models/itineraryContracts";
import { remoteImageSource } from "../../../components/remoteImageSource";

export type PoiSortOption = "default" | "name_asc" | "price_asc" | "duration_asc";

const SORT_OPTIONS: Array<{ id: PoiSortOption; label: string }> = [
  { id: "default", label: "Mặc định" },
  { id: "name_asc", label: "Tên A-Z" },
  { id: "price_asc", label: "Giá vé tăng dần" },
  { id: "duration_asc", label: "Thời lượng" }
];

function effectiveTicketPrice(poi: PoiMetadata): number {
  if (poi.price_status === "verified" && typeof poi.ticket_price_vnd === "number") {
    return poi.ticket_price_vnd;
  }
  return Number.MAX_SAFE_INTEGER;
}

function effectiveDurationMinutes(poi: PoiMetadata): number {
  if (typeof poi.avg_visit_minutes === "number" && poi.avg_visit_minutes > 0) {
    return poi.avg_visit_minutes;
  }
  if (poi.visit_duration_range_minutes) {
    return poi.visit_duration_range_minutes.min;
  }
  return Number.MAX_SAFE_INTEGER;
}

export interface AreaPoiCatalogModalProps {
  visible: boolean;
  destinationId: DestinationId;
  destinationName: string;
  pois: PoiMetadata[];
  loading?: boolean;
  error?: string | null;
  excludedPoiId?: string | null;
  actionLabel?: string;
  saving?: boolean;
  onClose: () => void;
  onRetry?: () => void;
  onSelectPoi: (poi: PoiMetadata) => void;
}

export function AreaPoiCatalogModal({
  visible,
  destinationName,
  pois,
  loading = false,
  error = null,
  excludedPoiId = null,
  actionLabel = "Chọn địa điểm",
  saving = false,
  onClose,
  onRetry,
  onSelectPoi
}: AreaPoiCatalogModalProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [sortBy, setSortBy] = useState<PoiSortOption>("default");
  const [sortMenuOpen, setSortMenuOpen] = useState(false);
  const [failedImageIds, setFailedImageIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (visible) {
      setSearchQuery("");
      setSelectedCategory("all");
      setSortBy("default");
      setSortMenuOpen(false);
    }
  }, [visible]);

  const categories = useMemo(() => {
    const seen = new Set<string>();
    for (const poi of pois) {
      if (poi.category) seen.add(poi.category);
    }
    return Array.from(seen);
  }, [pois]);

  const filteredPois = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const matched = pois.filter((poi) => {
      if (selectedCategory !== "all" && poi.category !== selectedCategory) {
        return false;
      }
      if (!query) return true;
      const haystack = [
        poi.name_vi,
        poi.name_en,
        getCategoryLabelVi(poi.category),
        ...(poi.tags ?? [])
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });

    if (sortBy === "default") return matched;

    return [...matched].sort((a, b) => {
      if (sortBy === "name_asc") {
        return a.name_vi.localeCompare(b.name_vi, "vi");
      }
      if (sortBy === "price_asc") {
        const diff = effectiveTicketPrice(a) - effectiveTicketPrice(b);
        return diff !== 0 ? diff : a.name_vi.localeCompare(b.name_vi, "vi");
      }
      const diff = effectiveDurationMinutes(a) - effectiveDurationMinutes(b);
      return diff !== 0 ? diff : a.name_vi.localeCompare(b.name_vi, "vi");
    });
  }, [pois, searchQuery, selectedCategory, sortBy]);

  const currentSortLabel = SORT_OPTIONS.find((opt) => opt.id === sortBy)?.label ?? "Mặc định";

  return (
    <Modal animationType="slide" onRequestClose={onClose} visible={visible}>
      <SafeAreaView edges={["top", "bottom"]} style={styles.root} testID="area-poi-catalog-screen">
        <View style={styles.header}>
          <View style={styles.headerTextCol}>
            <Text style={styles.headerTitle}>Địa điểm tại {destinationName}</Text>
            <Text style={styles.headerSubtitle}>
              {pois.length > 0 ? `${pois.length} địa điểm trong khu vực` : "Danh mục điểm đến"}
            </Text>
          </View>
          <Pressable
            accessibilityLabel="Đóng danh sách địa điểm"
            accessibilityRole="button"
            onPress={onClose}
            style={styles.closeBtn}
            testID="close-area-poi-catalog-btn"
          >
            <X color={tokens.color.text} size={20} />
          </Pressable>
        </View>

        <View style={styles.controlsSection}>
          <View style={styles.searchSortRow}>
            <View style={styles.searchBox}>
              <Search color={tokens.color.muted} size={18} />
              <TextInput
                accessibilityLabel="Tìm địa điểm"
                accessibilityRole="search"
                onChangeText={setSearchQuery}
                placeholder="Tìm tên địa điểm hoặc thẻ…"
                placeholderTextColor={tokens.color.muted}
                style={styles.searchInput}
                testID="area-poi-search-input"
                value={searchQuery}
              />
            </View>
            <Pressable
              accessibilityLabel={`Sắp xếp: ${currentSortLabel}`}
              accessibilityRole="button"
              onPress={() => setSortMenuOpen((open) => !open)}
              style={[styles.sortBtn, sortBy !== "default" && styles.sortBtnActive]}
              testID="area-poi-sort-btn"
            >
              <List
                color={sortBy !== "default" ? tokens.color.primary : tokens.color.text}
                size={16}
              />
              <Text style={[styles.sortBtnText, sortBy !== "default" && styles.sortBtnTextActive]}>
                {currentSortLabel}
              </Text>
            </Pressable>
          </View>

          {sortMenuOpen ? (
            <View style={styles.sortOptionsRow} testID="area-poi-sort-options">
              {SORT_OPTIONS.map((option) => (
                <ChoiceChip
                  key={option.id}
                  label={option.label}
                  onPress={() => {
                    setSortBy(option.id);
                    setSortMenuOpen(false);
                  }}
                  selected={sortBy === option.id}
                  testID={`area-poi-sort-option-${option.id}`}
                />
              ))}
            </View>
          ) : null}

          {categories.length > 0 ? (
            <ScrollView
              contentContainerStyle={styles.categoryRow}
              horizontal
              showsHorizontalScrollIndicator={false}
            >
              <ChoiceChip
                label="Tất cả"
                onPress={() => setSelectedCategory("all")}
                selected={selectedCategory === "all"}
                testID="area-poi-filter-all"
              />
              {categories.map((category) => (
                <ChoiceChip
                  key={category}
                  label={getCategoryLabelVi(category)}
                  onPress={() => setSelectedCategory(category)}
                  selected={selectedCategory === category}
                  testID={`area-poi-filter-${category}`}
                />
              ))}
            </ScrollView>
          ) : null}
        </View>

        {loading && pois.length === 0 ? (
          <ScreenLoader label="Đang tải danh sách địa điểm…" />
        ) : error && pois.length === 0 ? (
          <RetryState
            actionLabel="Thử lại"
            message={error}
            onRetry={onRetry ?? onClose}
            title="Không tải được địa điểm"
          />
        ) : (
          <ScrollView contentContainerStyle={styles.listContent}>
            {filteredPois.length === 0 ? (
              <View style={styles.emptyCard}>
                <Text style={styles.emptyTitle}>Không tìm thấy địa điểm phù hợp</Text>
                <Text style={styles.emptyMessage}>
                  Thử từ khóa khác hoặc bỏ bộ lọc danh mục đang chọn.
                </Text>
                {(searchQuery || selectedCategory !== "all") ? (
                  <AppButton
                    fullWidth={false}
                    label="Xóa bộ lọc"
                    onPress={() => {
                      setSearchQuery("");
                      setSelectedCategory("all");
                    }}
                    variant="outline"
                  />
                ) : null}
              </View>
            ) : (
              filteredPois.map((poi) => {
                const isCurrentPoi = Boolean(excludedPoiId && poi.poi_id === excludedPoiId);
                const isHoursVerified =
                  poi.opening_hours_status === "verified" && poi.opening_hours !== null;
                const priceSummary = formatPoiPriceSummaryVi(poi);
                const durationLabel = formatVisitDurationVi(poi);
                const accessLabel = formatAccessStatusVi(poi.access_status);
                const verifiedImageUrl =
                  isPoiImageVerified(poi) && !failedImageIds[poi.poi_id]
                    ? poi.imageUrl
                    : null;

                return (
                  <View
                    key={poi.poi_id}
                    style={styles.poiCard}
                    testID={`area-poi-item-${poi.poi_id}`}
                  >
                    <View style={styles.poiTopRow}>
                      {verifiedImageUrl ? (
                        <Image
                          accessibilityLabel={poi.name_vi}
                          onError={() =>
                            setFailedImageIds((prev) => ({ ...prev, [poi.poi_id]: true }))
                          }
                          resizeMode="cover"
                          source={remoteImageSource(verifiedImageUrl)}
                          style={styles.poiThumb}
                        />
                      ) : (
                        <View style={styles.poiIconFallback}>
                          <MapPin color={tokens.color.primary} size={22} />
                        </View>
                      )}

                      <View style={styles.poiTitleCol}>
                        <Text style={styles.poiNameVi}>{poi.name_vi}</Text>
                        {poi.name_en && poi.name_en !== poi.name_vi ? (
                          <Text style={styles.poiNameEn}>{poi.name_en}</Text>
                        ) : null}
                        <View style={styles.badgeRow}>
                          <View style={styles.categoryBadge}>
                            <Tag color={tokens.color.primary} size={11} />
                            <Text style={styles.categoryBadgeText}>
                              {getCategoryLabelVi(poi.category)}
                            </Text>
                          </View>
                          {accessLabel ? (
                            <View style={styles.accessBadge}>
                              <Text style={styles.accessBadgeText}>{accessLabel}</Text>
                            </View>
                          ) : null}
                        </View>
                      </View>
                    </View>

                    <View style={styles.metaList}>
                      <View style={styles.metaRow}>
                        <Clock color={tokens.color.muted} size={14} />
                        <Text style={styles.metaText}>
                          Giờ mở cửa:{" "}
                          {isHoursVerified ? poi.opening_hours : "Chưa xác minh"}
                          {poi.opening_hours_scope ? ` (${poi.opening_hours_scope})` : ""}
                        </Text>
                      </View>

                      <View style={styles.metaRow}>
                        <Ticket color={tokens.color.muted} size={14} />
                        <Text style={styles.metaText}>Giá vé: {priceSummary}</Text>
                      </View>

                      {durationLabel ? (
                        <View style={styles.metaRow}>
                          <Timer color={tokens.color.muted} size={14} />
                          <Text style={styles.metaText}>Thời lượng: {durationLabel}</Text>
                        </View>
                      ) : null}

                      {poi.ticket_price_note ? (
                        <Text style={styles.noteText}>Lưu ý: {poi.ticket_price_note}</Text>
                      ) : null}
                    </View>

                    <AppButton
                      disabled={saving || isCurrentPoi}
                      label={isCurrentPoi ? "Đang ở khung giờ này" : actionLabel}
                      loading={saving}
                      onPress={() => onSelectPoi(poi)}
                      testID={`select-and-save-poi-${poi.poi_id}`}
                    />
                  </View>
                );
              })
            )}
          </ScrollView>
        )}
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: tokens.color.background
  },
  header: {
    alignItems: "center",
    borderBottomColor: tokens.color.border,
    borderBottomWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    justifyContent: "space-between",
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm
  },
  headerTextCol: {
    flex: 1,
    gap: 2
  },
  headerTitle: {
    color: tokens.color.text,
    fontSize: 18,
    fontWeight: "800"
  },
  headerSubtitle: {
    color: tokens.color.muted,
    fontSize: 12
  },
  closeBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderRadius: tokens.radius.pill,
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  controlsSection: {
    borderBottomColor: tokens.color.border,
    borderBottomWidth: 1,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  searchSortRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  searchBox: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flex: 1,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md
  },
  searchInput: {
    color: tokens.color.text,
    flex: 1,
    fontSize: 15,
    minHeight: tokens.size.touchTarget
  },
  sortBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flexDirection: "row",
    gap: 5,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  sortBtnActive: {
    backgroundColor: tokens.color.primarySoft,
    borderColor: tokens.color.primary
  },
  sortBtnText: {
    color: tokens.color.text,
    fontSize: 13,
    fontWeight: "700"
  },
  sortBtnTextActive: {
    color: tokens.color.primary
  },
  sortOptionsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.xs
  },
  categoryRow: {
    flexDirection: "row",
    gap: tokens.spacing.xs
  },
  listContent: {
    gap: tokens.spacing.md,
    padding: tokens.spacing.md
  },
  emptyCard: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.lg
  },
  emptyTitle: {
    color: tokens.color.text,
    fontSize: 16,
    fontWeight: "700",
    textAlign: "center"
  },
  emptyMessage: {
    color: tokens.color.muted,
    fontSize: 13,
    lineHeight: 19,
    textAlign: "center"
  },
  poiCard: {
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  poiTopRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  poiThumb: {
    backgroundColor: tokens.color.subtle,
    borderRadius: tokens.radius.md,
    height: 60,
    width: 60
  },
  poiIconFallback: {
    alignItems: "center",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.md,
    height: 60,
    justifyContent: "center",
    width: 60
  },
  poiTitleCol: {
    flex: 1,
    gap: 4
  },
  poiNameVi: {
    color: tokens.color.text,
    fontSize: 16,
    fontWeight: "800"
  },
  poiNameEn: {
    color: tokens.color.muted,
    fontSize: 12
  },
  badgeRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6
  },
  categoryBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.sm,
    flexDirection: "row",
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 3
  },
  categoryBadgeText: {
    color: tokens.color.primary,
    fontSize: 11,
    fontWeight: "600"
  },
  accessBadge: {
    backgroundColor: tokens.color.successSurface,
    borderRadius: tokens.radius.sm,
    paddingHorizontal: 8,
    paddingVertical: 3
  },
  accessBadgeText: {
    color: tokens.color.successStrong,
    fontSize: 11,
    fontWeight: "700"
  },
  metaList: {
    gap: 4
  },
  metaRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6
  },
  metaText: {
    color: tokens.color.text,
    flex: 1,
    fontSize: 13
  },
  noteText: {
    color: tokens.color.muted,
    fontSize: 12,
    fontStyle: "italic"
  }
});
