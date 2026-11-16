import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Modal,
  Pressable,
  Text,
  useWindowDimensions,
  View
} from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import {
  Calendar,
  Check,
  ChevronRight,
  Clock,
  List,
  MapPin,
  Sparkles,
  Trash2
} from "lucide-react-native";

import { asApiClientError } from "../../api/client/errors";
import type { TourGuideApi, TripResponse } from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../components/BottomNavigator";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./PlansListScreen.styles";

export interface PlansListScreenProps {
  apiOverride?: Pick<
    TourGuideApi,
    "listTrips" | "getDestinations" | "getProfile" | "updateProfile"
  > &
    Partial<Pick<TourGuideApi, "deleteTrip">>;
}

type Props = NativeStackScreenProps<RootStackParamList, "PlansList"> & PlansListScreenProps;

type ListState = "loading" | "ready" | "unauthorized" | "unavailable";
type DestinationFilter = "all" | "da-lat" | "nha-trang";
type SortOrder = "newest" | "oldest";

const TABLET_BREAKPOINT_PX = 600;

const DESTINATION_FILTER_OPTIONS: Array<{ id: DestinationFilter; label: string }> = [
  { id: "all", label: "Tất cả" },
  { id: "da-lat", label: "Đà Lạt" },
  { id: "nha-trang", label: "Nha Trang" }
];

function formatDateVi(isoDate: string | null | undefined): string {
  if (!isoDate) return "";
  const parts = isoDate.split("-");
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  return isoDate;
}

function formatDateRange(startDate: string | null | undefined, endDate: string | null | undefined): string {
  if (!startDate && !endDate) return "Chưa chọn ngày";
  if (startDate && endDate) return `${formatDateVi(startDate)} – ${formatDateVi(endDate)}`;
  return formatDateVi(startDate || endDate);
}

function destinationLabel(trip: TripResponse): string {
  if (trip.requested_destination) return trip.requested_destination;
  if (trip.destination_id === "da-lat") return "Đà Lạt";
  if (trip.destination_id === "nha-trang") return "Nha Trang";
  return trip.destination_id || "Chưa chọn điểm đến";
}

function isDraftPlan(trip: TripResponse): boolean {
  if (trip.itinerary_confirmation === "confirmed") return false;
  if (trip.status === "completed" || trip.status === "cancelled") return false;
  return trip.itinerary_confirmation === "draft" || trip.status === "draft";
}

function formatCreatedAtVi(isoDateTime: string | null | undefined): string {
  if (!isoDateTime) return "Chưa xác minh";
  const parsed = new Date(isoDateTime);
  if (Number.isNaN(parsed.getTime())) return "Chưa xác minh";
  const day = String(parsed.getDate()).padStart(2, "0");
  const month = String(parsed.getMonth() + 1).padStart(2, "0");
  const year = parsed.getFullYear();
  return `Tạo ngày ${day}/${month}/${year}`;
}

function readTripBudgetVnd(profile: TripResponse["profile"]): number | null {
  if (!profile || typeof profile !== "object") return null;
  const budget = (profile as Record<string, unknown>).budget_vnd;
  if (!budget || typeof budget !== "object") return null;
  const total = (budget as Record<string, unknown>).total;
  return typeof total === "number" && Number.isFinite(total) && total > 0 ? total : null;
}

