import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { groupByRule } from "../models/violationCopy";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Image, Pressable, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { ChevronRight, MapPin, Route, Sparkles, TriangleAlert } from "lucide-react-native";
import { fetchPoiCatalog } from "../../../api/client/poiCatalogCache";

import { ApiClientError, asApiClientError } from "../../../api/client/errors";
import type {
  PatchItineraryRequest,
  LodgingMode,
  ReplanPreference,
  TripResponse
} from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { ChoiceChip, TextField } from "../../../components/FormControls";
import { MonoLabel } from "../../../components/MonoLabel";
import { SegmentedControl } from "../../../components/SegmentedControl";
import { ScreenHeader } from "../../../components/ScreenHeader";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { materialIcon } from "../../../theme/icons";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../TripDraftContext";
import { AreaPoiCatalogModal } from "../components/AreaPoiCatalogModal";
import { lookupCatalogPoi } from "../data/poiCatalog";
import {
  isPoiImageVerified,
  mergeDestinationPoiSummary,
  toDestinationId,
  tripResponseToItineraryResponse,
  type PoiMetadata
} from "../models/itineraryContracts";
import { styles } from "./ItineraryEditScreen.styles";
import { remoteImageSource } from "../../../components/remoteImageSource";
import { SkeletonBlock, SkeletonGroup, SkeletonRowCard } from "../../../components/Skeleton";

type Props = NativeStackScreenProps<RootStackParamList, "ItineraryEdit">;
type TopMode = "slot" | "add_slot" | "replan";
type Status = "idle" | "loading" | "saving" | "error" | "conflict";
type ReplanSection = "weather" | "setting" | "pace" | "travel";

const LODGING_OPTIONS: Array<{ mode: LodgingMode; label: string }> = [
  { mode: "auto", label: "Giữ / tự chọn" },
  { mode: "selected", label: "Chọn từ danh mục" },
  { mode: "none", label: "Không cần lưu trú" }
];

const AutoAwesomeIcon = materialIcon("auto-awesome");

const REPLAN_SECTIONS: Array<{
  id: ReplanSection;
  label: string;
  helper?: string;
  options: Array<{ label: string; value: ReplanPreference }>;
}> = [
  {
    id: "weather",
    label: "Thời tiết",
    helper: "Ưu tiên tham khảo; dự báo đã xác minh vẫn là dữ liệu quyết định.",
    options: [
      { label: "Mưa", value: "weather_rain" },
      { label: "Gió", value: "weather_wind" },
      { label: "Nắng", value: "weather_sunny" }
    ]
  },
  {
    id: "setting",
    label: "Không gian",
    options: [
      { label: "Ưu tiên ngoài trời", value: "outdoor" },
      { label: "Ưu tiên trong nhà", value: "indoor" }
    ]
  },
  {
    id: "pace",
    label: "Nhịp độ",
    options: [
      { label: "Thong thả", value: "relaxed" },
      { label: "Nhiều điểm", value: "packed" }
    ]
  },
  {
    id: "travel",
    label: "Di chuyển",
    options: [{ label: "Giảm di chuyển", value: "reduce_travel" }]
  }
];

/** 15-chinh-sua-diem-dung "Tối ưu nhanh": each chip opens the replan form prefilled with the request. */
const QUICK_OPTIMIZE = [
  { label: "Giảm di chuyển", prompt: "Giảm thời gian di chuyển giữa các điểm" },
  { label: "Bớt di chuyển chiều", prompt: "Bớt di chuyển buổi chiều" },
  { label: "Ghé chỗ nghỉ trước", prompt: "Ghé chỗ nghỉ trước khi tham quan" }
];

const REPLAN_QUICK_PROMPTS = [
  "Nghỉ trưa lâu hơn",
  "Bớt di chuyển buổi chiều",
  "Thêm quán ăn địa phương"
];

function trimTime(value: string): string {
  return value.trim().replace(/[^0-9:]/g, "");
}

