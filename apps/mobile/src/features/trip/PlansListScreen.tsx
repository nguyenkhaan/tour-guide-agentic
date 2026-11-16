import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Modal,
  Pressable,
  ScrollView,
  Text,
  useWindowDimensions,
  View
} from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { Calendar, CheckCircle2, ChevronRight, Clock, MapPin, Plus, Sparkles, Trash2, X } from "lucide-react-native";

import { asApiClientError } from "../../api/client/errors";
import type {
  DestinationSummary,
  TourGuideApi,
  TripResponse,
  UserProfile
} from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../components/BottomNavigator";
import { ChoiceChip, TextField } from "../../components/FormControls";
import { TravelerCounter } from "../../components/trip/TravelerCounter";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import {
  buildProfilePreferencesPatch,
  prefillDraftFromUserProfile,
  type ProfileTravelDefaults
} from "./tripProfileDefaults";
import { MAX_CHILD_AGE, TRANSPORT_OPTIONS } from "./tripRequest";
import { styles } from "./PlansListScreen.styles";

export interface PlansListScreenProps {
  apiOverride?: Pick<
    TourGuideApi,
    "listTrips" | "getDestinations" | "getProfile" | "updateProfile"
  > &
    Partial<Pick<TourGuideApi, "deleteTrip">>;
  initialOpenCreate?: boolean;
  preselectedDestinationId?: string;
}

type Props = NativeStackScreenProps<RootStackParamList, "PlansList"> & PlansListScreenProps;

type ListState = "loading" | "ready" | "unauthorized" | "unavailable";
type DestinationFilter = "all" | "da-lat" | "nha-trang";
type SortOrder = "newest" | "oldest";

const TABLET_BREAKPOINT_PX = 720;

const PACE_OPTIONS: Array<{ value: NonNullable<ProfileTravelDefaults["pace"]>; label: string }> = [
  { value: "relaxed", label: "Thong thả" },
  { value: "moderate", label: "Cân bằng" },
  { value: "packed", label: "Nhanh · Check-in" }
];

const INTEREST_OPTIONS: Array<{
  value: ProfileTravelDefaults["interests"][number];
  label: string;
}> = [
  { value: "food", label: "Ẩm thực bản địa" },
  { value: "nature", label: "Thiên nhiên & Check-in" },
  { value: "cafe", label: "Cà phê view đẹp" },
  { value: "history", label: "Văn hóa - Lịch sử" },
  { value: "wellness", label: "Nghỉ dưỡng Spa" },
  { value: "family", label: "Dành cho gia đình" }
];

const INITIAL_DEFAULTS: ProfileTravelDefaults = {
  budgetDescription: "",
  pace: null,
  interests: [],
  customInterests: [],
  transport: null,
  adults: 2,
  children: 0,
  childAges: [],
  specialNotes: ""
};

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

