import { ArrowRight, Check, ChevronLeft, CircleCheck, CircleHelp, Clock, Cloud, Heart, Lock, TriangleAlert } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { IncidentDecision, IncidentOption, ReportIncidentRequest, TripApi, TripResponse } from "../../../api/client/tourGuideApi";
import { ApiClientError } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { IconBadge } from "../../../components/IconBadge";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import { StepProgressBar } from "../../../components/StepProgressBar";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../../trip/TripDraftContext";
import { tripResponseToItineraryResponse } from "../../trip/models/itineraryContracts";
import { styles } from "./IncidentReportScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "IncidentReport">;
type IncidentType = ReportIncidentRequest["incident_type"];
type Step = 1 | 2 | 3 | 4 | 5;
const stepTitles: Record<Step, { light: string; bold: string }> = {
  1: { light: "Bạn gặp ", bold: "vấn đề gì?" },
  2: { light: "Phần lịch ", bold: "bị ảnh hưởng" },
  3: { light: "Chọn ", bold: "phương án" },
  4: { light: "Xác nhận ", bold: "thay đổi" },
  5: { light: "Đã ", bold: "cập nhật" }
};
/** 19-bao-su-co shows three steps: problem + affected stops, options, confirmation. */
const displayStep: Record<Step, number> = { 1: 1, 2: 1, 3: 2, 4: 3, 5: 3 };

function tripDayIndex(start: string | null, end: string | null): number | null {
  if (!start || !end) return null;
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const first = Date.parse(`${start}T00:00:00Z`);
  const last = Date.parse(`${end}T00:00:00Z`);
  if (Number.isNaN(first) || Number.isNaN(last) || today < first || today > last) return null;
  return Math.round((today - first) / 86_400_000) + 1;
}
const incidentTypes = [
  { id: "delay", label: "Bị trễ giờ", caption: "Không kịp lịch kế tiếp", Icon: Clock },
  { id: "fatigue", label: "Cảm thấy mệt", caption: "Muốn đi nhẹ nhàng hơn", Icon: Heart },
  { id: "poi_closed", label: "Địa điểm đóng cửa", caption: "Điểm đến không mở", Icon: Lock },
  { id: "heavy_rain", label: "Thời tiết xấu", caption: "Mưa lớn, không thể đi ngoài trời", Icon: Cloud },
  { id: "other", label: "Vấn đề khác", caption: "Chọn hoạt động bị ảnh hưởng", Icon: CircleHelp }
] as const;

export function IncidentReportScreen({ navigation, route }: Props) {
  const { tripApi, identity } = useAuth();
  const tripId = route.params?.tripId;
  return <AppScreen>
    {tripId && identity ? <IncidentFlow key={identity.email + ":" + tripId} api={tripApi} tripId={tripId} onBack={() => navigation.goBack()} onReplan={() => navigation.navigate("ItineraryEdit", { tripId, initialMode: "replan" })} /> : <>
      <ScreenHeader backLabel="Quay lại lịch trình" onBack={() => navigation.goBack()} title="Báo sự cố" />
      <StatusRow label="Cần đăng nhập và mở một chuyến đi để báo sự cố" variant="muted" />
    </>}
  </AppScreen>;
}

