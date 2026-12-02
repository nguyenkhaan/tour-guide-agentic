import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Modal,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  useWindowDimensions,
  View
} from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { Check, ListFilter, Map as MapIcon, MoreHorizontal, Plus, Trash2, X } from "lucide-react-native";

import { asApiClientError } from "../../../api/client/errors";
import type { TourGuideApi, TripResponse } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import type { RootStackParamList } from "../../../navigation/types";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { Badge } from "../../../components/Badge";
import { ChoiceChip } from "../../../components/FormControls";
import { MonoLabel } from "../../../components/MonoLabel";
import { StopStrip, tripStopSummary } from "../../../components/trip/StopStrip";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { useDestinationCovers } from "../../../components/trip/useDestinationCovers";
import { normalizeSearch } from "../../guide/guideCatalog";
import { useTripDraft } from "../TripDraftContext";
import { styles } from "./PlansListScreen.styles";

export interface PlansListScreenProps {
  apiOverride?: Pick<
    TourGuideApi,
    "listTrips" | "getDestinations" | "getProfile" | "updateProfile"
  > &
    Partial<Pick<TourGuideApi, "deleteTrip" | "updateTripTitle">>;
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



function destinationLabel(trip: TripResponse): string {
  if (trip.requested_destination) return trip.requested_destination;
  if (trip.destination_id === "da-lat") return "Đà Lạt";
  if (trip.destination_id === "nha-trang") return "Nha Trang";
  return trip.destination_id || "Chưa chọn điểm đến";
}

function tripDisplayTitle(trip: TripResponse): string {
  return trip.title || `Chuyến đi ${destinationLabel(trip)}`;
}

function isDraftPlan(trip: TripResponse): boolean {
  if (trip.itinerary_confirmation === "confirmed") return false;
  if (trip.status === "completed" || trip.status === "cancelled") return false;
  return trip.itinerary_confirmation === "draft" || trip.status === "draft";
}


function readTripBudgetVnd(profile: TripResponse["profile"]): number | null {
  if (!profile || typeof profile !== "object") return null;
  const budget = (profile as Record<string, unknown>).budget_vnd;
  if (!budget || typeof budget !== "object") return null;
  const total = (budget as Record<string, unknown>).total;
  return typeof total === "number" && Number.isFinite(total) && total > 0 ? total : null;
}

const PAGE_SIZE = 10;
const MAX_PAGE_SIZE = 50;

export function PlansListScreen({ navigation, apiOverride }: Props) {
  const { api: authApi, logout } = useAuth();
  const { draft, updateDraft } = useTripDraft();
  const plansApi = apiOverride ?? authApi;
  const deleteTripApi = apiOverride?.deleteTrip ?? authApi.deleteTrip;
  const updateTripTitleApi = apiOverride?.updateTripTitle ?? authApi.updateTripTitle;
  const [coverIds, setCoverIds] = useState<string[]>([]);
  const covers = useDestinationCovers(authApi, coverIds);
  const { width: viewportWidth } = useWindowDimensions();
  const isTablet = viewportWidth >= TABLET_BREAKPOINT_PX;

  const [listState, setListState] = useState<ListState>("loading");
  const [listErrorMessage, setListErrorMessage] = useState<string>("");
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState(false);
  const tripsLoadedRef = useRef(0);
  const lastLoadAtRef = useRef(0);
  const [destinationFilter, setDestinationFilter] = useState<DestinationFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortOrder, setSortOrder] = useState<SortOrder>("newest");

