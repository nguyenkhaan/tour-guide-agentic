import {
  BedDouble,
  CalendarDays,
  CarFront,
  CheckCircle2,
  CircleAlert,
  Gauge,
  Heart,
  ListChecks,
  MapPin,
  MessageCircleQuestion,
  Pencil,
  Sparkles,
  Users,
  Wallet,
  type LucideIcon
} from "lucide-react-native";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { TripPlanningMemories } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { IconBadge } from "../../../components/IconBadge";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StepProgressBar } from "../../../components/StepProgressBar";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { destinationLabel } from "../../guide/guideCatalog";
import { TripPlanningMemoryPanel } from "../components/TripPlanningMemoryPanel";
import { lookupCatalogPoi } from "../data/poiCatalog";
import { useTripDraft } from "../TripDraftContext";
import { TRANSPORT_OPTIONS } from "../tripRequest";
import { styles } from "./TripProfileSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripProfileSummary">;
type PlanningMemoryLoad = { key: string; data?: TripPlanningMemories; errorKind?: ApiErrorKind };
const paceLabels = { relaxed: "Thong thả", moderate: "Cân bằng", packed: "Nhanh · Check-in" };
const UNVERIFIED = "Chưa xác minh";
const interestLabels: Record<string, string> = {
  food: "Ẩm thực",
  nature: "Thiên nhiên",
  cafe: "Cà phê",
  history: "Văn hóa - Lịch sử",
  wellness: "Nghỉ dưỡng",
  beach: "Biển",
  craft: "Thủ công",
  nightlife: "Về đêm",
  photography: "Nhiếp ảnh",
  family: "Gia đình"
};