function IncidentFlow({ api, tripId, onBack, onReplan }: { api: TripApi; tripId: string; onBack: () => void; onReplan: () => void }) {
  const { draft, updateDraft } = useTripDraft();
  const draftRef = useRef(draft);
  draftRef.current = draft;
  const [trip, setTrip] = useState<TripResponse | null>(null);
  const [decision, setDecision] = useState<IncidentDecision | null>(null);
  const [step, setStep] = useState<Step>(1);
  const [type, setType] = useState<IncidentType | null>(null);
  const [affected, setAffected] = useState<string[]>([]);
  const [selectedDays, setSelectedDays] = useState<number[]>([]);
  const [seconds, setSeconds] = useState(0);
  const reportController = useRef<AbortController | null>(null);
  const [optionId, setOptionId] = useState<string | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsReplan, setNeedsReplan] = useState(false);
  const [reload, setReload] = useState(0);
  const active = useRef(false);
  const inFlight = useRef(false);

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    setSeconds(0);
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [busy]);

  useEffect(() => {
    active.current = true;
    let cancelled = false;
    setStatus("loading");
    setError(null);
    void (async () => {
      try {
        if (!api.getTrip || !api.resumeIncident) throw new Error("unavailable");
        const pending = await api.resumeIncident(tripId);
        const current = await api.getTrip(tripId);
        if (cancelled) return;
        setTrip(current);
        setDecision(pending);
        setType(pending.incident_type ?? null);
        setAffected(pending.affected_slot_ids ?? []);
        setOptionId(null);
        setStep(pending.status === "awaiting_user" ? 3 : 1);
        setStatus("ready");
      } catch {
        if (!cancelled) setStatus("error");
      }
    })();
    return () => { active.current = false; cancelled = true; reportController.current?.abort(); };
  }, [api, tripId, reload]);

  const options = decision?.options ?? [];
  const option = options.find((item) => item.option_id === optionId);
  const refresh = () => setReload((value) => value + 1);
  const handleError = (failure: unknown) => {
    if (failure instanceof ApiClientError && failure.kind === "validation_error" && failure.message === "Incident planning failed") {
      setNeedsReplan(false);
      setError("Hiện tại không có phương án tối ưu phù hợp với lịch trình. Hãy thử chọn hoạt động hoặc loại sự cố khác.");
      return;
    }
    // Backend 409 for itineraries saved before the current rules (e.g. lodging): only a full re-optimization can fix it.
    if (failure instanceof ApiClientError && failure.kind === "conflict" && failure.message.includes("re-optimized")) {
      setNeedsReplan(true);
      setError("Lịch trình này được tạo theo quy tắc cũ nên chưa thể xử lý sự cố. Hãy tối ưu lại toàn bộ lịch trình rồi báo sự cố lại.");
      return;
    }
    setNeedsReplan(false);
    setError(failure instanceof ApiClientError && failure.kind === "conflict"
      ? "Lịch trình hoặc quyết định đã thay đổi. Tải lại để tiếp tục."
      : "Không thể xử lý sự cố. Kiểm tra kết nối và tải lại tiến trình.");
  };
  const report = async () => {
    if (!trip || !type || !affected.length || !api.reportIncident || inFlight.current) return;
    inFlight.current = true;
    const controller = new AbortController();
    reportController.current = controller;
    setBusy(true);
    setError(null);
    try {
      const next = await api.reportIncident(tripId, { expected_version: trip.version, incident_type: type, affected_slot_ids: affected }, controller.signal);
      if (!active.current || controller.signal.aborted) return;
      setDecision(next);
      setOptionId(null);
      setStep(3);
    } catch (failure) {
      if (active.current && !controller.signal.aborted) {
        setDecision(null);
        handleError(failure);
        setStep(3);
      }
    } finally {
      inFlight.current = false;
      reportController.current = null;
      if (active.current) setBusy(false);
      if (active.current && controller.signal.aborted) refresh();
    }
  };
  const choose = async () => {
    if (!decision?.decision_id || !option || option.requires_booking_change || !option.validation.is_valid || !api.chooseIncident || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.chooseIncident(tripId, { decision_id: decision.decision_id, option_id: option.option_id, expected_version: decision.state_version });
      if (!active.current) return;
      const itinerary = tripResponseToItineraryResponse(updated);
      const currentDraft = draftRef.current;
      if (itinerary && (currentDraft.trip?.trip_id === tripId || currentDraft.itinerary?.trip_id === tripId)) {
        updateDraft({ itinerary, ...(currentDraft.trip?.trip_id === tripId ? { trip: { ...currentDraft.trip, version: updated.version } } : {}) });
      }
      setStep(5);
    } catch (failure) {
      if (active.current) handleError(failure);
    } finally {
      inFlight.current = false;
      if (active.current) setBusy(false);
    }
  };

  const header = (
    <View style={styles.steps}>
      <Pressable accessibilityLabel="Quay lại lịch trình" accessibilityRole="button" hitSlop={6} onPress={onBack} style={styles.backButton}>
        <ChevronLeft color={tokens.color.ink} size={22} strokeWidth={1.9} />
      </Pressable>
      <View style={styles.progress}><StepProgressBar currentStep={displayStep[step]} totalSteps={3} /></View>
      <MonoLabel color={tokens.color.ink}>{`${displayStep[step]} / 3`}</MonoLabel>
    </View>
  );
  if (status === "loading") return <>{header}<StatusRow label="Đảng tải màn hình form thông báo sự cố" variant="info" /></>;
  if (status === "error") return <>{header}<StatusRow label="Không thể tải chuyến đi hoặc quyết định đang chờ" variant="danger" /><AppButton label="Thử lại" onPress={refresh} /></>;
  if (!trip?.itinerary) return <>{header}<StatusRow label="Chuyến đi chưa có lịch trình để điều chỉnh" variant="muted" /></>;
  const dayIndex = tripDayIndex(trip.start_date, trip.end_date);

  return <View style={styles.container} testID="incident-report-screen">
    {header}
    <Text style={styles.lead}>{dayIndex ? `Báo sự cố · Ngày ${String(dayIndex).padStart(2, "0")}` : "Báo sự cố"}</Text>
    <Text accessibilityRole="header" style={styles.headline}>{stepTitles[step].light}<Text style={styles.headlineBold}>{stepTitles[step].bold}</Text></Text>
    {error ? <><StatusRow label={error} variant="danger" />{needsReplan ? <AppButton label="Tối ưu lại lịch trình" onPress={onReplan} testID="incident-replan-entry" /> : <AppButton label="Tải lại tiến trình" variant="outline" disabled={busy} onPress={refresh} />}</> : null}
    {busy ? <View style={styles.card} accessibilityLiveRegion="polite">
      <ActivityIndicator color={tokens.color.primary} />
      <Text style={styles.typeCaption}>Đã chờ {seconds} giây</Text>
      <Text style={styles.cardTitle}>Tiến trình xử lý sự cố</Text>
      <Text style={styles.typeCaption}>{step <= 2 ? "1. Đã gửi sự cố và phần lịch bị ảnh hưởng" : "1. Đã gửi phương án bạn xác nhận"}</Text>
      <StatusRow label={step <= 2 ? "Đang tìm phương án điều chỉnh cho phần lịch đã chọn…" : "Đang lưu phương án đã xác nhận…"} variant="info" />
    </View> : null}
    {step === 1 || step === 2 ? <>
      <View style={styles.grid}>
        {incidentTypes.map((item) => {
          const active = type === item.id;
          return (
            <Pressable
              accessibilityLabel={item.label}
              accessibilityHint={item.caption}
              accessibilityRole="radio"
              accessibilityState={{ checked: active }}
              key={item.id}
              onPress={() => setType(item.id)}
              style={[styles.typeTile, active && styles.typeTileActive]}
              testID={"incident-type-" + item.id}
            >
              <View style={[styles.typeIcon, active && styles.typeIconActive]}><item.Icon color={tokens.color.ink} size={16} strokeWidth={1.9} /></View>
              <Text style={[styles.typeLabel, active && styles.typeLabelActive]}>{item.label}</Text>
            </Pressable>
          );
        })}
      </View>
      <SectionHeader spaced title="Chọn ngày điều chỉnh" />
      {trip.itinerary.days.map((day) => <Pressable key={day.day_number} disabled={busy} accessibilityRole="checkbox" accessibilityState={{ checked: selectedDays.includes(day.day_number), disabled: busy }} style={styles.slotOption} testID={`incident-day-${day.day_number}`} onPress={() => {
        const selected = selectedDays.includes(day.day_number);
        setSelectedDays((previous) => selected ? previous.filter((number) => number !== day.day_number) : [...previous, day.day_number]);
        if (selected) setAffected((previous) => previous.filter((id) => !day.slots.some((slot) => slot.slot_id === id)));
      }}><Text style={styles.slotPlace}>{selectedDays.includes(day.day_number) ? "✓ " : "○ "}Ngày {day.day_number}</Text></Pressable>)}
      <SectionHeader spaced title="Hoạt động bị ảnh hưởng" />
      {trip.itinerary.days.filter((day) => selectedDays.includes(day.day_number)).map((day) => <View key={day.day_number} style={styles.dayGroup}>
        {trip.itinerary!.days.length > 1 ? <MonoLabel>{`Ngày ${String(day.day_number).padStart(2, "0")}`}</MonoLabel> : null}
        {day.slots.map((slot) => {
          const done = (trip.completed_slot_ids ?? []).includes(slot.slot_id);
          const selected = affected.includes(slot.slot_id);
          return <Pressable key={slot.slot_id} disabled={done || busy} accessibilityLabel={slot.poi_name ?? "Hoạt động"} accessibilityRole="checkbox" accessibilityState={{ checked: selected, disabled: done || busy }} style={[styles.slotOption, selected && styles.slotOptionOn, done && styles.slotOptionDone]} onPress={() => setAffected((previous) => selected ? previous.filter((id) => id !== slot.slot_id) : [...previous, slot.slot_id])} testID={"incident-slot-" + slot.slot_id}>
            <View style={[styles.radio, selected && styles.radioOn, done && styles.radioDone]}>{done ? <Check color={tokens.color.green} size={14} strokeWidth={2.4} /> : selected ? <Check color={tokens.color.lime} size={14} strokeWidth={2.4} /> : null}</View>
            <Text numberOfLines={1} style={styles.slotPlace}>{slot.poi_name ?? "Hoạt động"}</Text>
            <MonoLabel>{done ? "Đã xong" : slot.start_time.slice(0, 5)}</MonoLabel>
          </Pressable>;
        })}
      </View>)}
      <Text style={styles.note}>Hoạt động đã hoàn thành và đặt chỗ đã xác nhận được bảo vệ khi điều chỉnh.</Text>
      <AppButton disabled={!type || !affected.length || selectedDays.some((number) => !trip.itinerary!.days.find((day) => day.day_number === number)?.slots.some((slot) => affected.includes(slot.slot_id))) || busy || !!error || !api.reportIncident} label="Tìm phương án điều chỉnh" onPress={() => void report()} testID="incident-next-options" />
      <Text style={styles.note}>Chọn ít nhất một hoạt động cho mỗi ngày cần điều chỉnh.</Text>
      {busy && reportController.current ? <AppButton label="Hủy" onPress={() => reportController.current?.abort()} variant="outline" testID="incident-cancel" /> : null}
    </> : null}
    {step === 3 ? <>
      {!options.length ? <View style={styles.card} testID="incident-empty-options">
        <Text style={styles.headline}>0</Text>
        <Text style={styles.cardTitle}>Hiện tại không có lịch trình nào</Text>
        <AppButton label="Quay lại báo sự cố" onPress={refresh} variant="outline" />
      </View> : null}
      {options.length === 1 ? <StatusRow label="Hiện chỉ tìm được 1 phương án phù hợp." variant="info" /> : null}
      {options.length > 1 ? <StatusRow label={`Có ${options.length} phương án phù hợp để so sánh.`} variant="info" /> : null}
      {options.map((item, index) => <OptionCard original={trip.itinerary!} active={optionId === item.option_id} index={index} key={item.option_id} onPress={() => setOptionId(item.option_id)} option={item} />)}
      {options.length ? <AppButton disabled={!option || option.requires_booking_change || !option.validation.is_valid || !!error} icon={ArrowRight} label="Tiếp tục" onPress={() => setStep(4)} testID="incident-next-confirm" /> : null}
      <AppButton label="Tiếp tục sau" onPress={onBack} variant="outline" />
    </> : null}
    {step === 4 && option ? <>
      <OptionCard original={trip.itinerary!} active index={options.indexOf(option)} option={option} />
      <StatusRow label="Lịch trình chỉ thay đổi khi bạn xác nhận." variant="info" />
      <AppButton disabled={busy || !!error || !decision?.decision_id || !api.chooseIncident} icon={Check} label="Xác nhận phương án" onPress={() => void choose()} testID="incident-confirm" />
      <AppButton label="Bước trước" disabled={busy} onPress={() => setStep(3)} variant="outline" />
    </> : null}
    {step === 5 ? <View style={styles.done} testID="incident-done">
      <IconBadge Icon={CircleCheck} size="lg" tone="success" />
      <Text style={styles.doneTitle}>Đã cập nhật lịch trình</Text>
      <Text style={styles.doneText}>Phương án đã được lưu trên máy chủ.</Text>
      <AppButton label="Quay lại lịch trình" onPress={onBack} variant="soft" />
    </View> : null}
  </View>;
}

