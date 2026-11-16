import { useCallback, useEffect, useMemo, useState } from "react";
import { Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { MapPin, Trash2 } from "lucide-react-native";

import { ApiClientError, asApiClientError } from "../../api/client/errors";
import type {
  PatchItineraryRequest,
  ReplanPreference,
  TripResponse
} from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BackButton, ChoiceChip, TextField } from "../../components/FormControls";
import { ScreenLoader } from "../../components/AsyncState";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { AreaPoiCatalogModal } from "./components/AreaPoiCatalogModal";
import { lookupCatalogPoi } from "./data/poiCatalog";
import {
  mergeDestinationPoiSummary,
  toDestinationId,
  tripResponseToItineraryResponse,
  type PoiMetadata
} from "./models/itineraryContracts";
import { styles } from "./ItineraryEditScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "ItineraryEdit">;
type EditMode = "note" | "replace_poi" | "reschedule" | "add_slot" | "remove_slot" | "replan";
type Status = "idle" | "loading" | "saving" | "error" | "conflict";
type ReplanSection = "weather" | "setting" | "pace" | "travel";

const REPLAN_SECTIONS: Array<{
  id: ReplanSection;
  label: string;
  helper?: string;
  options: Array<{ label: string; value: ReplanPreference }>;
}> = [
  {
    id: "weather",
    label: "Thời tiết",
    helper: "Đây là ưu tiên tham khảo; dự báo đã xác minh vẫn là dữ liệu quyết định.",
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

function trimTime(value: string): string {
  return value.trim().replace(/[^0-9:]/g, "");
}

function formatApiError(error: ApiClientError): string {
  if (error.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
  if (error.kind === "unavailable") return "Dịch vụ chỉnh lịch đang tạm thời không khả dụng. Vui lòng thử lại.";
  if (error.kind === "validation_error") return error.message || "Dữ liệu chỉnh lịch chưa đúng quy cách.";
  return error.message || "Không thể cập nhật lịch trình.";
}

export function ItineraryEditScreen({ route, navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { tripApi } = useAuth();
  const tripId = route.params.tripId;
  const initialSlotId = route.params.slotId;
  const initialDayNumber = route.params.dayNumber;
  const initialModeParam = route.params.initialMode;
  const openPoiPickerParam = Boolean(route.params.openPoiPicker);

  const [status, setStatus] = useState<Status>("idle");
  const [mode, setMode] = useState<EditMode>(() => {
    if (initialModeParam) return initialModeParam;
    return initialSlotId ? "note" : "replan";
  });
  const [selectedDayNumber, setSelectedDayNumber] = useState<number>(initialDayNumber ?? 1);
  const [selectedSlotId, setSelectedSlotId] = useState<string | null>(initialSlotId ?? null);
  const [note, setNote] = useState("");
  const [poiId, setPoiId] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [instruction, setInstruction] = useState("");
  const [selectedPreferences, setSelectedPreferences] = useState<Partial<Record<ReplanSection, ReplanPreference>>>({});
  const [targetDays, setTargetDays] = useState<number[]>([]);
  const [pois, setPois] = useState<PoiMetadata[]>([]);
  const [poisLoading, setPoisLoading] = useState(false);
  const [poisError, setPoisError] = useState<string | null>(null);
  const [isPoiCatalogOpen, setIsPoiCatalogOpen] = useState(
    () => Boolean(openPoiPickerParam && (initialModeParam === "replace_poi" || initialModeParam === "add_slot"))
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

  const isSlotEditMode =
    mode === "note" || mode === "replace_poi" || mode === "reschedule" || mode === "remove_slot";

  const isCompleted = Boolean(
    draft.trip?.status === "completed" ||
      (isSlotEditMode && slot && completedSlotIds.includes(slot.slot_id))
  );

  const replanPreferences = REPLAN_SECTIONS.flatMap((section) => {
    const value = selectedPreferences[section.id];
    return value ? [value] : [];
  });

  const selectedPoiSummary = useMemo(
    () => pois.find((poi) => poi.poi_id === poiId) ?? null,
    [poiId, pois]
  );

  useEffect(() => {
    if (isSlotEditMode && slot) {
      setNote(slot.note ?? "");
      setStartTime(slot.start_time.slice(0, 5));
      setEndTime(slot.end_time.slice(0, 5));
    }
  }, [isSlotEditMode, slot]);

  const loadDestinationPois = useCallback(async () => {
    if (!tripApi.getDestinationPois || !destinationId) return;
    setPoisLoading(true);
    setPoisError(null);
    try {
      const response = await tripApi.getDestinationPois(destinationId);
      const merged = (response.items ?? []).map((item) =>
        mergeDestinationPoiSummary(destinationId, item, lookupCatalogPoi(destinationId, item.poi_id))
      );
      setPois(merged);
    } catch (error) {
      const clientError = asApiClientError(error);
      setPois([]);
      setPoisError(clientError.message || "Không thể tải danh sách địa điểm.");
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
    void tripApi.getTrip(tripId).then((current) => {
      if (!cancelled) setCompletedSlotIds(current.completed_slot_ids ?? []);
    }).catch(() => {
      // The edit form remains usable; the backend still enforces immutability.
    });
    return () => { cancelled = true; };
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
          trip: draft.trip?.trip_id === current.trip_id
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

  const executePatch = useCallback(async (body: PatchItineraryRequest) => {
    if (!tripApi.patchItinerary) return;
    setStatus("saving");
    setMessage(null);
    setFindings([]);
    try {
      const response = await tripApi.patchItinerary(tripId, body);
      if (!response.applied) {
        setFindings(response.validation.violations.map((violation) => violation.message));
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
  }, [navigation, refreshCurrent, tripApi, tripId]);

  const submitPatch = useCallback(async () => {
    if (!itinerary || isCompleted || !tripApi.patchItinerary) return;
    let body: PatchItineraryRequest;
    if (mode === "add_slot") {
      if (!poiId) {
        setMessage("Hãy chọn một địa điểm cùng điểm đến.");
        setStatus("error");
        return;
      }
      const start = trimTime(startTime);
      const end = trimTime(endTime);
      if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(start) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(end)) {
        setMessage("Giờ bắt đầu và kết thúc phải có dạng HH:MM.");
        setStatus("error");
        return;
      }
      if (note.length > 300) {
        setMessage("Ghi chú tối đa 300 ký tự.");
        setStatus("error");
        return;
      }
      body = {
        kind: "add_slot",
        expected_version: itinerary.version,
        day_number: selectedDayNumber,
        poi_id: poiId,
        start_time: start,
        end_time: end,
        note: note.trim() || null
      };
    } else {
      const activeSlotId = slot?.slot_id ?? initialSlotId;
      if (!activeSlotId) {
        setMessage("Hãy chọn điểm dừng cần chỉnh sửa.");
        setStatus("error");
        return;
      }
      if (mode === "note") {
        if (note.length > 300) {
          setMessage("Ghi chú tối đa 300 ký tự.");
          setStatus("error");
          return;
        }
        body = { kind: "note", expected_version: itinerary.version, slot_id: activeSlotId, note: note.trim() || null };
      } else if (mode === "replace_poi") {
        if (!poiId) {
          setMessage("Hãy chọn một địa điểm cùng điểm đến.");
          setStatus("error");
          return;
        }
        body = { kind: "replace_poi", expected_version: itinerary.version, slot_id: activeSlotId, poi_id: poiId };
      } else if (mode === "remove_slot") {
        body = { kind: "remove_slot", expected_version: itinerary.version, slot_id: activeSlotId };
      } else {
        const start = trimTime(startTime);
        const end = trimTime(endTime);
        if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(start) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(end)) {
          setMessage("Giờ bắt đầu và kết thúc phải có dạng HH:MM.");
          setStatus("error");
          return;
        }
        body = { kind: "reschedule", expected_version: itinerary.version, slot_id: activeSlotId, start_time: start, end_time: end };
      }
    }
    await executePatch(body);
  }, [endTime, executePatch, initialSlotId, isCompleted, itinerary, mode, note, poiId, selectedDayNumber, slot, startTime, tripApi.patchItinerary]);

  const handleSelectPoiFromCatalog = useCallback(
    (selectedPoi: PoiMetadata) => {
      setPoiId(selectedPoi.poi_id);
      setIsPoiCatalogOpen(false);
      if (mode === "replace_poi" && itinerary && !isCompleted) {
        const activeSlotId = slot?.slot_id ?? initialSlotId;
        if (activeSlotId) {
          void executePatch({
            kind: "replace_poi",
            expected_version: itinerary.version,
            slot_id: activeSlotId,
            poi_id: selectedPoi.poi_id
          });
        }
      }
    },
    [executePatch, initialSlotId, isCompleted, itinerary, mode, slot]
  );

  const toggleTargetDay = (dayNumber: number) => {
    setTargetDays((current) =>
      current.includes(dayNumber)
        ? current.filter((d) => d !== dayNumber)
        : [...current, dayNumber].sort((a, b) => a - b)
    );
  };

  const submitReplan = useCallback(async () => {
    if (!itinerary || !tripApi.replanItinerary) return;
    const trimmedInstruction = instruction.trim();
    if (!trimmedInstruction && replanPreferences.length === 0 && targetDays.length === 0) {
      setMessage("Hãy chọn ít nhất một ưu tiên hoặc nhập ghi chú.");
      setStatus("error");
      return;
    }
    setStatus("saving");
    setMessage(null);
    setFindings([]);
    try {
      const response = await tripApi.replanItinerary(tripId, {
        expected_version: itinerary.version,
        ...(replanPreferences.length ? { preferences: replanPreferences } : {}),
        ...(targetDays.length ? { target_days: targetDays } : {}),
        ...(trimmedInstruction ? { instruction: trimmedInstruction } : {})
      });
      updateDraft({
        itinerary: response,
        trip: draft.trip?.trip_id === tripId
          ? { ...draft.trip, version: response.version }
          : draft.trip
      });
      navigation.replace("ItineraryResult", { tripId });
    } catch (error) {
      const clientError = asApiClientError(error);
      setMessage(formatApiError(clientError));
      setStatus(clientError.kind === "conflict" ? "conflict" : "error");
    }
  }, [draft.trip, instruction, itinerary, navigation, replanPreferences, targetDays, tripApi, tripId, updateDraft]);

  if (status === "loading" || (!itinerary && !message)) {
    return <AppScreen scroll={false}><ScreenLoader label="Đang tải lịch trình…" /></AppScreen>;
  }

  const canSave = status !== "saving" && !isRefreshing && !isCompleted;
  const activeSlotAvailable = Boolean(slot);
  const topSectionMode: "slot" | "add_slot" | "replan" =
    mode === "replan" ? "replan" : mode === "add_slot" ? "add_slot" : "slot";

  return (
    <AppScreen>
      <View style={styles.header}>
        <BackButton onPress={() => navigation.goBack()} />
        <Text style={styles.navTitle}>Chỉnh lịch trình</Text>
        <View style={styles.headerSpacer} />
      </View>
      <View style={styles.content}>
        <Text style={styles.title}>
          {topSectionMode === "add_slot"
            ? "Thêm điểm dừng"
            : topSectionMode === "slot"
              ? "Chỉnh sửa điểm dừng"
              : "Tối ưu lại lịch"}
        </Text>
        <Text style={styles.subtitle}>
          {topSectionMode === "replan"
            ? "Planner sẽ tạo một bản nháp mới; bản lịch hiện tại vẫn được giữ nguyên cho đến khi bạn xác nhận."
            : "Kiểm tra các thay đổi trước khi áp dụng vào bản lịch hiện tại."}
        </Text>

        {!initialSlotId ? (
          <View style={styles.modeRow}>
            <ChoiceChip
              label="Tối ưu lại lịch"
              onPress={() => {
                setMessage(null);
                setFindings([]);
                setMode("replan");
              }}
              selected={topSectionMode === "replan"}
              testID="edit-tab-replan"
            />
            <ChoiceChip
              label="Sửa điểm dừng"
              onPress={() => {
                setMessage(null);
                setFindings([]);
                setMode("note");
              }}
              selected={topSectionMode === "slot"}
              testID="edit-tab-slot"
            />
            <ChoiceChip
              label="Thêm điểm dừng"
              onPress={() => {
                setMessage(null);
                setFindings([]);
                setNote("");
                setPoiId("");
                setMode("add_slot");
              }}
              selected={topSectionMode === "add_slot"}
              testID="edit-tab-add-slot"
            />
          </View>
        ) : null}

        {!initialSlotId && (topSectionMode === "slot" || topSectionMode === "add_slot") && days.length > 0 ? (
          <View style={styles.preferenceSection}>
            <Text style={styles.sectionLabel}>Chọn ngày</Text>
            <View style={styles.modeRow}>
              {days.map((day) => (
                <ChoiceChip
                  key={day.day_number}
                  label={`Ngày ${day.day_number}`}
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

        {!initialSlotId && topSectionMode === "slot" ? (
          <View style={styles.preferenceSection}>
            <Text style={styles.sectionLabel}>Chọn điểm dừng cần sửa</Text>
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
                      <Text style={styles.slotPickerTitle}>
                        #{idx + 1} · {daySlot.poi_name ?? daySlot.poi_id}
                      </Text>
                      <Text style={styles.slotPickerMeta}>
                        {daySlot.start_time.slice(0, 5)} – {daySlot.end_time.slice(0, 5)}
                        {slotDone ? " · Đã hoàn tất" : ""}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            ) : (
              <Text style={styles.emptyText}>Ngày này chưa có điểm dừng nào.</Text>
            )}
          </View>
        ) : null}

        {topSectionMode === "slot" && activeSlotAvailable && slot ? (
          <View style={styles.slotCard}>
            <Text style={styles.slotName}>{slot.poi_name ?? slot.poi_id}</Text>
            <Text style={styles.slotMeta}>{slot.start_time.slice(0, 5)} – {slot.end_time.slice(0, 5)}</Text>
          </View>
        ) : null}

        {isCompleted ? (
          <View style={styles.disabledNotice}>
            <Text style={styles.disabledNoticeText}>Điểm dừng đã hoàn tất nên không thể chỉnh sửa. Bạn vẫn có thể xem lại lịch trình hiện tại.</Text>
          </View>
        ) : null}

        {topSectionMode === "slot" && activeSlotAvailable && !isCompleted ? (
          <>
            <Text style={styles.sectionLabel}>Loại chỉnh sửa</Text>
            <View style={styles.modeRow}>
              <ChoiceChip label="Ghi chú" onPress={() => setMode("note")} selected={mode === "note"} />
              <ChoiceChip label="Đổi địa điểm" onPress={() => setMode("replace_poi")} selected={mode === "replace_poi"} />
              <ChoiceChip label="Đổi giờ" onPress={() => setMode("reschedule")} selected={mode === "reschedule"} />
              <ChoiceChip label="Xóa điểm" onPress={() => setMode("remove_slot")} selected={mode === "remove_slot"} />
            </View>
            {mode === "note" ? <TextField label="Ghi chú" maxLength={300} multiline onChangeText={setNote} placeholder="Ví dụ: cần chỗ nghỉ chân" value={note} /> : null}
            {mode === "replace_poi" ? (
              <View style={styles.preferenceSection}>
                <AppButton
                  label="Mở danh sách địa điểm khu vực"
                  onPress={() => setIsPoiCatalogOpen(true)}
                  testID="open-area-poi-catalog-btn"
                  variant="outline"
                />
                {selectedPoiSummary ? (
                  <View style={styles.selectedPoiBox}>
                    <MapPin color={tokens.color.primary} size={16} />
                    <Text style={styles.selectedPoiText}>
                      Đã chọn: {selectedPoiSummary.name_vi}
                    </Text>
                  </View>
                ) : null}
                <View style={styles.modeRow}>
                  {pois.filter((poi) => poi.poi_id !== slot?.poi_id).map((poi) => (
                    <ChoiceChip key={poi.poi_id} label={poi.name_vi} onPress={() => setPoiId(poi.poi_id)} selected={poiId === poi.poi_id} />
                  ))}
                  {pois.length === 0 ? <Text style={styles.emptyText}>Chưa tải được danh sách địa điểm để thay thế.</Text> : null}
                </View>
              </View>
            ) : null}
            {mode === "reschedule" ? (
              <>
                <TextField label="Giờ bắt đầu" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setStartTime} placeholder="09:00" value={startTime} />
                <TextField label="Giờ kết thúc" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setEndTime} placeholder="10:00" value={endTime} />
              </>
            ) : null}
            {mode === "remove_slot" ? (
              <View style={styles.removeNotice}>
                <Trash2 color={tokens.color.danger} size={16} />
                <Text style={styles.removeNoticeText}>
                  Điểm dừng "{slot?.poi_name ?? slot?.poi_id}" sẽ bị xóa khỏi ngày {selectedDayNumber}.
                </Text>
              </View>
            ) : null}
            <AppButton
              disabled={!canSave}
              label={mode === "remove_slot" ? "Xác nhận xóa điểm dừng" : "Kiểm tra và áp dụng"}
              loading={status === "saving"}
              onPress={() => void submitPatch()}
              testID="apply-itinerary-edit"
            />
          </>
        ) : null}

        {topSectionMode === "add_slot" && !isCompleted ? (
          <>
            <AppButton
              label={selectedPoiSummary ? `Đã chọn: ${selectedPoiSummary.name_vi} (Đổi)` : "Chọn địa điểm từ danh sách khu vực"}
              onPress={() => setIsPoiCatalogOpen(true)}
              testID="open-area-poi-catalog-btn"
              variant="outline"
            />
            {pois.length > 0 && !selectedPoiSummary ? (
              <View style={styles.modeRow}>
                {pois.slice(0, 8).map((poi) => (
                  <ChoiceChip
                    key={poi.poi_id}
                    label={poi.name_vi}
                    onPress={() => setPoiId(poi.poi_id)}
                    selected={poiId === poi.poi_id}
                  />
                ))}
              </View>
            ) : null}
            <TextField label="Giờ bắt đầu" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setStartTime} placeholder="09:00" value={startTime} />
            <TextField label="Giờ kết thúc" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setEndTime} placeholder="10:30" value={endTime} />
            <TextField label="Ghi chú" maxLength={300} multiline onChangeText={setNote} placeholder="Ví dụ: tham quan buổi sáng" value={note} />
            <AppButton
              disabled={!canSave}
              label="Thêm vào lịch trình"
              loading={status === "saving"}
              onPress={() => void submitPatch()}
              testID="apply-itinerary-edit"
            />
          </>
        ) : null}

        {topSectionMode === "replan" ? (
          <>
            {days.length > 0 ? (
              <View style={styles.preferenceSection}>
                <Text style={styles.sectionLabel}>Ngày muốn tối ưu (tuỳ chọn)</Text>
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
            {REPLAN_SECTIONS.map((section) => (
              <View key={section.id} style={styles.preferenceSection}>
                <Text style={styles.sectionLabel}>{section.label}</Text>
                {section.helper ? <Text style={styles.preferenceHelper}>{section.helper}</Text> : null}
                <View style={styles.modeRow}>
                  {section.options.map((option) => (
                    <ChoiceChip
                      key={option.value}
                      label={option.label}
                      onPress={() => setSelectedPreferences((current) => ({
                        ...current,
                        [section.id]: current[section.id] === option.value ? undefined : option.value
                      }))}
                      selected={selectedPreferences[section.id] === option.value}
                    />
                  ))}
                </View>
              </View>
            ))}
            <TextField label="Ghi chú thêm" hint="Tùy chọn: mô tả yêu cầu riêng của bạn" maxLength={1000} multiline onChangeText={setInstruction} placeholder="Ví dụ: cần nghỉ giữa các điểm…" value={instruction} />
            <AppButton disabled={!canSave} label="Tạo bản nháp tối ưu" loading={status === "saving"} onPress={() => void submitReplan()} testID="replan-itinerary-button" />
          </>
        ) : null}

        {message ? <Text accessibilityRole="alert" style={styles.errorText}>{message}</Text> : null}
        {findings.length > 0 ? (
          <View style={styles.findingsCard} testID="itinerary-edit-findings">
            <Text style={styles.findingsTitle}>Các lưu ý cần xử lý</Text>
            {findings.map((finding, index) => <Text key={`${finding}-${index}`} style={styles.finding}>• {finding}</Text>)}
          </View>
        ) : null}
        {status === "conflict" ? (
          <AppButton disabled={isRefreshing} label="Tải lại lịch mới nhất" loading={isRefreshing} onPress={() => void refreshCurrent()} variant="outline" testID="reload-itinerary-after-conflict" />
        ) : null}
      </View>

      <AreaPoiCatalogModal
        actionLabel={mode === "add_slot" ? "Chọn địa điểm" : "Chọn & Lưu"}
        destinationId={destinationId}
        destinationName={destinationName}
        error={poisError}
        excludedPoiId={mode === "replace_poi" ? slot?.poi_id ?? null : null}
        loading={poisLoading}
        onClose={() => setIsPoiCatalogOpen(false)}
        onRetry={() => void loadDestinationPois()}
        onSelectPoi={handleSelectPoiFromCatalog}
        pois={pois}
        saving={status === "saving"}
        visible={isPoiCatalogOpen}
      />
    </AppScreen>
  );
}