function formatDate(value: string | null | undefined): string {
  if (!value) return UNVERIFIED;
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year}`;
}

export function TripProfileSummaryScreen({ navigation }: Props) {
  const { draft, dirty, error, updateDraft } = useTripDraft();
  const { tripApi } = useAuth();
  const [memoryLoad, setMemoryLoad] = useState<PlanningMemoryLoad>();
  const [memoryRetry, setMemoryRetry] = useState(0);
  const trip = draft.trip;
  const plan = !dirty && trip && draft.itinerary?.trip_id === trip.trip_id && draft.itinerary.version === trip.version ? draft.itinerary : null;
  const profile = plan?.planning_profile ?? trip?.profile;
  const context = plan?.memory_context;
  const slots = plan?.itinerary.days.flatMap((day) => day.slots) ?? [];
  const hotels = [...new Set(slots.filter((slot) => slot.slot_role?.startsWith("lodging_")).map((slot) => slot.poi_name).filter(Boolean))];
  const effectivePace = context?.effective_pace ?? profile?.pace;
  const paceSource =
    context?.pace_source === "memory"
      ? " · Từ sở thích đã ghi nhớ"
      : context?.pace_source === "session"
        ? " · Chỉ dùng cho chuyến này"
        : "";
  const categories = { stay: "Lưu trú", food: "Ăn uống", tickets: "Vé tham quan", transport: "Di chuyển" };
  const preferredPois = profile?.preferred_poi_ids?.map(
    (id) => slots.find((slot) => slot.poi_id === id)?.poi_name ?? lookupCatalogPoi(profile.destination_id ?? "", id)?.name_vi ?? "Địa điểm đã chọn"
  );
  const accommodationId = profile?.lodging?.accommodation_poi_id;
  const accommodationLabel = accommodationId
    ? lookupCatalogPoi(profile?.destination_id ?? "", accommodationId)?.name_vi ?? "Chỗ nghỉ đã chọn từ danh mục"
    : "Chỗ nghỉ đã chọn từ danh mục";
  const ready = trip?.status === "ready_for_plan" && !dirty && !error && !draft.additionalAnswer.trim() && draft.selectedSuggestionIds.length === 0;
  const planning = Boolean(trip) && draft.planningTripId === trip?.trip_id;
  const tripId = trip?.trip_id;
  const tripVersion = trip?.version;
  const getPlanningMemories = tripApi.getTripPlanningMemories;
  const memoryKey = getPlanningMemories && tripId && (ready || plan) ? `${tripId}:${tripVersion}` : undefined;
  const currentMemoryLoad = memoryLoad?.key === memoryKey ? memoryLoad : undefined;
  const memoryData = currentMemoryLoad?.data;
  const memoryError = currentMemoryLoad?.errorKind;
  const memoryLoading = Boolean(memoryKey && !memoryData && !memoryError);
  const memorySelection = draft.planningMemorySelection;
  const excludedIds = memorySelection && memorySelection.tripId === tripId ? memorySelection.excludedIds : [];

  useEffect(() => {
    if (!memoryKey || !tripId || !getPlanningMemories) return;
    let controller: AbortController | undefined;
    const load = () => {
      controller?.abort();
      const request = new AbortController();
      controller = request;
      setMemoryLoad({ key: memoryKey });
      void getPlanningMemories(tripId, request.signal)
        .then((data) => {
          if (request.signal.aborted) return;
          setMemoryLoad(
            data.trip_id === tripId && data.trip_version === tripVersion
              ? { key: memoryKey, data }
              : { key: memoryKey, errorKind: "conflict" }
          );
        })
        .catch((caught: unknown) => {
          if (!request.signal.aborted) setMemoryLoad({ key: memoryKey, errorKind: asApiClientError(caught).kind });
        });
    };
    load();
    const unsubscribe = navigation.addListener?.("focus", load);
    return () => {
      unsubscribe?.();
      controller?.abort();
    };
  }, [getPlanningMemories, memoryKey, memoryRetry, navigation, tripId, tripVersion]);

  const toggleMemory = (id: string) => {
    if (!tripId) return;
    const next = excludedIds.includes(id) ? excludedIds.filter((item) => item !== id) : [...excludedIds, id];
    updateDraft({ planningMemorySelection: { tripId, excludedIds: next } });
  };
  const startPlanning = () => {
    navigation.navigate("PlanGenerating");
  };
  const tripPace = memoryData?.trip_pace;
  const memoryPanel = {
    data: memoryData,
    errorKind: memoryError,
    excludedIds,
    onToggle: toggleMemory,
    onRetry: () => setMemoryRetry((value) => value + 1)
  };
  const cannotPlan =
    !ready ||
    planning ||
    memoryLoading ||
    memoryError === "unauthorized" ||
    memoryError === "conflict" ||
    memoryError === "validation_error";
  const unsupported = trip?.status === "unsupported";
  const budgetTotal = profile?.budget_vnd?.total;
  const children = profile?.travelers?.children ?? [];
  const travelers = profile?.travelers
    ? `${profile.travelers.adults} người lớn · ${children.length} trẻ em${children.length ? ` (${children.join(", ")} tuổi)` : ""}`
    : UNVERIFIED;
  const transport = TRANSPORT_OPTIONS.find((option) => option.value === profile?.transport)?.label ?? UNVERIFIED;
  const routeModes = [...new Set(slots.flatMap((slot) => (slot.travel_mode ? [slot.travel_mode] : [])))];
  let notice = "Hồ sơ còn thiếu thông tin. Hãy quay lại trả lời câu hỏi của AI hoặc chỉnh sửa.";
  if (plan?.planning_profile) notice = "Đây là thông tin đã dùng để tạo lịch trình đang mở.";
  else if (plan) notice = "Đang hiển thị hồ sơ hiện tại của chuyến đi.";
  else if (ready) notice = "Hồ sơ đã đủ dữ kiện để tạo lịch trình.";
  else if (unsupported) notice = `Điểm đến ${profile?.requested_destination ?? ""} hiện chưa được hỗ trợ.`;

  const destName =
    (draft.destination?.destination_id === profile?.destination_id ? draft.destination?.name_vi : null) ??
    (profile?.destination_id ? destinationLabel(profile.destination_id) : null) ??
    profile?.requested_destination ??
    "Chưa chọn điểm đến";

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      <ScreenHeader
        onBack={() => navigation.goBack()}
        right={!plan ? <MonoLabel color={tokens.color.ink}>4 / 4</MonoLabel> : undefined}
        subtitle={
          plan?.planning_profile
            ? "Thông tin dùng để lập lịch trình"
            : plan
              ? "Hồ sơ hiện tại"
              : "Bước 4 · Xem lại trước khi tạo"
        }
        title="Tổng quan hồ sơ"
      />
      <View style={styles.content}>
        {!plan ? <StepProgressBar currentStep={4} totalSteps={4} /> : null}

        <View style={styles.heroCard}>
          <View style={styles.heroTopRow}>
            <View style={styles.heroTag}>
              <CalendarDays color={tokens.color.ink} size={13} />
              <Text style={styles.heroTagText}>
                {formatDate(profile?.start_date)} – {formatDate(profile?.end_date)}
              </Text>
            </View>
          </View>
          <View style={styles.heroLabelCard}>
            <MapPin color={tokens.color.green} size={18} />
            <View style={styles.heroCopy}>
              <Text style={styles.destinationName}>{destName}</Text>
              <Text style={styles.destinationDates}>{travelers}</Text>
            </View>
          </View>
        </View>

        <View style={styles.statGrid}>
          <View style={styles.statCard}>
            <View style={styles.statTop}>
              <IconBadge Icon={Wallet} size="sm" tone="green" />
              <Text style={styles.statLabel}>Dự trù</Text>
            </View>
            <Text numberOfLines={1} style={styles.statValue}>
              {budgetTotal == null ? "Chưa rõ" : `${Math.round(budgetTotal / 1000).toLocaleString("vi-VN")}k đ`}
            </Text>
          </View>
          <View style={styles.statCard}>
            <View style={styles.statTop}>
              <IconBadge Icon={Gauge} size="sm" tone="lime" />
              <Text style={styles.statLabel}>Nhịp đi</Text>
            </View>
            <Text numberOfLines={1} style={styles.statValue}>
              {effectivePace ? paceLabels[effectivePace] : "Chưa rõ"}
            </Text>
          </View>
          <View style={styles.statCard}>
            <View style={styles.statTop}>
              <IconBadge Icon={BedDouble} size="sm" tone="clay" />
              <Text style={styles.statLabel}>Nơi ở</Text>
            </View>
            <Text numberOfLines={1} style={styles.statValue}>
              {profile?.lodging?.mode === "selected"
                ? "Đã chọn nơi ở"
                : profile?.lodging?.mode === "auto"
                  ? "Theo gợi ý"
                  : profile?.lodging?.mode === "none"
                    ? "Không cần đặt"
                    : "Chưa rõ"}
            </Text>
          </View>
          <View style={styles.statCard}>
            <View style={styles.statTop}>
              <IconBadge Icon={Heart} size="sm" tone="sky" />
              <Text style={styles.statLabel}>Quan tâm</Text>
            </View>
            <Text numberOfLines={1} style={styles.statValue}>
              {profile?.interests?.length ? `${profile.interests.length} chủ đề` : "Chưa chọn"}
            </Text>
          </View>
        </View>

        <View style={styles.rows}>
          <ProfileRow Icon={Users} label="Người đi" value={travelers} />
          <ProfileRow Icon={Wallet} label="Ngân sách" value={budgetTotal == null ? UNVERIFIED : `${budgetTotal.toLocaleString("vi-VN")} VND`} />
          <ProfileRow Icon={Gauge} label="Nhịp độ" value={effectivePace ? paceLabels[effectivePace] + paceSource : UNVERIFIED} />
          <ProfileRow Icon={CarFront} label="Phương tiện" value={transport} />
          {routeModes.length > 0 ? (
            <ProfileRow
              Icon={CarFront}
              label="Cách tính tuyến di chuyển"
              value={routeModes.map((mode) => (mode === "foot-walking" ? "Tuyến đi bộ" : "Tuyến đường bộ cho xe")).join(", ")}
            />
          ) : null}
          {profile?.lodging ? (
            <ProfileRow
              Icon={MapPin}
              label="Chỗ nghỉ"
              value={
                profile.lodging.mode === "none"
                  ? "Không cần lưu trú"
                  : profile.lodging.mode === "auto"
                    ? hotels.length
                      ? `${hotels.join(", ")} · Theo lịch trình`
                      : "Để AI gợi ý chỗ nghỉ phù hợp"
                    : accommodationLabel
              }
            />
          ) : null}
          {profile?.lodging && profile.lodging.mode !== "none" ? (
            <ProfileRow
              Icon={MapPin}
              label="Gửi hành lý hoặc nhận phòng trước khi tham quan"
              value={profile.lodging.drop_off_or_checkin_before_sightseeing ? "Có" : "Không"}
            />
          ) : null}
          {profile?.budget_vnd?.includes?.length ? (
            <ProfileRow
              Icon={Wallet}
              label="Ngân sách bao gồm"
              value={profile.budget_vnd.includes.map((key) => categories[key]).join(", ")}
            />
          ) : null}
          {profile?.travelers?.child_heights_cm?.length ? (
            <ProfileRow
              Icon={Users}
              label="Chiều cao trẻ em"
              value={profile.travelers.child_heights_cm.map((height) => (height == null ? UNVERIFIED : `${height} cm`)).join(", ")}
            />
          ) : null}
          {profile?.travelers?.mobility_notes ? (
            <ProfileRow Icon={Users} label="Lưu ý di chuyển" value={profile.travelers.mobility_notes} />
          ) : null}
          {profile?.language ? (
            <ProfileRow Icon={MessageCircleQuestion} label="Ngôn ngữ" value={profile.language === "en" ? "Tiếng Anh" : "Tiếng Việt"} />
          ) : null}
          {preferredPois?.length ? <ProfileRow Icon={MapPin} label="Địa điểm ưu tiên" value={preferredPois.join(", ")} /> : null}
          <ProfileRow
            Icon={Heart}
            label="Sở thích"
            value={profile?.interests?.length ? profile.interests.map((item) => interestLabels[item] ?? item).join(", ") : "Chưa cung cấp"}
          />
          <ProfileRow
            Icon={ListChecks}
            label="Ràng buộc"
            value={profile?.hard_constraints?.length ? profile.hard_constraints.join(" · ") : "Chưa có ràng buộc"}
          />
          {context?.max_activity_minutes_per_day != null ? (
            <ProfileRow Icon={Gauge} label="Thời lượng hoạt động tối đa mỗi ngày" value={`${context.max_activity_minutes_per_day} phút`} />
          ) : null}
          {context?.max_walking_distance_m_per_day != null ? (
            <ProfileRow
              Icon={CarFront}
              label="Giới hạn đi bộ theo nhịp độ mỗi ngày"
              value={`${context.max_walking_distance_m_per_day.toLocaleString("vi-VN")} m`}
            />
          ) : null}
          {context?.remembered_walking_limit_m_per_day != null ? (
            <ProfileRow
              Icon={CarFront}
              label="Giới hạn đi bộ từ sở thích đã lưu"
              value={`${context.remembered_walking_limit_m_per_day.toLocaleString("vi-VN")} m mỗi ngày`}
            />
          ) : null}
          {context ? (
            <ProfileRow
              Icon={ListChecks}
              label="Cá nhân hóa lịch trình"
              value={[
                `${context.applied_memory_count ?? 0} sở thích đã áp dụng`,
                ...(context.session_constraint_count ? [`${context.session_constraint_count} lưu ý riêng cho chuyến`] : []),
                `${context.excluded_candidate_count ?? 0} địa điểm đã loại`,
                `${context.deprioritized_candidate_count ?? 0} địa điểm giảm ưu tiên`,
                ...(context.requires_preference_confirmation ? ["Cần xác nhận sở thích"] : []),
                ...(context.has_unverified_constraints ? ["Có ràng buộc chưa xác minh"] : [])
              ].join(" · ")}
            />
          ) : null}
        </View>

        {memoryKey && plan ? (
          <TripPlanningMemoryPanel {...memoryPanel} mode="applied" tripPaceLabel={effectivePace ? paceLabels[effectivePace] : undefined} />
        ) : null}

        <View style={ready ? styles.readyNotice : styles.pendingNotice}>
          {ready ? <CheckCircle2 color={tokens.color.greenDark} size={20} /> : <CircleAlert color={tokens.color.clayDark} size={20} />}
          <Text style={[styles.noticeText, !ready && styles.pendingNoticeText]}>{notice}</Text>
        </View>

        <View style={styles.action}>
          {draft.itinerary ? (
            <AppButton icon={CalendarDays} label="Xem lịch trình" onPress={() => navigation.navigate("ItineraryResult")} variant="soft" />
          ) : null}
          {memoryKey && ready ? (
            <TripPlanningMemoryPanel {...memoryPanel} mode="choices" tripPaceLabel={tripPace ? paceLabels[tripPace] : undefined} />
          ) : null}
          <AppButton
            disabled={cannotPlan}
            icon={Sparkles}
            label={planning ? "Đang tạo lịch trình…" : "Tạo lịch trình với AI"}
            onPress={startPlanning}
            variant="lime"
          />
          {trip?.status === "clarifying" ? (
            <AppButton icon={MessageCircleQuestion} label="Trả lời câu hỏi của AI" onPress={() => navigation.navigate("TripSuggestions")} variant="soft" />
          ) : null}
          <AppButton icon={Pencil} label="Chỉnh sửa thông tin" onPress={() => navigation.navigate("TripBasic")} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}

function ProfileRow({ Icon, label, value }: { Icon: LucideIcon; label: string; value: string }) {
  return (
    <View style={styles.row}>
      <Icon color={tokens.color.green} size={18} />
      <View style={styles.rowCopy}>
        <Text style={styles.rowLabel}>{label}</Text>
        <Text style={[styles.rowValue, value === UNVERIFIED && styles.rowUnverified]}>{value}</Text>
      </View>
    </View>
  );
}