function OptionCard({ option, original, index, active, onPress }: { option: IncidentOption; original: IncidentOption["itinerary"]; index: number; active: boolean; onPress?: () => void }) {
  const cost = option.cost_delta_vnd === null ? "Chưa xác minh" : option.cost_delta_vnd.toLocaleString("vi-VN") + " ₫";
  const flatten = (itinerary: IncidentOption["itinerary"]) => itinerary.days.flatMap((day) => day.slots.map((slot) => ({ day: day.day_number, slot })));
  const before = flatten(original);
  const after = flatten(option.itinerary);
  const same = (a: typeof before[number], b: typeof before[number]) => a.day === b.day && (a.slot.poi_id ?? a.slot.poi_name) === (b.slot.poi_id ?? b.slot.poi_name) && a.slot.start_time === b.slot.start_time && a.slot.end_time === b.slot.end_time;
  const removed = before.filter((item) => !after.some((other) => same(item, other)));
  const added = after.filter((item) => !before.some((other) => same(item, other)));
  return <Pressable accessibilityRole="radio" accessibilityState={{ checked: active, disabled: !onPress }} disabled={!onPress} onPress={onPress} style={[styles.option, active && styles.optionActive]} testID={"incident-option-" + option.option_id}>
    <View style={styles.cardHead}><Text style={styles.cardTitle}>Phương án {index + 1}</Text>{active ? <Check color={tokens.color.primary} size={18} /> : null}</View>
    {Object.entries(option.weather_status ?? {}).filter(([, status]) => status !== "available").map(([date]) => <Text key={date} style={styles.warning}>Ngày {date}: thời tiết chưa được xác minh.</Text>)}
    {option.itinerary.days.map((day) => <View key={day.day_number}>
      <Text style={styles.typeLabel}>Ngày {day.day_number}</Text>
      {[...day.slots.map((slot) => ({ slot, removed: false })), ...removed.filter((item) => item.day === day.day_number).map(({ slot }) => ({ slot, removed: true }))].sort((a, b) => a.slot.start_time.localeCompare(b.slot.start_time)).map(({ slot, removed: isRemoved }) => {
        const isAdded = !isRemoved && added.some((item) => item.day === day.day_number && item.slot.slot_id === slot.slot_id);
        const name = slot.poi_name ?? "Hoạt động";
        return <View key={`${isRemoved ? "removed" : "current"}-${slot.slot_id}`} style={[styles.slotRow, isRemoved && styles.removedSlot]} accessibilityLabel={isRemoved ? `Đã bỏ: ${name}` : isAdded ? `Đã thêm: ${name}` : undefined} accessible={isRemoved || isAdded}>
          <Text style={[styles.slotTime, isRemoved && styles.removedText, isAdded && styles.addedText]}>{slot.start_time.slice(0, 5)}</Text><View style={styles.slotCopy}><Text style={[styles.slotPlace, isRemoved && styles.removedText, isAdded && styles.addedText]}>{isAdded ? "+ " : ""}{name} · {slot.end_time.slice(0, 5)}</Text>{!isRemoved ? <Text style={styles.typeCaption}>Di chuyển: {slot.travel_minutes_from_prev == null || slot.travel_status !== "verified" ? "Chưa xác minh" : slot.travel_minutes_from_prev + " phút"}</Text> : null}</View>
        </View>;
      })}
    </View>)}
    <Text style={styles.factValue}>Chênh lệch chi phí: {cost}</Text>
    {!option.requires_booking_change ? <Text style={styles.typeCaption}>Đặt chỗ đã xác nhận được bảo vệ.</Text> : null}
    {option.requires_booking_change || !option.validation.is_valid ? <View style={styles.factRow}><TriangleAlert color={tokens.color.warningText} size={15} /><Text style={styles.warning}>{option.requires_booking_change ? "Cần phê duyệt đặt chỗ riêng" : "Phương án chưa đạt kiểm tra"}</Text></View> : null}
  </Pressable>;
}