  const [selectionMode, setSelectionMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [deletingTrips, setDeletingTrips] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [editingTripId, setEditingTripId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState<string>("");
  const [savingTitleTripId, setSavingTitleTripId] = useState<string | null>(null);
  const [titleEditError, setTitleEditError] = useState<string | null>(null);

  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const applyPage = useCallback((items: TripResponse[], cursor: string | null | undefined, append: boolean) => {
    setTrips((current) => {
      const merged = append ? [...current, ...items.filter((item) => !current.some((existing) => existing.trip_id === item.trip_id))] : items;
      tripsLoadedRef.current = merged.length;
      setCoverIds(Array.from(new Set(merged.map((item) => item.destination_id).filter((id): id is string => Boolean(id)))));
      return merged;
    });
    setNextCursor(cursor ?? null);
  }, []);

  /** First page; `silent` refreshes on focus without hiding the current list or showing a spinner. */
  const loadTrips = useCallback(async (silent = false) => {
    if (!silent) {
      setListState("loading");
      setListErrorMessage("");
    }
    setLoadMoreError(false);
    lastLoadAtRef.current = Date.now();
    try {
      const limit = silent ? Math.min(MAX_PAGE_SIZE, Math.max(PAGE_SIZE, tripsLoadedRef.current)) : PAGE_SIZE;
      const response = await plansApi.listTrips({ limit });
      if (!mountedRef.current) return;
      applyPage(response.items ?? [], response.next_cursor, false);
      setListState("ready");
    } catch (error) {
      if (!mountedRef.current || silent) return;
      const clientError = asApiClientError(error);
      setListErrorMessage(clientError.kind === "unauthorized" ? "Phiên đăng nhập đã hết hạn." : "Không thể kết nối máy chủ. Vui lòng thử lại.");
      setListState(clientError.kind === "unauthorized" ? "unauthorized" : "unavailable");
    }
  }, [applyPage, plansApi]);

  /** Next page when the list nears its end (lazy loading). */
  const loadMore = useCallback(async () => {
    if (!nextCursor || loadingMore || listState !== "ready") return;
    setLoadingMore(true);
    setLoadMoreError(false);
    try {
      const response = await plansApi.listTrips({ limit: PAGE_SIZE, cursor: nextCursor });
      if (!mountedRef.current) return;
      applyPage(response.items ?? [], response.next_cursor, true);
    } catch {
      if (mountedRef.current) setLoadMoreError(true);
    } finally {
      if (mountedRef.current) setLoadingMore(false);
    }
  }, [applyPage, listState, loadingMore, nextCursor, plansApi]);

  useEffect(() => {
    void loadTrips();
  }, [loadTrips]);

  useEffect(() => {
    if (typeof navigation?.addListener !== "function") {
      return undefined;
    }
    return navigation.addListener("focus", () => {
      // The mount effect already loads the first page; a focus right after it is not refetched.
      if (Date.now() - lastLoadAtRef.current < 1000) return;
      void loadTrips(true);
    });
  }, [loadTrips, navigation]);

  const selectTab = (tab: FooterTab) => {
    navigateFooterTab(navigation, tab, "plan");
  };

  const handleOpenCreate = () => {
    navigation.navigate("CreateTrip");
  };

  const normalizedQuery = normalizeSearch(searchQuery.trim());
  const filteredTrips = useMemo(() => {
    const matched = trips.filter(
      (trip) =>
        (destinationFilter === "all" || trip.destination_id === destinationFilter) &&
        (!normalizedQuery || normalizeSearch(tripDisplayTitle(trip)).includes(normalizedQuery))
    );
    return [...matched].sort((a, b) => {
      const timeA = Date.parse(a.created_at);
      const timeB = Date.parse(b.created_at);
      const safeA = Number.isFinite(timeA) ? timeA : 0;
      const safeB = Number.isFinite(timeB) ? timeB : 0;
      return sortOrder === "newest" ? safeB - safeA : safeA - safeB;
    });
  }, [destinationFilter, normalizedQuery, sortOrder, trips]);

  // Sorting oldest-first, filtering a destination or searching by name over a partial list
  // would hide trips that are not loaded yet, so keep fetching pages until the view is complete.
  const isNarrowed = destinationFilter !== "all" || Boolean(normalizedQuery);
  const needsMorePages =
    Boolean(nextCursor) &&
    (sortOrder === "oldest" || (isNarrowed && filteredTrips.length < PAGE_SIZE));
  useEffect(() => {
    if (needsMorePages && !loadingMore && !loadMoreError) void loadMore();
  }, [loadMore, loadMoreError, loadingMore, needsMorePages]);

  const enterSelectionMode = (tripId: string) => {
    setSelectionMode(true);
    setDeleteError(null);
    setEditingTripId(null);
    setTitleEditError(null);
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
      setDeleteError("Không thể xóa một số kế hoạch. Vui lòng thử lại.");
      setDeletingTrips(false);
      return;
    }

    setDeletingTrips(false);
    setDeleteModalOpen(false);
    setSelectionMode(false);
    setSelectedIds([]);
  };

  const cancelTitleEdit = () => {
    setEditingTripId(null);
    setEditingTitle("");
    setTitleEditError(null);
  };

  const handleSaveTripTitle = useCallback(async (trip: TripResponse) => {
    if (savingTitleTripId === trip.trip_id) return;
    const trimmed = editingTitle.trim();
    if (!trimmed) {
      setTitleEditError("Tên kế hoạch không được để trống.");
      return;
    }
    if (!updateTripTitleApi) {
      setTitleEditError("Chức năng đổi tên hiện chưa sẵn sàng.");
      return;
    }
    setSavingTitleTripId(trip.trip_id);
    setTitleEditError(null);
    try {
      const updatedTrip = await updateTripTitleApi(trip.trip_id, {
        expected_version: trip.version,
        title: trimmed
      });
      if (!mountedRef.current) return;
      setTrips((current) =>
        current.map((item) => (item.trip_id === updatedTrip.trip_id ? updatedTrip : item))
      );
      if (draft.trip?.trip_id === updatedTrip.trip_id) {
        updateDraft({
          trip: {
            ...draft.trip,
            title: updatedTrip.title,
            version: updatedTrip.version
          }
        });
      }
      setEditingTripId(null);
      setEditingTitle("");
    } catch (error) {
      if (!mountedRef.current) return;
      const clientError = asApiClientError(error);
      if (clientError.kind === "conflict") {
        setTitleEditError("Kế hoạch vừa thay đổi. Hãy tải lại rồi thử đổi tên lại.");
      } else if (clientError.kind === "validation_error") {
        setTitleEditError("Tên kế hoạch không hợp lệ (1-255 ký tự).");
      } else if (clientError.kind === "unauthorized") {
        setTitleEditError("Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.");
      } else {
        setTitleEditError("Chưa lưu được tên kế hoạch. Hãy thử lại.");
      }
    } finally {
      if (mountedRef.current) {
        setSavingTitleTripId(null);
      }
    }
  }, [draft.trip, editingTitle, savingTitleTripId, updateDraft, updateTripTitleApi]);

  const renderTripCard = ({ item: trip }: { item: TripResponse }) => {
    const draftBadge = isDraftPlan(trip);
    const budgetVnd = readTripBudgetVnd(trip.profile);
    const displayTitle = tripDisplayTitle(trip);
    const isSelected = selectedIds.includes(trip.trip_id);
    const isEditingTitle = !selectionMode && editingTripId === trip.trip_id;
    const isSavingTitle = savingTitleTripId === trip.trip_id;
    return (
      <View
        key={trip.trip_id}
        style={[
          styles.card,
          { borderLeftColor: draftBadge || trip.status === "cancelled" ? tokens.color.line : tokens.color.green },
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
            if (isEditingTitle) {
              return;
            }
            navigation.navigate("ItineraryResult", { tripId: trip.trip_id });
          }}
          style={({ pressed }) => [styles.cardMainPress, pressed && styles.cardPressed]}
          testID={`plan-card-${trip.trip_id}`}
        >
          {/* 16-danh-sach-ke-hoach: 150px photo, status badge, "more" button, title + mono dates, stop strip */}
          <View style={styles.cardCover}>
            <VerifiedImage category={covers[trip.destination_id ?? ""]?.category} fallbackLabel={destinationLabel(trip)} fill image={covers[trip.destination_id ?? ""]?.image} />
            <Badge label={draftBadge ? "Bản nháp" : statusLabel(trip.status)} style={styles.coverBadge} tone={draftBadge ? "neutral" : trip.status === "cancelled" ? "neutral" : "lime"} />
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
                {isSelected ? <Check color={tokens.color.white} size={16} strokeWidth={2.4} /> : null}
              </Pressable>
            ) : !isEditingTitle ? (
              <Pressable
                accessibilityLabel={`Đổi tên kế hoạch ${displayTitle}`}
                accessibilityRole="button"
                onPress={(event) => {
                  event?.stopPropagation?.();
                  setEditingTripId(trip.trip_id);
                  setEditingTitle(displayTitle);
                  setTitleEditError(null);
                }}
                style={styles.moreButton}
                testID={`plan-title-edit-btn-${trip.trip_id}`}
              >
                <MoreHorizontal color={tokens.color.ink} size={16} strokeWidth={1.9} />
              </Pressable>
            ) : null}
          </View>
          <View style={styles.cardBody}>
            <View style={styles.cardTitleRow}>
              {isEditingTitle ? (
                <>
                  <TextInput
                    accessibilityLabel="Tên kế hoạch"
                    autoFocus
                    editable={!isSavingTitle}
                    maxLength={255}
                    onChangeText={(value) => {
                      setEditingTitle(value);
                      if (titleEditError) setTitleEditError(null);
                    }}
                    onSubmitEditing={() => void handleSaveTripTitle(trip)}
                    returnKeyType="done"
                    style={styles.titleInput}
                    testID={`plan-title-input-${trip.trip_id}`}
                    value={editingTitle}
                  />
                  <Pressable accessibilityLabel="Hủy đổi tên" accessibilityRole="button" disabled={isSavingTitle} onPress={(event) => { event?.stopPropagation?.(); cancelTitleEdit(); }} style={styles.titleIconBtn} testID={`plan-title-cancel-btn-${trip.trip_id}`}>
                    <X color={tokens.color.muted} size={16} strokeWidth={2.2} />
                  </Pressable>
                  <Pressable accessibilityLabel="Lưu tên kế hoạch" accessibilityRole="button" disabled={isSavingTitle} onPress={(event) => { event?.stopPropagation?.(); void handleSaveTripTitle(trip); }} style={[styles.titleIconBtn, styles.titleSaveBtn]} testID={`plan-title-save-btn-${trip.trip_id}`}>
                    {isSavingTitle ? <ActivityIndicator color={tokens.color.white} size="small" /> : <Check color={tokens.color.white} size={16} strokeWidth={2.2} />}
                  </Pressable>
                </>
              ) : (
                <>
                  <Text numberOfLines={1} style={styles.cardTitle}>{displayTitle}</Text>
                  <MonoLabel>{shortDateRangeVi(trip.start_date, trip.end_date)}</MonoLabel>
                </>
              )}
            </View>
            {isEditingTitle && titleEditError ? <Text style={styles.titleEditError}>{titleEditError}</Text> : null}
            <MonoLabel style={styles.cardMeta}>{`${tripStopSummary(trip) ?? (draftBadge ? "Bản nháp" : destinationLabel(trip))} · ${budgetVnd !== null ? `${budgetVnd.toLocaleString("vi-VN")} ₫` : "ngân sách chưa xác minh"}`}</MonoLabel>
            <StopStrip trip={trip} />
          </View>
        </Pressable>
      </View>
    );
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
        <View style={styles.emptyState} testID="plans-empty-state">
          <View style={styles.emptyIconWrap}>
            <MapIcon color={tokens.color.green} size={44} strokeWidth={1.9} />
          </View>
          <Text style={styles.emptyTitle}>Chưa có kế hoạch nào</Text>
          <Text style={styles.emptyMessage}>
            Chọn một điểm đến hoặc nhấn “Bắt đầu lập kế hoạch” để tạo lịch trình đầu tiên.
          </Text>
          <AppButton
            icon={Plus}
            label="Bắt đầu lập kế hoạch"
            onPress={handleOpenCreate}
            testID="plans-create-btn"
          />
        </View>
      );
    }

    return (
      <>
        <ScrollView contentContainerStyle={styles.filterRow} horizontal showsHorizontalScrollIndicator={false} style={styles.filterScroll} testID="plans-filter-sort-bar">
          {DESTINATION_FILTER_OPTIONS.map((opt) => (
            <ChoiceChip key={opt.id} label={opt.label} onPress={() => setDestinationFilter(opt.id)} selected={destinationFilter === opt.id} testID={`plans-filter-${opt.id}`} />
          ))}
          <ChoiceChip Icon={ListFilter} label={sortOrder === "newest" ? "Mới nhất" : "Cũ nhất"} onPress={() => setSortOrder((current) => (current === "newest" ? "oldest" : "newest"))} selected={false} testID="plans-sort-toggle" />
        </ScrollView>

        {filteredTrips.length === 0 && !needsMorePages && !loadingMore ? (
          <View style={styles.emptyCard} testID="plans-filtered-empty-state">
            <Text style={styles.emptyTitle}>Không có kế hoạch phù hợp</Text>
            <Text style={styles.emptyMessage}>
              {normalizedQuery
                ? `Không tìm thấy kế hoạch nào có tên chứa “${searchQuery.trim()}”.`
                : "Chưa có kế hoạch nào cho điểm đến đang chọn."}
            </Text>
            <AppButton
              fullWidth={false}
              label="Xem tất cả"
              onPress={() => {
                setDestinationFilter("all");
                setSearchQuery("");
              }}
              testID="plans-filter-reset-btn"
              variant="outline"
            />
          </View>
        ) : null}
      </>
    );
  };

  const listHeader = (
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
            <Text accessibilityRole="header" style={styles.navTitle}>Kế hoạch</Text>
            {listState === "ready" && trips.length > 0 ? (
              <Pressable accessibilityLabel="Tạo kế hoạch" accessibilityRole="button" onPress={handleOpenCreate} style={styles.headerCreateButton} testID="plans-create-btn">
                <Plus color={tokens.color.white} size={22} strokeWidth={1.9} />
              </Pressable>
            ) : null}
          </View>
        )}

        {renderBody()}
      </View>
  );

  const showList = listState === "ready" && trips.length > 0;
  const listFooter = showList ? (
    <View style={styles.listFooter}>
      {loadingMore ? <ActivityIndicator color={tokens.color.primary} /> : null}
      {loadMoreError ? (
        <Pressable accessibilityRole="button" onPress={() => void loadMore()} style={styles.loadMoreRetry} testID="plans-load-more-retry">
          <Text style={styles.loadMoreRetryText}>Chưa tải thêm được · Thử lại</Text>
        </Pressable>
      ) : null}
      {!nextCursor && !loadingMore && trips.length > PAGE_SIZE ? <Text style={styles.listEnd}>Đã hiển thị tất cả {trips.length} kế hoạch</Text> : null}
    </View>
  ) : null;

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={selectTab} />} scroll={false}>
      <FlatList
        ListFooterComponent={listFooter ?? undefined}
        ListHeaderComponent={listHeader}
        columnWrapperStyle={isTablet ? styles.columnWrapper : undefined}
        contentContainerStyle={styles.listContent}
        data={showList ? filteredTrips : []}
        initialNumToRender={6}
        key={isTablet ? "grid" : "list"}
        keyExtractor={(trip) => trip.trip_id}
        keyboardShouldPersistTaps="handled"
        maxToRenderPerBatch={6}
        numColumns={isTablet ? 2 : 1}
        onEndReached={() => void loadMore()}
        onEndReachedThreshold={0.4}
        refreshing={false}
        renderItem={renderTripCard}
        testID="plans-flat-list"
        windowSize={7}
      />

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


function statusLabel(status: TripResponse["status"]): string {
  if (status === "in_progress") return "Đang đi";
  if (status === "completed") return "Hoàn thành";
  if (status === "cancelled") return "Đã huỷ";
  return "Sắp khởi hành";
}

/** `12–14 Thg 12`; `Chưa chọn ngày` when the trip has no dates yet. */
function shortDateRangeVi(start: string | null | undefined, end: string | null | undefined): string {
  if (!start) return "Chưa chọn ngày";
  const [, sm, sd] = start.split("-");
  if (!end || end === start) return `${Number(sd)} Thg ${Number(sm)}`;
  const [, em, ed] = end.split("-");
  return sm === em ? `${Number(sd)}–${Number(ed)} Thg ${Number(sm)}` : `${Number(sd)} Thg ${Number(sm)} – ${Number(ed)} Thg ${Number(em)}`;
}