function formatApiError(error: ApiClientError): string {
  if (error.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
  if (error.kind === "unavailable") return "Dịch vụ chỉnh lịch đang tạm thời không khả dụng. Vui lòng thử lại.";
  if (error.kind === "validation_error") return "Thay đổi chưa hợp lệ. Hãy kiểm tra giờ và địa điểm rồi thử lại.";
  if (error.kind === "conflict") return "Lịch trình vừa được cập nhật ở nơi khác. Hãy tải lại rồi thử lại.";
  return "Không thể cập nhật lịch trình. Hãy thử lại.";
}

function resolveInitialMode(
  initialModeParam: RootStackParamList["ItineraryEdit"]["initialMode"],
  initialSlotId?: string
): TopMode {
  if (initialModeParam === "replan") return "replan";
  if (initialModeParam === "add_slot") return "add_slot";
  if (initialSlotId || initialModeParam) return "slot";
  return "replan";
}

export function ItineraryEditScreen({ route, navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { tripApi, readTripOnlyMemory } = useAuth();
  const tripId = route.params.tripId;
  const temporaryMemory = readTripOnlyMemory(tripId);
  const initialSlotId = route.params.slotId;
  const initialDayNumber = route.params.dayNumber;
  const initialModeParam = route.params.initialMode;
  const openPoiPickerParam = Boolean(route.params.openPoiPicker);

  const [status, setStatus] = useState<Status>("idle");
  const [mode, setMode] = useState<TopMode>(() => resolveInitialMode(initialModeParam, initialSlotId));
  const [selectedDayNumber, setSelectedDayNumber] = useState<number>(initialDayNumber ?? 1);
  const [selectedSlotId, setSelectedSlotId] = useState<string | null>(initialSlotId || null);
  const [note, setNote] = useState("");
  const [poiId, setPoiId] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [instruction, setInstruction] = useState(route.params.instruction ?? "");
  const [lodgingMode, setLodgingMode] = useState<LodgingMode>(draft.trip?.profile?.lodging?.mode ?? "auto");
  const [accommodationPoiId, setAccommodationPoiId] = useState(draft.trip?.profile?.lodging?.accommodation_poi_id ?? "");
  const [arrivalFirst, setArrivalFirst] = useState(draft.trip?.profile?.lodging?.drop_off_or_checkin_before_sightseeing ?? true);
  const [lodgingChanged, setLodgingChanged] = useState(false);
  const [pickingAccommodation, setPickingAccommodation] = useState(false);
  const [selectedPreferences, setSelectedPreferences] = useState<
    Partial<Record<ReplanSection, ReplanPreference>>
  >({});
  const [targetDays, setTargetDays] = useState<number[]>([]);
  const [pois, setPois] = useState<PoiMetadata[]>([]);
  const [poisLoading, setPoisLoading] = useState(false);
  const [poisError, setPoisError] = useState<string | null>(null);
  const [isPoiCatalogOpen, setIsPoiCatalogOpen] = useState(
    () =>
      Boolean(
        openPoiPickerParam && (initialModeParam === "replace_poi" || initialModeParam === "add_slot")
      )
  );
  const [message, setMessage] = useState<string | null>(null);
  const [findings, setFindings] = useState<string[]>([]);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [completedSlotIds, setCompletedSlotIds] = useState<string[]>(
    () => (draft.trip as (TripResponse & { completed_slot_ids?: string[] }) | null)?.completed_slot_ids ?? []
  );

  const itinerary = draft.itinerary?.trip_id === tripId ? draft.itinerary : null;
  const destinationId = toDestinationId(itinerary?.destination_id ?? draft.trip?.destination_id);
  const destinationName =
    (draft.destination?.destination_id === destinationId ? draft.destination.name_vi : undefined) ||
    (destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt");

  const days = useMemo(() => itinerary?.itinerary.days ?? [], [itinerary]);

  useEffect(() => {
    if (days.length === 0) return;
    if (!days.some((day) => day.day_number === selectedDayNumber)) {
      setSelectedDayNumber(days[0].day_number);
    }
  }, [days, selectedDayNumber]);

  const activeDay = useMemo(
    () => days.find((day) => day.day_number === selectedDayNumber) ?? days[0] ?? null,
    [days, selectedDayNumber]
  );

  useEffect(() => {
    if (initialSlotId) {
      setSelectedSlotId(initialSlotId);
      const ownerDay = days.find((day) => day.slots.some((s) => s.slot_id === initialSlotId));
      if (ownerDay && ownerDay.day_number !== selectedDayNumber) {
        setSelectedDayNumber(ownerDay.day_number);
      }
      return;
    }
    if (!selectedSlotId || !days.some((d) => d.slots.some((s) => s.slot_id === selectedSlotId))) {
      const firstSlot = activeDay?.slots[0] ?? days.flatMap((d) => d.slots)[0] ?? null;
      setSelectedSlotId(firstSlot?.slot_id ?? null);
    }
  }, [activeDay, days, initialSlotId, selectedDayNumber, selectedSlotId]);

  const slot = useMemo(
    () => days.flatMap((day) => day.slots).find((item) => item.slot_id === selectedSlotId) ?? null,
    [days, selectedSlotId]
  );

  const slotPosition = useMemo(() => {
    if (!slot) return null;
    for (const day of days) {
      const idx = day.slots.findIndex((s) => s.slot_id === slot.slot_id);
      if (idx >= 0) return { dayNumber: day.day_number, index: idx + 1 };
    }
    return null;
  }, [days, slot]);

  const isCompleted = Boolean(
    draft.trip?.status === "completed" ||
      (mode === "slot" && slot && completedSlotIds.includes(slot.slot_id))
  );

  const replanPreferences = REPLAN_SECTIONS.flatMap((section) => {
    const value = selectedPreferences[section.id];
    return value ? [value] : [];
  });

  useEffect(() => {
    if (mode === "slot" && slot) {
      setPoiId(slot.poi_id);
      setNote(slot.note ?? "");
      setStartTime(slot.start_time.slice(0, 5));
      setEndTime(slot.end_time.slice(0, 5));
    }
  }, [mode, slot]);

  const loadDestinationPois = useCallback(async () => {
    if (!tripApi.getDestinationPois || !destinationId) return;
    setPoisLoading(true);
    setPoisError(null);
    try {
      const response = await fetchPoiCatalog(tripApi, destinationId);
      const merged = (response.items ?? []).map((item) =>
        mergeDestinationPoiSummary(destinationId, item, lookupCatalogPoi(destinationId, item.poi_id))
      );
      setPois(merged);
    } catch (error) {
      const clientError = asApiClientError(error);
      setPois([]);
      setPoisError(clientError.kind === "unauthorized" ? "Phiên đăng nhập đã hết hạn." : "Không thể tải danh sách địa điểm. Hãy thử lại.");
    } finally {
      setPoisLoading(false);
    }
  }, [destinationId, tripApi]);

  useEffect(() => {
    void loadDestinationPois();
  }, [loadDestinationPois]);

  useEffect(() => {
    if (!itinerary || !tripApi.getTrip) return;
    let cancelled = false;
    void tripApi
      .getTrip(tripId)
      .then((current) => {
        if (!cancelled) setCompletedSlotIds(current.completed_slot_ids ?? []);
      })
      .catch(() => {
        // The edit form remains usable; the backend still enforces immutability.
      });
    return () => {
      cancelled = true;
    };
  }, [itinerary, tripApi, tripId]);

  const refreshCurrent = useCallback(async (): Promise<boolean> => {
    if (!tripApi.getTrip) return false;
    setIsRefreshing(true);
    try {
      const current = await tripApi.getTrip(tripId);
      setCompletedSlotIds(current.completed_slot_ids ?? []);
      const currentItinerary = tripResponseToItineraryResponse(current);
      if (currentItinerary) {
        updateDraft({
          itinerary: currentItinerary,
          trip:
            draft.trip?.trip_id === current.trip_id
              ? {
                  ...draft.trip,
                  version: current.version,
                  ...(current.completed_slot_ids ? { completed_slot_ids: current.completed_slot_ids } : {})
                }
              : draft.trip
        });
      }
      setFindings([]);
      setMessage(null);
      setStatus("idle");
      return Boolean(currentItinerary);
    } catch (error) {
      const clientError = asApiClientError(error);
      setMessage(formatApiError(clientError));
      setStatus(clientError.kind === "conflict" ? "conflict" : "error");
      return false;
    } finally {
      setIsRefreshing(false);
    }
  }, [draft.trip, tripApi, tripId, updateDraft]);

  useEffect(() => {
    if (itinerary || !tripApi.getTrip) return;
    setStatus("loading");
    void refreshCurrent();
  }, [itinerary, refreshCurrent, tripApi.getTrip]);

  const executePatch = useCallback(
    async (body: PatchItineraryRequest) => {
      if (!tripApi.patchItinerary) return;
      setStatus("saving");
      setMessage(null);
      setFindings([]);
      try {
        const response = await tripApi.patchItinerary(tripId, body);
        if (!response.applied) {
          setFindings(groupByRule(response.validation.violations).map((group) => `${group.copy.title} — ${group.copy.hint}`));
          setMessage("Bản chỉnh sửa chưa được áp dụng. Hãy xử lý các lưu ý trước khi lưu.");
          setStatus("error");
          return;
        }
        const refreshed = await refreshCurrent();
        if (refreshed) navigation.goBack();
      } catch (error) {
        const clientError = asApiClientError(error);
        setMessage(formatApiError(clientError));
        setStatus(clientError.kind === "conflict" ? "conflict" : "error");
      }
    },
    [navigation, refreshCurrent, tripApi, tripId]
  );

  const effectivePoiId = poiId || slot?.poi_id || "";
  const displayedPoi = useMemo(() => {
    if (!effectivePoiId) return null;
    return (
      pois.find((p) => p.poi_id === effectivePoiId) ??
      lookupCatalogPoi(destinationId, effectivePoiId)
    );
  }, [destinationId, effectivePoiId, pois]);

  const isSlotDirty = useMemo(() => {
    if (mode === "add_slot") {
      return Boolean(poiId && trimTime(startTime) && trimTime(endTime));
    }
    if (mode !== "slot" || !slot) return false;
    const basePoi = slot.poi_id;
    const baseStart = slot.start_time.slice(0, 5);
    const baseEnd = slot.end_time.slice(0, 5);
    const baseNote = slot.note ?? "";
    return (
      (poiId || basePoi) !== basePoi ||
      trimTime(startTime) !== baseStart ||
      trimTime(endTime) !== baseEnd ||
      note !== baseNote
    );
  }, [endTime, mode, note, poiId, slot, startTime]);

  const parseTimeToMinutes = (value: string): number | null => {
    const trimmed = trimTime(value);
    const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(trimmed);
    if (!match) return null;
    return Number(match[1]) * 60 + Number(match[2]);
  };

  const startMinutes = parseTimeToMinutes(startTime);
  const endMinutes = parseTimeToMinutes(endTime);
  const startTimeInvalid = trimTime(startTime).length > 0 && startMinutes === null;
  const endTimeInvalid = trimTime(endTime).length > 0 && endMinutes === null;
  const timeRangeInvalid = startMinutes !== null && endMinutes !== null && endMinutes <= startMinutes;
  const timeValidationError = startTimeInvalid
    ? "Giờ bắt đầu phải có dạng HH:MM (00:00 – 23:59)."
    : endTimeInvalid
      ? "Giờ kết thúc phải có dạng HH:MM (00:00 – 23:59)."
      : timeRangeInvalid
        ? "Giờ kết thúc phải sau giờ bắt đầu."
        : null;

  const submitPatch = useCallback(async () => {
    if (!itinerary || isCompleted || !tripApi.patchItinerary) return;
    const start = trimTime(startTime);
    const end = trimTime(endTime);
    const parsedStart = parseTimeToMinutes(start);
    const parsedEnd = parseTimeToMinutes(end);
    if (parsedStart === null || parsedEnd === null) {
      setMessage("Giờ bắt đầu và kết thúc phải có dạng HH:MM.");
      setStatus("error");
      return;
    }
    if (parsedEnd <= parsedStart) {
      setMessage("Giờ kết thúc phải sau giờ bắt đầu.");
      setStatus("error");
      return;
    }
    if (note.length > 300) {
      setMessage("Ghi chú tối đa 300 ký tự.");
      setStatus("error");
      return;
    }

    if (mode === "add_slot") {
      if (!poiId) {
        setMessage("Hãy chọn một địa điểm cùng điểm đến.");
        setStatus("error");
        return;
      }
      await executePatch({
        kind: "add_slot",
        expected_version: itinerary.version,
        day_number: selectedDayNumber,
        poi_id: poiId,
        start_time: start,
        end_time: end,
        note: note.trim() || null
      });
      return;
    }

    const activeSlotId = slot?.slot_id ?? initialSlotId;
    if (!activeSlotId) {
      setMessage("Hãy chọn điểm dừng cần chỉnh sửa.");
      setStatus("error");
      return;
    }

    await executePatch({
      kind: "update_slot",
      expected_version: itinerary.version,
      slot_id: activeSlotId,
      poi_id: poiId || slot?.poi_id || null,
      start_time: start,
      end_time: end,
      note: note.trim() || null
    });
  }, [
    endTime,
    executePatch,
    initialSlotId,
    isCompleted,
    itinerary,
    mode,
    note,
    poiId,
    selectedDayNumber,
    slot,
    startTime,
    tripApi.patchItinerary
  ]);

  const removeSlot = useCallback(async () => {
    if (!itinerary || isCompleted || !tripApi.patchItinerary) return;
    const activeSlotId = slot?.slot_id ?? initialSlotId;
    if (!activeSlotId) return;
    await executePatch({
      kind: "remove_slot",
      expected_version: itinerary.version,
      slot_id: activeSlotId
    });
  }, [executePatch, initialSlotId, isCompleted, itinerary, slot, tripApi.patchItinerary]);

  const handleSelectPoiFromCatalog = useCallback((selectedPoi: PoiMetadata) => {
    if (pickingAccommodation) {
      setAccommodationPoiId(selectedPoi.poi_id);
      setLodgingChanged(true);
    } else {
      setPoiId(selectedPoi.poi_id);
    }
    setIsPoiCatalogOpen(false);
  }, [pickingAccommodation]);

  const toggleTargetDay = (dayNumber: number) => {
    setTargetDays((current) =>
      current.includes(dayNumber)
        ? current.filter((d) => d !== dayNumber)
        : [...current, dayNumber].sort((a, b) => a - b)
    );
  };

  const submitReplan = useCallback(() => {
    if (!itinerary) return;
    const trimmedInstruction = instruction.trim();
    if (lodgingChanged && lodgingMode === "selected" && !accommodationPoiId) {
      setMessage("Hãy chọn chỗ nghỉ từ danh mục.");
      setStatus("error");
      return;
    }
    const temporary = readTripOnlyMemory(tripId);
    if (!trimmedInstruction && replanPreferences.length === 0 && targetDays.length === 0 && !lodgingChanged
      && !temporary.ids.length && !temporary.needsRenewal) {
      setMessage("Hãy chọn ít nhất một ưu tiên hoặc nhập ghi chú.");
      setStatus("error");
      return;
    }
    setMessage(null);
    setFindings([]);
    navigation.navigate("PlanGenerating", {
      mode: "replan",
      tripId,
      replanRequest: {
        expected_version: itinerary.version,
        ...(lodgingChanged ? {
          lodging_mode: lodgingMode,
          ...(lodgingMode === "selected" ? { accommodation_poi_id: accommodationPoiId } : {}),
          drop_off_or_checkin_before_sightseeing: arrivalFirst
        } : {}),
        ...(replanPreferences.length ? { preferences: replanPreferences } : {}),
        ...(targetDays.length ? { target_days: targetDays } : {}),
        ...(trimmedInstruction ? { instruction: trimmedInstruction } : {})
      }
    });
  }, [instruction, itinerary, navigation, readTripOnlyMemory, replanPreferences, targetDays, tripId, lodgingChanged, lodgingMode, accommodationPoiId, arrivalFirst]);

  if (status === "loading" || (!itinerary && !message)) {
    return (
      <AppScreen scroll={false}>
        <ScreenHeader onBack={() => navigation.goBack()} title={mode === "replan" ? "Tối ưu lịch trình" : mode === "add_slot" ? "Thêm điểm dừng" : "Chỉnh sửa điểm dừng"} variant="centered" />
        <SkeletonGroup label="Đang tải lịch trình…">
          <SkeletonBlock height={52} radius={16} />
          <SkeletonBlock height={18} width="45%" />
          <SkeletonRowCard pill={false} tile={44} />
          <SkeletonRowCard pill={false} tile={44} />
          <SkeletonBlock height={120} radius={24} />
        </SkeletonGroup>
      </AppScreen>
    );
  }

  const canSave = status !== "saving" && !isRefreshing && !isCompleted;
  const activeSlotAvailable = Boolean(slot);
  const thumbUrl =
    displayedPoi && isPoiImageVerified(displayedPoi) ? displayedPoi.imageUrl : null;

  const headerSubtitle = mode === "replan"
    ? "Toàn bộ lịch trình"
    : slot
      ? `Ngày ${String(slotPosition?.dayNumber ?? selectedDayNumber).padStart(2, "0")} · ${trimTime(slot.start_time)}`
      : `Ngày ${String(selectedDayNumber).padStart(2, "0")}`;
  const quickOptimize = (prompt: string) => {
    if (!tripId) return;
    navigation.push("ItineraryEdit", { tripId, initialMode: "replan", instruction: prompt });
  };

  return (
    <AppScreen>
      <ScreenHeader
        onBack={() => navigation.goBack()}
        subtitle={headerSubtitle}
        title={mode === "replan" ? "Tối ưu lịch trình" : mode === "add_slot" ? "Thêm điểm dừng" : "Chỉnh sửa điểm dừng"}
        variant="centered"
      />

      {mode !== "add_slot" ? (
        <SegmentedControl
          onChange={(next) => {
            setMessage(null);
            setMode(next);
          }}
          options={[
            { id: "slot", label: "Điểm dừng" },
            { id: "replan", label: "Toàn bộ lịch trình" }
          ]}
          style={styles.modeSwitch}
          value={mode}
        />
      ) : null}

      <View>
        {mode !== "replan" ? (
          <>
            {!initialSlotId && (mode === "slot" || mode === "add_slot") && days.length > 0 ? (
              <View style={styles.block}>
                <MonoLabel>Chọn ngày</MonoLabel>
                <View style={styles.chipsRow}>
                  {days.map((day) => (
                    <ChoiceChip
                      key={day.day_number}
                      label={`Ngày ${String(day.day_number).padStart(2, "0")}`}
                      onPress={() => {
                        setSelectedDayNumber(day.day_number);
                        const nextSlot = day.slots[0] ?? null;
                        setSelectedSlotId(nextSlot?.slot_id ?? null);
                      }}
                      selected={selectedDayNumber === day.day_number}
                      testID={`edit-day-chip-${day.day_number}`}
                    />
                  ))}
                </View>
              </View>
            ) : null}

            {!initialSlotId && mode === "slot" ? (
              <View style={styles.block}>
                <MonoLabel>Chọn điểm dừng</MonoLabel>
                {activeDay && activeDay.slots.length > 0 ? (
                  <View style={styles.slotPickerList}>
                    {activeDay.slots.map((daySlot, idx) => {
                      const isPicked = daySlot.slot_id === selectedSlotId;
                      const slotDone = completedSlotIds.includes(daySlot.slot_id);
                      return (
                        <Pressable
                          accessibilityRole="button"
                          accessibilityState={{ selected: isPicked }}
                          key={daySlot.slot_id}
                          onPress={() => setSelectedSlotId(daySlot.slot_id)}
                          style={[styles.slotPickerItem, isPicked && styles.slotPickerItemSelected]}
                          testID={`edit-slot-picker-${daySlot.slot_id}`}
                        >
                          <MonoLabel color={isPicked ? tokens.color.ink : undefined}>{String(idx + 1).padStart(2, "0")}</MonoLabel>
                          <View style={styles.slotPickerCopy}>
                            <Text numberOfLines={1} style={styles.slotPickerTitle}>{daySlot.poi_name ?? daySlot.poi_id}</Text>
                            <MonoLabel style={styles.slotPickerMeta}>{`${daySlot.start_time.slice(0, 5)} — ${daySlot.end_time.slice(0, 5)}${slotDone ? " · Đã hoàn tất" : ""}`}</MonoLabel>
                          </View>
                        </Pressable>
                      );
                    })}
                  </View>
                ) : (
                  <Text style={styles.emptyText}>Ngày này chưa có điểm dừng nào.</Text>
                )}
              </View>
            ) : null}

            {isCompleted ? (
              <View style={styles.disabledNotice}>
                <Text style={styles.disabledNoticeText}>
                  Điểm dừng đã hoàn tất nên không thể chỉnh sửa. Bạn vẫn có thể xem lại lịch trình hiện tại.
                </Text>
              </View>
            ) : null}

            {!isCompleted && (mode === "add_slot" || activeSlotAvailable) ? (
              <>
                {/* Địa điểm */}
                <View style={styles.secHeaderRow}>
                  <MaterialIcons color={tokens.color.slateMuted} name="location-on" size={16} />
                  <MonoLabel>Địa điểm</MonoLabel>
                </View>
                <Pressable
                  accessibilityRole="button"
                  onPress={() => {
                    setPickingAccommodation(false);
                    setIsPoiCatalogOpen(true);
                  }}
                  style={styles.stopInfoCard}
                  testID="edit-stop-info-card"
                >
                  {thumbUrl ? (
                    <Image source={remoteImageSource(thumbUrl)} style={styles.stopThumb} />
                  ) : (
                    <View style={styles.stopIconFallback}>
                      <MapPin color={tokens.color.green} size={22} strokeWidth={1.9} />
                    </View>
                  )}
                  <View style={styles.stopInfoBody}>
                    <Text numberOfLines={2} style={styles.stopInfoName}>
                      {displayedPoi?.name_vi ?? slot?.poi_name ?? "Chưa chọn địa điểm"}
                    </Text>
                    <Text style={styles.stopInfoChangeHint}>
                      {mode === "add_slot" ? "Chạm để chọn địa điểm" : "Chạm để đổi địa điểm"}
                    </Text>
                  </View>
                  <ChevronRight color={tokens.color.faint} size={22} strokeWidth={1.9} />
                </Pressable>

                {/* Khung giờ */}
                <View style={[styles.secHeaderRow, styles.sectionGap]}>
                  <MaterialIcons color={tokens.color.slateMuted} name="schedule" size={16} />
                  <MonoLabel>Khung giờ</MonoLabel>
                </View>
                <View style={styles.timeRow}>
                  <View style={[styles.timeCard, (startTimeInvalid || timeRangeInvalid) && styles.timeCardInvalid]}>
                    <MonoLabel>Bắt đầu</MonoLabel>
                    <TextInput accessibilityLabel="Giờ bắt đầu" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setStartTime} placeholder="09:00" placeholderTextColor={tokens.color.faint} style={styles.timeInput} testID="edit-start-time-input" value={startTime} />
                  </View>
                  <View style={[styles.timeCard, (endTimeInvalid || timeRangeInvalid) && styles.timeCardInvalid]}>
                    <MonoLabel>Kết thúc</MonoLabel>
                    <TextInput accessibilityLabel="Giờ kết thúc" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setEndTime} placeholder="10:30" placeholderTextColor={tokens.color.faint} style={styles.timeInput} testID="edit-end-time-input" value={endTime} />
                  </View>
                </View>
                {timeValidationError ? (
                  <Text accessibilityRole="alert" style={styles.timeErrorText} testID="edit-time-validation-error">
                    {timeValidationError}
                  </Text>
                ) : null}

                {/* Ghi chú */}
                <View style={[styles.secHeaderRow, styles.sectionGap]}>
                  <MaterialIcons color={tokens.color.slateMuted} name="sticky-note-2" size={16} />
                  <MonoLabel>Ghi chú</MonoLabel>
                </View>
                <TextInput accessibilityLabel="Ghi chú" maxLength={300} multiline onChangeText={setNote} placeholder="Ghi chú thêm" placeholderTextColor={tokens.color.faint} style={styles.noteInput} testID="edit-note-input" value={note} />
                <MonoLabel style={styles.counter}>{`${note.length} / 300`}</MonoLabel>

                {tripId && mode === "slot" ? (
                  <>
                    <MonoLabel style={styles.quickLabel}>Tối ưu nhanh</MonoLabel>
                    <View style={styles.chipsRow}>
                      {QUICK_OPTIMIZE.map((item, index) => <ChoiceChip Icon={index === 0 ? Route : undefined} key={item.label} label={item.label} onPress={() => quickOptimize(item.prompt)} selected={index === 0} />)}
                    </View>
                  </>
                ) : null}

                {findings.length > 0 ? (
                  <View style={styles.findingsCard} testID="itinerary-edit-findings">
                    <TriangleAlert color={tokens.color.redDark} size={22} strokeWidth={1.9} />
                    <View style={styles.findingsCopy}>
                      <Text style={styles.findingsTitle}>Các lưu ý cần xử lý</Text>
                      {findings.map((finding, index) => <Text key={`${finding}-${index}`} style={styles.finding}>{finding}</Text>)}
                    </View>
                  </View>
                ) : null}

                {mode === "slot" && activeSlotAvailable ? (
                  <Pressable
                    accessibilityRole="button"
                    disabled={!canSave}
                    onPress={() => void removeSlot()}
                    style={styles.removeButton}
                    testID="remove-slot-button"
                  >
                    <MaterialIcons color={tokens.color.alertRed} name="delete" size={18} />
                    <Text style={styles.removeButtonText}>Xóa điểm dừng này</Text>
                  </Pressable>
                ) : null}

                <View style={styles.actionRow}>
                  <AppButton fullWidth={false} label="Hủy" onPress={() => navigation.goBack()} style={styles.cancelButton} variant="outline" />
                  <AppButton
                    disabled={!canSave || !isSlotDirty || Boolean(timeValidationError)}
                    fullWidth={false}
                    label="Lưu thay đổi"
                    loading={status === "saving"}
                    onPress={() => void submitPatch()}
                    style={styles.saveButton}
                    testID="apply-itinerary-edit"
                  />
                </View>
              </>
            ) : null}
          </>
        ) : (
          <>
            <View style={styles.aiOptimizeBanner}>
              <Sparkles color={tokens.color.primary} size={20} />
              <View style={styles.aiOptimizeBannerTextCol}>
                <Text style={styles.aiOptimizeTitle}>Tối ưu lịch trình với AI</Text>
                <Text style={styles.aiOptimizeDesc}>
                  Các điểm bạn đã hoàn tất sẽ luôn được giữ nguyên. Bản lịch hiện tại không bị mất cho đến khi bạn xác nhận bản mới.
                </Text>
                {temporaryMemory.ids.length > 0 && !temporaryMemory.needsRenewal
                  ? <Text style={styles.aiOptimizeDesc}>Lưu ý dùng riêng cho chuyến này sẽ được áp dụng khi tối ưu.</Text> : null}
              </View>
            </View>

            {days.length > 0 ? (
              <View style={styles.sectionCard}>
                <Text style={styles.sectionLabel}>Chọn ngày muốn tối ưu (tuỳ chọn)</Text>
                <View style={styles.modeRow}>
                  {days.map((day) => (
                    <ChoiceChip
                      key={day.day_number}
                      label={`Ngày ${day.day_number}`}
                      onPress={() => toggleTargetDay(day.day_number)}
                      selected={targetDays.includes(day.day_number)}
                      testID={`replan-target-day-${day.day_number}`}
                    />
                  ))}
                </View>
              </View>
            ) : null}

            <View style={styles.sectionCard}>
              <Text style={styles.sectionLabel}>Chỗ nghỉ (tuỳ chọn)</Text>
              <View style={styles.modeRow}>
                {LODGING_OPTIONS.map((option) => (
                  <ChoiceChip
                    key={option.mode}
                    label={option.label}
                    selected={lodgingMode === option.mode}
                    testID={`replan-lodging-mode-${option.mode}`}
                    onPress={() => {
                      setLodgingMode(option.mode);
                      setLodgingChanged(true);
                    }}
                  />
                ))}
              </View>
              {lodgingMode === "selected" ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Chọn chỗ nghỉ từ danh mục"
                  testID="replan-select-accommodation-btn"
                  style={styles.sectionCard}
                  onPress={() => {
                    setPickingAccommodation(true);
                    setIsPoiCatalogOpen(true);
                  }}
                >
                  <Text style={styles.sectionLabel}>
                    {pois.find((poi) => poi.poi_id === accommodationPoiId)?.name_vi ?? "Chọn chỗ nghỉ từ danh mục"}
                  </Text>
                </Pressable>
              ) : null}
              <ChoiceChip
                label="Ghé chỗ nghỉ trước khi tham quan ngày đầu"
                selected={arrivalFirst}
                testID="replan-lodging-arrival-first-chip"
                onPress={() => {
                  setArrivalFirst((current) => !current);
                  setLodgingChanged(true);
                }}
              />
            </View>

            {REPLAN_SECTIONS.map((section) => (
              <View key={section.id} style={styles.sectionCard}>
                <Text style={styles.sectionLabel}>{section.label}</Text>
                {section.helper ? <Text style={styles.preferenceHelper}>{section.helper}</Text> : null}
                <View style={styles.modeRow}>
                  {section.options.map((option) => (
                    <ChoiceChip
                      key={option.value}
                      label={option.label}
                      onPress={() =>
                        setSelectedPreferences((current) => ({
                          ...current,
                          [section.id]: current[section.id] === option.value ? undefined : option.value
                        }))
                      }
                      selected={selectedPreferences[section.id] === option.value}
                    />
                  ))}
                </View>
              </View>
            ))}

            <View style={styles.sectionCard}>
              <Text style={styles.sectionLabel}>Gợi ý nhanh & Yêu cầu riêng</Text>
              <View style={styles.modeRow}>
                {REPLAN_QUICK_PROMPTS.map((prompt) => (
                  <ChoiceChip
                    key={prompt}
                    label={prompt}
                    onPress={() =>
                      setInstruction((current) => (current.trim() === prompt ? "" : prompt))
                    }
                    selected={instruction.trim() === prompt}
                  />
                ))}
              </View>
              <TextField
                label="Ghi chú thêm"
                maxLength={1000}
                multiline
                onChangeText={setInstruction}
                placeholder="Tùy chọn: mô tả yêu cầu riêng của bạn"
                value={instruction}
              />
            </View>

            <AppButton
              disabled={!canSave}
              icon={AutoAwesomeIcon}
              label="Thực hiện tối ưu"
              loading={status === "saving"}
              onPress={submitReplan}
              testID="replan-itinerary-button"
            />
          </>
        )}

        {message ? (
          <Text accessibilityRole="alert" style={styles.errorText}>
            {message}
          </Text>
        ) : null}
        {findings.length > 0 && (mode === "replan" || isCompleted || !(mode === "add_slot" || activeSlotAvailable)) ? (
          <View style={styles.findingsCard} testID="itinerary-edit-findings">
            <TriangleAlert color={tokens.color.redDark} size={22} strokeWidth={1.9} />
            <View style={styles.findingsCopy}>
              <Text style={styles.findingsTitle}>Các lưu ý cần xử lý</Text>
              {findings.map((finding, index) => <Text key={`${finding}-${index}`} style={styles.finding}>{finding}</Text>)}
            </View>
          </View>
        ) : null}
        {status === "conflict" ? (
          <AppButton
            disabled={isRefreshing}
            label="Tải lại lịch mới nhất"
            loading={isRefreshing}
            onPress={() => void refreshCurrent()}
            testID="reload-itinerary-after-conflict"
            variant="outline"
          />
        ) : null}
      </View>

      <AreaPoiCatalogModal
        actionLabel="Chọn địa điểm"
        destinationId={destinationId}
        destinationName={destinationName}
        error={poisError}
        excludedPoiId={mode === "slot" ? effectivePoiId || null : null}
        loading={poisLoading}
        onClose={() => setIsPoiCatalogOpen(false)}
        onRetry={() => void loadDestinationPois()}
        onSelectPoi={handleSelectPoiFromCatalog}
        pois={pickingAccommodation ? pois.filter((poi) => poi.category === "accommodation") : pois}
        saving={status === "saving"}
        visible={isPoiCatalogOpen}
      />
    </AppScreen>
  );
}