export function PlansListScreen({ navigation, apiOverride }: Props) {
  const { api: authApi, logout } = useAuth();
  const { draft, updateDraft } = useTripDraft();
  const plansApi = apiOverride ?? authApi;
  const deleteTripApi = apiOverride?.deleteTrip ?? authApi.deleteTrip;
  const { width: viewportWidth } = useWindowDimensions();
  const isTablet = viewportWidth >= TABLET_BREAKPOINT_PX;

  const [listState, setListState] = useState<ListState>("loading");
  const [listErrorMessage, setListErrorMessage] = useState<string>("");
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [destinationFilter, setDestinationFilter] = useState<DestinationFilter>("all");
  const [sortOrder, setSortOrder] = useState<SortOrder>("newest");

  const [selectionMode, setSelectionMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [deletingTrips, setDeletingTrips] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const loadTrips = useCallback(async () => {
    setListState("loading");
    setListErrorMessage("");
    try {
      const response = await plansApi.listTrips();
      if (!mountedRef.current) return;
      setTrips(response.items ?? []);
      setListState("ready");
    } catch (error) {
      if (!mountedRef.current) return;
      const clientError = asApiClientError(error);
      setListErrorMessage(clientError.message);
      setListState(clientError.kind === "unauthorized" ? "unauthorized" : "unavailable");
    }
  }, [plansApi]);

  useEffect(() => {
    void loadTrips();
  }, [loadTrips]);

  useEffect(() => {
    if (typeof navigation?.addListener !== "function") {
      return undefined;
    }
    return navigation.addListener("focus", () => {
      void loadTrips();
    });
  }, [loadTrips, navigation]);

  const selectTab = (tab: FooterTab) => {
    navigateFooterTab(navigation, tab, "plan");
  };

  const handleOpenCreate = () => {
    navigation.navigate("CreateTrip");
  };

  const filteredTrips = useMemo(() => {
    const matched =
      destinationFilter === "all"
        ? trips
        : trips.filter((trip) => trip.destination_id === destinationFilter);
    return [...matched].sort((a, b) => {
      const timeA = Date.parse(a.created_at);
      const timeB = Date.parse(b.created_at);
      const safeA = Number.isFinite(timeA) ? timeA : 0;
      const safeB = Number.isFinite(timeB) ? timeB : 0;
      return sortOrder === "newest" ? safeB - safeA : safeA - safeB;
    });
  }, [destinationFilter, sortOrder, trips]);

  const enterSelectionMode = (tripId: string) => {
    setSelectionMode(true);
    setDeleteError(null);
    setSelectedIds((current) => (current.includes(tripId) ? current : [...current, tripId]));
  };

  const exitSelectionMode = () => {
    setSelectionMode(false);
    setSelectedIds([]);
    setDeleteModalOpen(false);
    setDeleteError(null);
  };

  const toggleSelectedTrip = (tripId: string) => {
    setSelectedIds((current) =>
      current.includes(tripId) ? current.filter((id) => id !== tripId) : [...current, tripId]
    );
  };

  const allVisibleSelected =
    filteredTrips.length > 0 && filteredTrips.every((trip) => selectedIds.includes(trip.trip_id));

  const toggleSelectAll = () => {
    if (allVisibleSelected) {
      const visibleSet = new Set(filteredTrips.map((trip) => trip.trip_id));
      setSelectedIds((current) => current.filter((id) => !visibleSet.has(id)));
      return;
    }
    const merged = new Set(selectedIds);
    for (const trip of filteredTrips) {
      merged.add(trip.trip_id);
    }
    setSelectedIds(Array.from(merged));
  };

  const handleConfirmBulkDelete = async () => {
    if (selectedIds.length === 0 || deletingTrips || !deleteTripApi) return;
    setDeletingTrips(true);
    setDeleteError(null);
    const deletedIds: string[] = [];
    let firstError: unknown = null;

    for (const targetId of selectedIds) {
      try {
        await deleteTripApi(targetId);
        deletedIds.push(targetId);
      } catch (error) {
        if (!firstError) firstError = error;
      }
    }

    if (!mountedRef.current) return;

    if (deletedIds.length > 0) {
      const deletedSet = new Set(deletedIds);
      setTrips((current) => current.filter((item) => !deletedSet.has(item.trip_id)));
      if (
        (draft.trip?.trip_id && deletedSet.has(draft.trip.trip_id)) ||
        (draft.itinerary?.trip_id && deletedSet.has(draft.itinerary.trip_id))
      ) {
        updateDraft({ trip: null, itinerary: null });
      }
      setSelectedIds((current) => current.filter((id) => !deletedSet.has(id)));
    }

    if (firstError) {
      const clientError = asApiClientError(firstError);
      setDeleteError(clientError.message || "Không thể xóa một số kế hoạch. Vui lòng thử lại.");
      setDeletingTrips(false);
      return;
    }

    setDeletingTrips(false);
    setDeleteModalOpen(false);
    setSelectionMode(false);
    setSelectedIds([]);
  };

  const renderBody = () => {
    if (listState === "loading") {
      return <ScreenLoader label="Đang tải danh sách kế hoạch…" />;
    }

    if (listState === "unauthorized") {
      return (
        <RetryState
          actionLabel="Đăng xuất"
          message={listErrorMessage || "Phiên đăng nhập đã hết hạn."}
          onRetry={() => void logout()}
          title="Phiên hết hạn"
        />
      );
    }

    if (listState === "unavailable") {
      return (
        <RetryState
          actionLabel="Tải lại"
          message={listErrorMessage || "Không thể kết nối máy chủ. Vui lòng thử lại."}
          onRetry={() => void loadTrips()}
          title="Không thể tải kế hoạch"
        />
      );
    }

    if (trips.length === 0) {
      return (
        <View style={styles.emptyCard} testID="plans-empty-state">
          <View style={styles.emptyIconWrap}>
            <Sparkles color={tokens.color.primary} size={26} />
          </View>
          <Text style={styles.emptyTitle}>Danh sách kế hoạch đang trống</Text>
          <Text style={styles.emptyMessage}>
            Tạo kế hoạch đầu tiên với AI dựa trên sở thích du lịch trong hồ sơ của bạn.
          </Text>
          <AppButton
            label="Tạo kế hoạch"
            onPress={handleOpenCreate}
            testID="plans-create-btn"
          />
        </View>
      );
    }

    return (
      <>
        <View style={styles.compactBar} testID="plans-filter-sort-bar">
          <View style={styles.filterPillGroup}>
            {DESTINATION_FILTER_OPTIONS.map((opt) => {
              const selected = destinationFilter === opt.id;
              return (
                <Pressable
                  accessibilityRole="button"
                  accessibilityState={{ selected }}
                  key={opt.id}
                  onPress={() => setDestinationFilter(opt.id)}
                  style={[styles.filterPill, selected && styles.filterPillSelected]}
                  testID={`plans-filter-${opt.id}`}
                >
                  <Text style={[styles.filterPillText, selected && styles.filterPillTextSelected]}>
                    {opt.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <Pressable
            accessibilityLabel={sortOrder === "newest" ? "Sắp xếp: Mới nhất" : "Sắp xếp: Cũ nhất"}
            accessibilityRole="button"
            onPress={() => setSortOrder((current) => (current === "newest" ? "oldest" : "newest"))}
            style={styles.sortToggleBtn}
            testID="plans-sort-toggle"
          >
            <List color={tokens.color.primary} size={14} />
            <Text style={styles.sortToggleText}>
              {sortOrder === "newest" ? "Mới nhất" : "Cũ nhất"}
            </Text>
          </Pressable>
        </View>

        {filteredTrips.length === 0 ? (
          <View style={styles.emptyCard} testID="plans-filtered-empty-state">
            <Text style={styles.emptyTitle}>Không có kế hoạch phù hợp</Text>
            <Text style={styles.emptyMessage}>
              Chưa có kế hoạch nào cho điểm đến đang chọn.
            </Text>
            <AppButton
              fullWidth={false}
              label="Xem tất cả"
              onPress={() => setDestinationFilter("all")}
              testID="plans-filter-reset-btn"
              variant="outline"
            />
          </View>
        ) : (
          <View style={isTablet ? styles.listTablet : styles.list}>
            {filteredTrips.map((trip) => {
              const draftBadge = isDraftPlan(trip);
              const budgetVnd = readTripBudgetVnd(trip.profile);
              const displayTitle = trip.title || `Chuyến đi ${destinationLabel(trip)}`;
              const isSelected = selectedIds.includes(trip.trip_id);
              return (
                <View
                  key={trip.trip_id}
                  style={[
                    styles.card,
                    isTablet && styles.cardTablet,
                    isSelected && styles.cardSelected
                  ]}
                >
                  <Pressable
                    accessibilityRole="button"
                    onLongPress={() => enterSelectionMode(trip.trip_id)}
                    onPress={() => {
                      if (selectionMode) {
                        toggleSelectedTrip(trip.trip_id);
                        return;
                      }
                      navigation.navigate("ItineraryResult", { tripId: trip.trip_id });
                    }}
                    style={({ pressed }) => [styles.cardMainPress, pressed && styles.cardPressed]}
                    testID={`plan-card-${trip.trip_id}`}
                  >
                    <View style={styles.cardTop}>
                      {selectionMode ? (
                        <Pressable
                          accessibilityLabel={`Chọn ${displayTitle}`}
                          accessibilityRole="checkbox"
                          accessibilityState={{ checked: isSelected }}
                          hitSlop={8}
                          onPress={() => toggleSelectedTrip(trip.trip_id)}
                          style={[styles.checkbox, isSelected && styles.checkboxChecked]}
                          testID={`plan-card-checkbox-${trip.trip_id}`}
                        >
                          {isSelected ? <Check color={tokens.color.white} size={14} strokeWidth={3} /> : null}
                        </Pressable>
                      ) : null}

                      <Text numberOfLines={2} style={styles.cardTitle}>
                        {displayTitle}
                      </Text>

                      {draftBadge ? (
                        <View style={styles.statusBadge}>
                          <Text style={styles.statusText}>Nháp</Text>
                        </View>
                      ) : null}
                    </View>

                    <View style={styles.cardMetaRow}>
                      <View style={styles.cardMetaItem}>
                        <MapPin color={tokens.color.muted} size={14} />
                        <Text style={styles.cardMetaText}>{destinationLabel(trip)}</Text>
                      </View>
                      <View style={styles.cardMetaItem}>
                        <Calendar color={tokens.color.muted} size={14} />
                        <Text style={styles.cardMetaText}>
                          {formatDateRange(trip.start_date, trip.end_date)}
                        </Text>
                      </View>
                      <View style={styles.cardMetaItem}>
                        <Clock color={tokens.color.muted} size={14} />
                        <Text style={styles.cardMetaText}>{formatCreatedAtVi(trip.created_at)}</Text>
                      </View>
                    </View>

                    <View style={styles.cardFooter}>
                      <Text style={styles.cardBudget}>
                        {budgetVnd !== null
                          ? `${budgetVnd.toLocaleString("vi-VN")} VND`
                          : "Ngân sách chưa xác minh"}
                      </Text>
                      {!selectionMode ? (
                        <View style={styles.cardOpenHint}>
                          <Text style={styles.cardOpenText}>Xem lịch trình</Text>
                          <ChevronRight color={tokens.color.primary} size={16} />
                        </View>
                      ) : null}
                    </View>
                  </Pressable>
                </View>
              );
            })}
          </View>
        )}
      </>
    );
  };

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={selectTab} />}>
      <View style={styles.content} testID="plans-list-screen">
        {selectionMode ? (
          <View style={styles.selectionHeader} testID="plans-selection-header">
            <View style={styles.selectionLeft}>
              <Pressable
                accessibilityRole="button"
                onPress={exitSelectionMode}
                style={styles.selectionActionBtn}
                testID="plans-cancel-selection-btn"
              >
                <Text style={styles.selectionCancelText}>Hủy</Text>
              </Pressable>
              <Text style={styles.selectionCount}>Đã chọn {selectedIds.length}</Text>
            </View>

            <View style={styles.selectionRight}>
              <Pressable
                accessibilityRole="button"
                onPress={toggleSelectAll}
                style={styles.selectionActionBtn}
                testID="plans-select-all-btn"
              >
                <Text style={styles.selectionSelectAllText}>
                  {allVisibleSelected ? "Bỏ chọn" : "Chọn tất cả"}
                </Text>
              </Pressable>
              <Pressable
                accessibilityRole="button"
                disabled={selectedIds.length === 0}
                onPress={() => {
                  setDeleteError(null);
                  setDeleteModalOpen(true);
                }}
                style={[
                  styles.selectionDeleteBtn,
                  selectedIds.length === 0 && styles.selectionDeleteBtnDisabled
                ]}
                testID="plans-bulk-delete-btn"
              >
                <Trash2 color={tokens.color.white} size={15} />
                <Text style={styles.selectionDeleteText}>Xóa</Text>
              </Pressable>
            </View>
          </View>
        ) : (
          <View style={styles.header}>
            <View style={styles.headerTextGroup}>
              <Text style={styles.navTitle}>Kế hoạch</Text>
              <Text style={styles.navSubtitle}>Quản lý hành trình AI đã tạo</Text>
            </View>
            {listState === "ready" && trips.length > 0 ? (
              <AppButton
                fullWidth={false}
                label="Tạo kế hoạch"
                onPress={handleOpenCreate}
                style={styles.headerCreateButton}
                testID="plans-create-btn"
              />
            ) : null}
          </View>
        )}

        {renderBody()}
      </View>

      {deleteModalOpen ? (
        <Modal
          animationType="none"
          onRequestClose={() => {
            if (!deletingTrips) setDeleteModalOpen(false);
          }}
          transparent
          visible
        >
          <View style={styles.deleteModalOverlay} testID="plans-list-delete-modal">
            <Pressable
              onPress={() => {
                if (!deletingTrips) setDeleteModalOpen(false);
              }}
              style={styles.deleteModalBackdrop}
            />
            <View style={styles.deleteModalCard}>
              <Text style={styles.deleteModalTitle}>
                Xóa {selectedIds.length} kế hoạch đã chọn?
              </Text>
              <Text style={styles.deleteModalMessage}>
                Các kế hoạch đã chọn sẽ bị xóa khỏi danh sách của bạn và không thể khôi phục.
              </Text>

              {deleteError ? (
                <View accessibilityRole="alert" style={styles.errorBanner}>
                  <Text style={styles.errorText}>{deleteError}</Text>
                </View>
              ) : null}

              <View style={styles.deleteModalActions}>
                <Pressable
                  accessibilityLabel="Hủy xóa kế hoạch"
                  accessibilityRole="button"
                  disabled={deletingTrips}
                  onPress={() => setDeleteModalOpen(false)}
                  style={styles.deleteCancelBtn}
                  testID="plans-list-delete-cancel-btn"
                >
                  <Text style={styles.deleteCancelBtnText}>Hủy</Text>
                </Pressable>
                <Pressable
                  accessibilityLabel="Xác nhận xóa kế hoạch"
                  accessibilityRole="button"
                  disabled={deletingTrips || selectedIds.length === 0}
                  onPress={() => void handleConfirmBulkDelete()}
                  style={[
                    styles.deleteConfirmBtn,
                    (deletingTrips || selectedIds.length === 0) && styles.deleteConfirmBtnDisabled
                  ]}
                  testID="plans-list-delete-confirm-btn"
                >
                  <Text style={styles.deleteConfirmBtnText}>
                    {deletingTrips ? "Đang xóa..." : "Xác nhận xóa"}
                  </Text>
                </Pressable>
              </View>
            </View>
          </View>
        </Modal>
      ) : null}
    </AppScreen>
  );
}