function statusBadgeMeta(trip: TripResponse): { label: string; planned: boolean } {
  if (trip.status === "cancelled") {
    return { label: "Đã hủy", planned: false };
  }
  if (trip.status === "completed") {
    return { label: "Hoàn thành", planned: true };
  }
  if (trip.itinerary_confirmation === "draft") {
    return { label: "Bản nháp", planned: false };
  }
  if (trip.itinerary_confirmation === "confirmed") {
    return { label: "Đã xác nhận", planned: true };
  }
  switch (trip.status) {
    case "planned":
      return { label: "Đã lập lịch", planned: true };
    case "in_progress":
      return { label: "Đang thực hiện", planned: true };
    default:
      return { label: "Bản nháp", planned: false };
  }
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

function resizeAges(ages: (number | null)[], count: number): (number | null)[] {
  return Array.from({ length: count }, (_, idx) => ages[idx] ?? null);
}

export function PlansListScreen({
  navigation,
  route,
  apiOverride,
  initialOpenCreate,
  preselectedDestinationId
}: Props) {
  const { api: authApi, logout } = useAuth();
  const { draft, applyProfileDefaults, updateDraft } = useTripDraft();
  const plansApi = apiOverride ?? authApi;
  const deleteTripApi = apiOverride?.deleteTrip ?? authApi.deleteTrip;
  const { width: viewportWidth } = useWindowDimensions();
  const isTablet = viewportWidth >= TABLET_BREAKPOINT_PX;

  const [listState, setListState] = useState<ListState>("loading");
  const [listErrorMessage, setListErrorMessage] = useState<string>("");
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [destinationFilter, setDestinationFilter] = useState<DestinationFilter>("all");
  const [sortOrder, setSortOrder] = useState<SortOrder>("newest");
  const [tripPendingDelete, setTripPendingDelete] = useState<TripResponse | null>(null);
  const [deletingTrip, setDeletingTrip] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const [createVisible, setCreateVisible] = useState(false);
  const [loadingCreateData, setLoadingCreateData] = useState(false);
  const [destinations, setDestinations] = useState<DestinationSummary[]>([]);
  const [selectedDestId, setSelectedDestId] = useState<string | null>(null);
  const [loadedProfile, setLoadedProfile] = useState<UserProfile | null>(null);
  const [formDefaults, setFormDefaults] = useState<ProfileTravelDefaults>(INITIAL_DEFAULTS);
  const [saveAsDefault, setSaveAsDefault] = useState(false);
  const [destinationsError, setDestinationsError] = useState<string | null>(null);
  const [profileLoadNotice, setProfileLoadNotice] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const mountedRef = useRef(true);
  const createLoadSeqRef = useRef(0);
  const handledAutoOpenRef = useRef<string | null>(null);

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

  const openCreateModal = useCallback(
    async (preselectId?: string) => {
      const requestSeq = ++createLoadSeqRef.current;
      setCreateVisible(true);
      setLoadingCreateData(true);
      setDestinations([]);
      setSelectedDestId(null);
      setLoadedProfile(null);
      setFormDefaults(INITIAL_DEFAULTS);
      setSaveAsDefault(false);
      setDestinationsError(null);
      setProfileLoadNotice(null);
      setConfirmError(null);

      const [destResult, profileResult] = await Promise.allSettled([
        plansApi.getDestinations(),
        plansApi.getProfile()
      ]);

      if (!mountedRef.current || createLoadSeqRef.current !== requestSeq) return;

      if (destResult.status === "fulfilled") {
        const items = destResult.value.items ?? [];
        setDestinations(items);
        if (preselectId && items.some((item) => item.destination_id === preselectId)) {
          setSelectedDestId(preselectId);
        } else if (!items.length) {
          setDestinationsError("Hiện chưa có điểm đến nào được hỗ trợ.");
        }
      } else {
        const clientError = asApiClientError(destResult.reason);
        setDestinationsError(clientError.message || "Không thể tải danh sách điểm đến.");
      }

      if (profileResult.status === "fulfilled") {
        setLoadedProfile(profileResult.value);
        setFormDefaults(prefillDraftFromUserProfile(profileResult.value));
      } else {
        setProfileLoadNotice("Chưa tải được tuỳ chọn mặc định từ hồ sơ. Bạn vẫn có thể nhập thông tin mới.");
      }

      setLoadingCreateData(false);
    },
    [plansApi]
  );

  const effectiveOpenCreate = Boolean(initialOpenCreate || route?.params?.openCreate);
  const effectivePreselectedId = preselectedDestinationId ?? route?.params?.preselectedDestinationId;

  useEffect(() => {
    if (!effectiveOpenCreate) return;
    const signature = `${String(effectiveOpenCreate)}:${effectivePreselectedId ?? ""}`;
    if (handledAutoOpenRef.current === signature) return;
    handledAutoOpenRef.current = signature;
    void openCreateModal(effectivePreselectedId);
  }, [effectiveOpenCreate, effectivePreselectedId, openCreateModal]);

  const selectedDestination = destinations.find((item) => item.destination_id === selectedDestId) ?? null;

  const toggleInterest = (interest: ProfileTravelDefaults["interests"][number]) => {
    setFormDefaults((current) => ({
      ...current,
      interests: current.interests.includes(interest)
        ? current.interests.filter((item) => item !== interest)
        : [...current.interests, interest]
    }));
  };

  const setChildAge = (index: number, raw: string) => {
    const digits = raw.replace(/\D/g, "");
    const parsed = digits === "" ? null : Number(digits);
    setFormDefaults((current) => ({
      ...current,
      childAges: current.childAges.map((item, pos) => (pos === index ? parsed : item))
    }));
  };

  const handleConfirmCreate = async () => {
    if (!selectedDestination) {
      setConfirmError("Vui lòng chọn điểm đến được hỗ trợ.");
      return;
    }

    setConfirmError(null);
    if (saveAsDefault) {
      setSaving(true);
      try {
        const patch = buildProfilePreferencesPatch(formDefaults, loadedProfile?.preferences_json);
        const updatedProfile = await plansApi.updateProfile(patch);
        if (!mountedRef.current) return;
        setLoadedProfile(updatedProfile);
      } catch (error) {
        if (!mountedRef.current) return;
        const clientError = asApiClientError(error);
        setConfirmError(clientError.message || "Không thể lưu mặc định cho hồ sơ. Vui lòng thử lại.");
        setSaving(false);
        return;
      }
      setSaving(false);
    }

    applyProfileDefaults(selectedDestination, formDefaults);
    setCreateVisible(false);
    navigation.navigate("TripBasic");
  };

  const selectTab = (tab: FooterTab) => {
    navigateFooterTab(navigation, tab, "plan");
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

  const handleConfirmDeleteTrip = async () => {
    if (!tripPendingDelete || deletingTrip || !deleteTripApi) return;
    const targetId = tripPendingDelete.trip_id;
    setDeletingTrip(true);
    setDeleteError(null);
    try {
      await deleteTripApi(targetId);
      if (!mountedRef.current) return;
      setTrips((current) => current.filter((item) => item.trip_id !== targetId));
      if (draft.trip?.trip_id === targetId || draft.itinerary?.trip_id === targetId) {
        updateDraft({ trip: null, itinerary: null });
      }
      setTripPendingDelete(null);
    } catch (error) {
      if (!mountedRef.current) return;
      const clientError = asApiClientError(error);
      setDeleteError(clientError.message || "Không thể xóa kế hoạch. Vui lòng thử lại.");
    } finally {
      if (mountedRef.current) {
        setDeletingTrip(false);
      }
    }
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
            onPress={() => void openCreateModal()}
            testID="plans-create-btn"
          />
        </View>
      );
    }

    return (
      <>
        <View style={styles.toolbar}>
          <View style={styles.toolbarRow}>
            <ChoiceChip
              label="Tất cả"
              onPress={() => setDestinationFilter("all")}
              selected={destinationFilter === "all"}
              testID="plans-filter-all"
            />
            <ChoiceChip
              label="Đà Lạt"
              onPress={() => setDestinationFilter("da-lat")}
              selected={destinationFilter === "da-lat"}
              testID="plans-filter-da-lat"
            />
            <ChoiceChip
              label="Nha Trang"
              onPress={() => setDestinationFilter("nha-trang")}
              selected={destinationFilter === "nha-trang"}
              testID="plans-filter-nha-trang"
            />
          </View>
          <View style={styles.toolbarRow}>
            <ChoiceChip
              label="Mới nhất"
              onPress={() => setSortOrder("newest")}
              selected={sortOrder === "newest"}
              testID="plans-sort-newest"
            />
            <ChoiceChip
              label="Cũ nhất"
              onPress={() => setSortOrder("oldest")}
              selected={sortOrder === "oldest"}
              testID="plans-sort-oldest"
            />
          </View>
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
              const badge = statusBadgeMeta(trip);
              const budgetVnd = readTripBudgetVnd(trip.profile);
              const displayTitle = trip.title || `Chuyến đi ${destinationLabel(trip)}`;
              return (
                <View key={trip.trip_id} style={[styles.card, isTablet && styles.cardTablet]}>
                  <Pressable
                    accessibilityRole="button"
                    onPress={() => navigation.navigate("ItineraryResult", { tripId: trip.trip_id })}
                    style={({ pressed }) => [styles.cardMainPress, pressed && styles.cardPressed]}
                    testID={`plan-card-${trip.trip_id}`}
                  >
                    <View style={styles.cardTop}>
                      <Text numberOfLines={2} style={styles.cardTitle}>
                        {displayTitle}
                      </Text>
                      <View style={[styles.statusBadge, badge.planned && styles.statusBadgePlanned]}>
                        <Text style={[styles.statusText, badge.planned && styles.statusTextPlanned]}>
                          {badge.label}
                        </Text>
                      </View>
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
                      <View style={styles.cardOpenHint}>
                        <Text style={styles.cardOpenText}>Xem lịch trình</Text>
                        <ChevronRight color={tokens.color.primary} size={16} />
                      </View>
                    </View>
                  </Pressable>

                  <View style={styles.cardActionsBar}>
                    <Pressable
                      accessibilityLabel={`Xóa ${displayTitle}`}
                      accessibilityRole="button"
                      hitSlop={6}
                      onPress={() => {
                        setDeleteError(null);
                        setTripPendingDelete(trip);
                      }}
                      style={styles.cardDeleteBtn}
                      testID={`plan-card-delete-${trip.trip_id}`}
                    >
                      <Trash2 color={tokens.color.danger} size={15} />
                      <Text style={styles.cardDeleteBtnText}>Xóa</Text>
                    </Pressable>
                  </View>
                </View>
              );
            })}
          </View>
        )}
      </>
    );
  };

  const canConfirm =
    !loadingCreateData &&
    !saving &&
    !destinationsError &&
    selectedDestination !== null;

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={selectTab} />}>
      <View style={styles.content} testID="plans-list-screen">
        <View style={styles.header}>
          <View style={styles.headerTextGroup}>
            <Text style={styles.navTitle}>Kế hoạch</Text>
            <Text style={styles.navSubtitle}>Quản lý hành trình AI đã tạo</Text>
          </View>
          {listState === "ready" && trips.length > 0 ? (
            <AppButton
              fullWidth={false}
              label="Tạo kế hoạch"
              onPress={() => void openCreateModal()}
              style={styles.headerCreateButton}
              testID="plans-create-btn"
            />
          ) : null}
        </View>

        {renderBody()}
      </View>

      <Modal
        animationType="slide"
        onRequestClose={() => setCreateVisible(false)}
        transparent
        visible={createVisible}
      >
        <View style={[styles.modalBackdrop, isTablet && styles.modalBackdropTablet]}>
          <View
            style={[styles.modalSheet, isTablet && styles.modalSheetTablet]}
            testID="plan-create-modal"
          >
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Tạo kế hoạch mới</Text>
              <Pressable
                accessibilityLabel="Đóng"
                accessibilityRole="button"
                onPress={() => setCreateVisible(false)}
                style={styles.modalCloseBtn}
              >
                <X color={tokens.color.text} size={22} />
              </Pressable>
            </View>

            <ScrollView
              contentContainerStyle={styles.modalScrollContent}
              keyboardShouldPersistTaps="handled"
            >
              {loadingCreateData ? (
                <ScreenLoader label="Đang tải điểm đến và hồ sơ…" />
              ) : (
                <>
                  <Text style={styles.sectionLabel}>Chọn điểm đến được hỗ trợ</Text>
                  {destinationsError ? (
                    <View accessibilityRole="alert" style={styles.errorBanner}>
                      <Text style={styles.errorText}>{destinationsError}</Text>
                    </View>
                  ) : (
                    <View style={styles.destGrid}>
                      {destinations.map((dest) => {
                        const selected = selectedDestId === dest.destination_id;
                        return (
                          <Pressable
                            accessibilityRole="button"
                            accessibilityState={{ selected }}
                            key={dest.destination_id}
                            onPress={() => setSelectedDestId(dest.destination_id)}
                            style={[styles.destCard, selected && styles.destCardSelected]}
                            testID={`plan-create-dest-${dest.destination_id}`}
                          >
                            <View style={styles.destInfo}>
                              <Text style={styles.destName}>{dest.name_vi}</Text>
                              <Text style={styles.destSub}>{dest.name_en}</Text>
                            </View>
                            {selected ? (
                              <CheckCircle2 color={tokens.color.primary} size={20} />
                            ) : (
                              <Plus color={tokens.color.muted} size={18} />
                            )}
                          </Pressable>
                        );
                      })}
                    </View>
                  )}

                  <View style={styles.profileSection} testID="plan-create-profile-section">
                    <Text style={styles.sectionLabel}>Tuỳ chọn chuyến đi từ hồ sơ</Text>
                    <Text style={styles.sectionHint}>
                      Thông tin dưới đây được điền sẵn từ hồ sơ cá nhân. Bạn có thể chỉnh riêng cho chuyến đi này.
                    </Text>

                    {profileLoadNotice ? (
                      <Text style={styles.sectionHint}>{profileLoadNotice}</Text>
                    ) : null}

                    <TextField
                      keyboardType="number-pad"
                      label="Ngân sách dự kiến (VND)"
                      onChangeText={(budgetDescription) =>
                        setFormDefaults((current) => ({ ...current, budgetDescription }))
                      }
                      placeholder="Ví dụ: 5000000"
                      value={formDefaults.budgetDescription}
                    />

                    <Text style={styles.fieldLabel}>Nhịp độ</Text>
                    <View style={styles.chips}>
                      {PACE_OPTIONS.map((option) => (
                        <ChoiceChip
                          key={option.value}
                          label={option.label}
                          onPress={() =>
                            setFormDefaults((current) => ({
                              ...current,
                              pace: current.pace === option.value ? null : option.value
                            }))
                          }
                          selected={formDefaults.pace === option.value}
                        />
                      ))}
                    </View>

                    <Text style={styles.fieldLabel}>Phương tiện</Text>
                    <View style={styles.chips}>
                      {TRANSPORT_OPTIONS.map((option) => (
                        <ChoiceChip
                          key={option.value}
                          label={option.label}
                          onPress={() =>
                            setFormDefaults((current) => ({
                              ...current,
                              transport: current.transport === option.value ? null : option.value
                            }))
                          }
                          selected={formDefaults.transport === option.value}
                        />
                      ))}
                    </View>

                    <Text style={styles.fieldLabel}>Sở thích</Text>
                    <View style={styles.chips}>
                      {INTEREST_OPTIONS.map((option) => (
                        <ChoiceChip
                          key={option.value}
                          label={option.label}
                          onPress={() => toggleInterest(option.value)}
                          selected={formDefaults.interests.includes(option.value)}
                        />
                      ))}
                    </View>

                    <Text style={styles.fieldLabel}>Thành viên</Text>
                    <TravelerCounter
                      label="Người lớn"
                      max={6 - formDefaults.children}
                      min={1}
                      onChange={(adults) =>
                        setFormDefaults((current) => ({ ...current, adults }))
                      }
                      value={formDefaults.adults}
                    />
                    <TravelerCounter
                      label="Trẻ em"
                      max={6 - formDefaults.adults}
                      onChange={(children) =>
                        setFormDefaults((current) => ({
                          ...current,
                          children,
                          childAges: resizeAges(current.childAges, children)
                        }))
                      }
                      value={formDefaults.children}
                    />
                    {formDefaults.childAges.map((age, index) => (
                      <TextField
                        error={
                          age !== null && age > MAX_CHILD_AGE
                            ? `Tuổi trẻ em từ 0 đến ${MAX_CHILD_AGE}`
                            : undefined
                        }
                        key={`modal-child-age-${index}`}
                        keyboardType="number-pad"
                        label={`Tuổi trẻ em ${index + 1}`}
                        maxLength={2}
                        onChangeText={(value) => setChildAge(index, value)}
                        placeholder="Ví dụ: 6"
                        value={age === null ? "" : String(age)}
                      />
                    ))}

                    <TextField
                      label="Ghi chú đặc biệt"
                      multiline
                      onChangeText={(specialNotes) =>
                        setFormDefaults((current) => ({ ...current, specialNotes }))
                      }
                      placeholder="Ví dụ: ưu tiên ít đi bộ, ăn chay…"
                      value={formDefaults.specialNotes}
                    />
                  </View>

                  <View style={styles.switchRow}>
                    <View style={styles.switchTextWrap}>
                      <Text style={styles.switchTitle}>Lưu làm mặc định cho hồ sơ</Text>
                      <Text style={styles.switchSubtitle}>
                        Bật để cập nhật các thay đổi này vào hồ sơ cho những chuyến đi sau.
                      </Text>
                    </View>
                    <Pressable
                      accessibilityLabel="Lưu làm mặc định cho hồ sơ"
                      accessibilityRole="switch"
                      accessibilityState={{ checked: saveAsDefault }}
                      hitSlop={8}
                      onPress={() => setSaveAsDefault((current) => !current)}
                      style={[styles.switchTrack, saveAsDefault && styles.switchTrackActive]}
                      testID="save-profile-default-toggle"
                    >
                      <View style={[styles.switchThumb, saveAsDefault && styles.switchThumbActive]} />
                    </Pressable>
                  </View>

                  {confirmError ? (
                    <View accessibilityRole="alert" style={styles.errorBanner}>
                      <Text style={styles.errorText}>{confirmError}</Text>
                    </View>
                  ) : null}
                </>
              )}
            </ScrollView>

            <View style={styles.modalFooter}>
              <AppButton
                label="Đóng"
                onPress={() => setCreateVisible(false)}
                style={styles.modalFooterBtn}
                variant="outline"
              />
              <AppButton
                disabled={!canConfirm}
                label="Tiếp tục tạo kế hoạch"
                loading={saving}
                onPress={() => void handleConfirmCreate()}
                style={styles.modalFooterBtn}
                testID="plan-create-confirm-btn"
              />
            </View>
          </View>
        </View>
      </Modal>

      {tripPendingDelete ? (
        <Modal
          animationType="none"
          onRequestClose={() => {
            if (!deletingTrip) setTripPendingDelete(null);
          }}
          transparent
          visible
        >
          <View style={styles.deleteModalOverlay} testID="plans-list-delete-modal">
            <Pressable
              onPress={() => {
                if (!deletingTrip) setTripPendingDelete(null);
              }}
              style={styles.deleteModalBackdrop}
            />
            <View style={styles.deleteModalCard}>
              <Text style={styles.deleteModalTitle}>Xóa kế hoạch này?</Text>
              <Text style={styles.deleteModalMessage}>
                Kế hoạch "{tripPendingDelete.title || `Chuyến đi ${destinationLabel(tripPendingDelete)}`}" sẽ bị xóa khỏi danh sách của bạn và không thể khôi phục.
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
                  disabled={deletingTrip}
                  onPress={() => setTripPendingDelete(null)}
                  style={styles.deleteCancelBtn}
                  testID="plans-list-delete-cancel-btn"
                >
                  <Text style={styles.deleteCancelBtnText}>Hủy</Text>
                </Pressable>
                <Pressable
                  accessibilityLabel="Xác nhận xóa kế hoạch"
                  accessibilityRole="button"
                  disabled={deletingTrip}
                  onPress={() => void handleConfirmDeleteTrip()}
                  style={[styles.deleteConfirmBtn, deletingTrip && styles.deleteConfirmBtnDisabled]}
                  testID="plans-list-delete-confirm-btn"
                >
                  <Text style={styles.deleteConfirmBtnText}>
                    {deletingTrip ? "Đang xóa..." : "Xác nhận xóa"}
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
