import { useCallback, useEffect, useMemo, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError, asApiClientError } from "../../api/client/errors";
import type {
  DestinationPoiSummary,
  PatchItineraryRequest,
  ReplanPreference,
  TripResponse
} from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BackButton, ChoiceChip, TextField } from "../../components/FormControls";
import { ScreenLoader } from "../../components/AsyncState";
import type { RootStackParamList } from "../../navigation/types";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { tripResponseToItineraryResponse } from "./models/itineraryContracts";
import { styles } from "./ItineraryEditScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "ItineraryEdit">;
type EditMode = "note" | "replace_poi" | "reschedule" | "replan";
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
  const [status, setStatus] = useState<Status>("idle");
  const [mode, setMode] = useState<EditMode>(initialSlotId ? "note" : "replan");
  const [note, setNote] = useState("");
  const [poiId, setPoiId] = useState("");
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [instruction, setInstruction] = useState("");
  const [selectedPreferences, setSelectedPreferences] = useState<Partial<Record<ReplanSection, ReplanPreference>>>({});
  const [pois, setPois] = useState<DestinationPoiSummary[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [findings, setFindings] = useState<string[]>([]);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [completedSlotIds, setCompletedSlotIds] = useState<string[]>(
    () => (draft.trip as (TripResponse & { completed_slot_ids?: string[] }) | null)?.completed_slot_ids ?? []
  );

  const itinerary = draft.itinerary?.trip_id === tripId ? draft.itinerary : null;
  const destinationId = itinerary?.destination_id ?? draft.trip?.destination_id ?? "da-lat";
  const slot = useMemo(
    () => itinerary?.itinerary.days.flatMap((day) => day.slots).find((item) => item.slot_id === initialSlotId) ?? null,
    [initialSlotId, itinerary]
  );
  const isCompleted = Boolean(
    (initialSlotId && completedSlotIds.includes(initialSlotId)) || draft.trip?.status === "completed"
  );
  const replanPreferences = REPLAN_SECTIONS.flatMap((section) => {
    const value = selectedPreferences[section.id];
    return value ? [value] : [];
  });

  useEffect(() => {
    if (slot) {
      setNote(slot.note ?? "");
      setStartTime(slot.start_time.slice(0, 5));
      setEndTime(slot.end_time.slice(0, 5));
    }
  }, [slot]);

  useEffect(() => {
    if (!tripApi.getDestinationPois || !destinationId) return;
    let cancelled = false;
    void tripApi.getDestinationPois(destinationId).then((response) => {
      if (!cancelled) setPois(response.items ?? []);
    }).catch(() => {
      if (!cancelled) setPois([]);
    });
    return () => { cancelled = true; };
  }, [destinationId, tripApi]);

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
            ? { ...draft.trip, version: current.version }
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

  const submitPatch = useCallback(async () => {
    if (!itinerary || !initialSlotId || isCompleted || !tripApi.patchItinerary) return;
    let body: PatchItineraryRequest;
    if (mode === "note") {
      if (note.length > 300) {
        setMessage("Ghi chú tối đa 300 ký tự.");
        setStatus("error");
        return;
      }
      body = { kind: "note", expected_version: itinerary.version, slot_id: initialSlotId, note: note.trim() || null };
    } else if (mode === "replace_poi") {
      if (!poiId) {
        setMessage("Hãy chọn một địa điểm cùng điểm đến.");
        setStatus("error");
        return;
      }
      body = { kind: "replace_poi", expected_version: itinerary.version, slot_id: initialSlotId, poi_id: poiId };
    } else {
      const start = trimTime(startTime);
      const end = trimTime(endTime);
      if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(start) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(end)) {
        setMessage("Giờ bắt đầu và kết thúc phải có dạng HH:MM.");
        setStatus("error");
        return;
      }
      body = { kind: "reschedule", expected_version: itinerary.version, slot_id: initialSlotId, start_time: start, end_time: end };
    }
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
  }, [initialSlotId, isCompleted, itinerary, mode, navigation, note, poiId, refreshCurrent, startTime, endTime, tripApi, tripId]);

  const submitReplan = useCallback(async () => {
    if (!itinerary || !tripApi.replanItinerary) return;
    const trimmedInstruction = instruction.trim();
    if (!trimmedInstruction && replanPreferences.length === 0) {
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
        ...(trimmedInstruction ? { instruction: trimmedInstruction } : {})
      });
      updateDraft({ itinerary: response });
      navigation.replace("ItineraryResult", { tripId });
    } catch (error) {
      const clientError = asApiClientError(error);
      setMessage(formatApiError(clientError));
      setStatus(clientError.kind === "conflict" ? "conflict" : "error");
    }
  }, [instruction, itinerary, navigation, replanPreferences, tripApi, tripId, updateDraft]);

  if (status === "loading" || (!itinerary && !message)) {
    return <AppScreen scroll={false}><ScreenLoader label="Đang tải lịch trình…" /></AppScreen>;
  }

  const showSlotEditor = Boolean(initialSlotId && slot);
  const canSave = status !== "saving" && !isRefreshing && !isCompleted;

  return (
    <AppScreen>
      <View style={styles.header}>
        <BackButton onPress={() => navigation.goBack()} />
        <Text style={styles.navTitle}>Chỉnh lịch trình</Text>
        <View style={styles.headerSpacer} />
      </View>
      <View style={styles.content}>
        <Text style={styles.title}>{showSlotEditor ? "Chỉnh sửa điểm dừng" : "Tối ưu lại lịch"}</Text>
        <Text style={styles.subtitle}>
          {showSlotEditor ? "Kiểm tra các thay đổi trước khi áp dụng vào bản lịch hiện tại." : "Planner sẽ tạo một bản nháp mới; bản lịch hiện tại vẫn được giữ nguyên cho đến khi bạn xác nhận."}
        </Text>

        {showSlotEditor ? (
          <View style={styles.slotCard}>
            <Text style={styles.slotName}>{slot?.poi_name ?? slot?.poi_id}</Text>
            <Text style={styles.slotMeta}>{slot?.start_time.slice(0, 5)} – {slot?.end_time.slice(0, 5)}</Text>
          </View>
        ) : null}

        {isCompleted ? (
          <View style={styles.disabledNotice}>
            <Text style={styles.disabledNoticeText}>Điểm dừng đã hoàn tất nên không thể chỉnh sửa. Bạn vẫn có thể xem lại lịch trình hiện tại.</Text>
          </View>
        ) : null}

        {showSlotEditor && !isCompleted ? (
          <>
            <Text style={styles.sectionLabel}>Loại chỉnh sửa</Text>
            <View style={styles.modeRow}>
              <ChoiceChip label="Ghi chú" onPress={() => setMode("note")} selected={mode === "note"} />
              <ChoiceChip label="Đổi địa điểm" onPress={() => setMode("replace_poi")} selected={mode === "replace_poi"} />
              <ChoiceChip label="Đổi giờ" onPress={() => setMode("reschedule")} selected={mode === "reschedule"} />
            </View>
            {mode === "note" ? <TextField label="Ghi chú" maxLength={300} multiline onChangeText={setNote} placeholder="Ví dụ: cần chỗ nghỉ chân" value={note} /> : null}
            {mode === "replace_poi" ? (
              <View style={styles.modeRow}>
                {pois.filter((poi) => poi.poi_id !== slot?.poi_id).map((poi) => (
                  <ChoiceChip key={poi.poi_id} label={poi.name_vi} onPress={() => setPoiId(poi.poi_id)} selected={poiId === poi.poi_id} />
                ))}
                {pois.length === 0 ? <Text style={styles.emptyText}>Chưa tải được danh sách địa điểm để thay thế.</Text> : null}
              </View>
            ) : null}
            {mode === "reschedule" ? (
              <>
                <TextField label="Giờ bắt đầu" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setStartTime} placeholder="09:00" value={startTime} />
                <TextField label="Giờ kết thúc" keyboardType="numbers-and-punctuation" maxLength={5} onChangeText={setEndTime} placeholder="10:00" value={endTime} />
              </>
            ) : null}
            <AppButton disabled={!canSave} label="Kiểm tra và áp dụng" loading={status === "saving"} onPress={() => void submitPatch()} testID="apply-itinerary-edit" />
          </>
        ) : null}

        {!showSlotEditor ? (
          <>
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
    </AppScreen>
  );
}
