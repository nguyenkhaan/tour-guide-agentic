import { ArrowRight, BatteryLow, Check, CircleCheck, CircleHelp, Clock, CloudRain, DoorClosed, Lock, TriangleAlert } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { IncidentDecision, IncidentOption, ReportIncidentRequest, TripApi, TripResponse } from "../../../api/client/tourGuideApi";
import { ApiClientError } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { IconBadge } from "../../../components/IconBadge";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import { StepProgressBar } from "../../../components/StepProgressBar";
import type { RootStackParamList } from "../../../navigation/types";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../../trip/TripDraftContext";
import { tripResponseToItineraryResponse } from "../../trip/models/itineraryContracts";
import { styles } from "./IncidentReportScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "IncidentReport">;
type IncidentType = ReportIncidentRequest["incident_type"];
type Step = 1 | 2 | 3 | 4 | 5;
const stepTitles: Record<Step, string> = { 1: "Bạn gặp vấn đề gì?", 2: "Phần lịch bị ảnh hưởng", 3: "Chọn phương án", 4: "Xác nhận thay đổi", 5: "Hoàn tất" };
const incidentTypes = [
  { id: "heavy_rain", label: "Mưa lớn", caption: "Không thể đi ngoài trời", Icon: CloudRain },
  { id: "poi_closed", label: "Địa điểm đóng cửa", caption: "Điểm đến không mở", Icon: DoorClosed },
  { id: "delay", label: "Bị trễ giờ", caption: "Không kịp lịch kế tiếp", Icon: Clock },
  { id: "fatigue", label: "Cảm thấy mệt", caption: "Muốn đi nhẹ nhàng hơn", Icon: BatteryLow },
  { id: "other", label: "Vấn đề khác", caption: "Chọn hoạt động bị ảnh hưởng", Icon: CircleHelp }
] as const;

export function IncidentReportScreen({ navigation, route }: Props) {
  const { tripApi, identity } = useAuth();
  const tripId = route.params?.tripId;
  return <AppScreen>
    <ScreenHeader backLabel="Quay lại lịch trình" onBack={() => navigation.goBack()} title="Báo sự cố" />
    {tripId && identity ? <IncidentFlow key={identity.email + ":" + tripId} api={tripApi} tripId={tripId} onBack={() => navigation.goBack()} /> : <StatusRow label="Cần đăng nhập và mở một chuyến đi để báo sự cố" variant="muted" />}
  </AppScreen>;
}

function IncidentFlow({ api, tripId, onBack }: { api: TripApi; tripId: string; onBack: () => void }) {
  const { draft, updateDraft } = useTripDraft();
  const draftRef = useRef(draft);
  draftRef.current = draft;
  const [trip, setTrip] = useState<TripResponse | null>(null);
  const [decision, setDecision] = useState<IncidentDecision | null>(null);
  const [step, setStep] = useState<Step>(1);
  const [type, setType] = useState<IncidentType | null>(null);
  const [affected, setAffected] = useState<string[]>([]);
  const [optionId, setOptionId] = useState<string | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  const active = useRef(false);
  const inFlight = useRef(false);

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
    return () => { active.current = false; cancelled = true; };
  }, [api, tripId, reload]);

  const options = decision?.options ?? [];
  const option = options.find((item) => item.option_id === optionId);
  const refresh = () => setReload((value) => value + 1);
  const handleError = (failure: unknown) => {
    setError(failure instanceof ApiClientError && failure.kind === "conflict"
      ? "Lịch trình hoặc quyết định đã thay đổi. Tải lại để tiếp tục."
      : "Không thể xử lý sự cố. Kiểm tra kết nối và tải lại tiến trình.");
  };
  const report = async () => {
    if (!trip || !type || !affected.length || !api.reportIncident || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const next = await api.reportIncident(tripId, { expected_version: trip.version, incident_type: type, affected_slot_ids: affected });
      if (!active.current) return;
      setDecision(next);
      setOptionId(null);
      setStep(3);
    } catch (failure) {
      if (active.current) handleError(failure);
    } finally {
      inFlight.current = false;
      if (active.current) setBusy(false);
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

  if (status === "loading") return <StatusRow label="Đang tải tiến trình sự cố" variant="info" />;
  if (status === "error") return <><StatusRow label="Không thể tải chuyến đi hoặc quyết định đang chờ" variant="danger" /><AppButton label="Thử lại" onPress={refresh} /></>;
  if (!trip?.itinerary) return <StatusRow label="Chuyến đi chưa có lịch trình để điều chỉnh" variant="muted" />;

  return <View style={styles.container} testID="incident-report-screen">
    {step < 5 ? <StepProgressBar currentStep={step} totalSteps={4} /> : null}
    <SectionHeader Icon={featureIcons.incident} title={stepTitles[step]} />
    {error ? <><StatusRow label={error} variant="danger" /><AppButton label="Tải lại tiến trình" variant="outline" disabled={busy} onPress={refresh} /></> : null}
    {busy ? <View style={styles.card} accessibilityLiveRegion="polite">
      <Text style={styles.cardTitle}>Tiến trình xử lý sự cố</Text>
      <Text style={styles.typeCaption}>{step === 2 ? "1. Đã gửi sự cố và phần lịch bị ảnh hưởng" : "1. Đã gửi phương án bạn xác nhận"}</Text>
      <StatusRow label={step === 2 ? "Đang tìm phương án điều chỉnh cho phần lịch đã chọn…" : "Đang lưu phương án đã xác nhận…"} variant="info" />
    </View> : null}
    {step === 1 ? <>
      <View style={styles.grid}>
        {incidentTypes.map((item) => {
          const active = type === item.id;
          return (
            <Pressable
              accessibilityLabel={item.label}
              accessibilityRole="radio"
              accessibilityState={{ checked: active }}
              key={item.id}
              onPress={() => setType(item.id)}
              style={[styles.typeTile, active && styles.typeTileActive]}
              testID={"incident-type-" + item.id}
            >
              <IconBadge Icon={item.Icon} tone={active ? "lime" : "neutral"} />
              <Text style={[styles.typeLabel, active && styles.typeLabelActive]}>{item.label}</Text>
              <Text style={[styles.typeCaption, active && styles.typeCaptionActive]}>{item.caption}</Text>
            </Pressable>
          );
        })}
      </View>
      <AppButton disabled={!type} icon={ArrowRight} label="Xem phần bị ảnh hưởng" onPress={() => setStep(2)} testID="incident-next-impact" />
    </> : null}
    {step === 2 ? <>
      {trip.itinerary.days.map((day) => <View key={day.day_number} style={styles.card}>
        <Text style={styles.cardTitle}>Ngày {day.day_number}</Text>
        {day.slots.map((slot) => {
          const done = (trip.completed_slot_ids ?? []).includes(slot.slot_id);
          const selected = affected.includes(slot.slot_id);
          return <Pressable key={slot.slot_id} disabled={done || busy} accessibilityRole="checkbox" accessibilityState={{ checked: selected, disabled: done || busy }} style={styles.slotRow} onPress={() => setAffected((previous) => selected ? previous.filter((id) => id !== slot.slot_id) : [...previous, slot.slot_id])} testID={"incident-slot-" + slot.slot_id}>
            <Text style={styles.slotTime}>{slot.start_time.slice(0, 5)}</Text>
            {done ? <Lock color={tokens.color.muted} size={16} /> : selected ? <Check color={tokens.color.primary} size={16} /> : <CircleHelp color={tokens.color.muted} size={16} />}
            <View style={styles.slotCopy}><Text style={styles.slotPlace}>{slot.poi_name ?? "Hoạt động"}</Text>{done ? <Text style={styles.typeCaption}>Đã hoàn thành · giữ nguyên</Text> : null}</View>
          </Pressable>;
        })}
      </View>)}
      <StatusRow label="Các hoạt động đã hoàn thành và đặt chỗ đã xác nhận được bảo vệ khi điều chỉnh." variant="info" />
      <AppButton disabled={!affected.length || busy || !!error || !api.reportIncident} icon={ArrowRight} label="Xem phương án điều chỉnh" onPress={() => void report()} testID="incident-next-options" />
      <AppButton label="Bước trước" disabled={busy} onPress={() => setStep(1)} variant="outline" />
    </> : null}
    {step === 3 ? <>
      {!options.length ? <StatusRow label="Chưa có phương án hợp lệ. Tải lại để kiểm tra tiến trình." variant="muted" /> : null}
      {options.map((item, index) => <OptionCard active={optionId === item.option_id} index={index} key={item.option_id} onPress={() => setOptionId(item.option_id)} option={item} />)}
      <AppButton disabled={!option || option.requires_booking_change || !option.validation.is_valid || !!error} icon={ArrowRight} label="Tiếp tục" onPress={() => setStep(4)} testID="incident-next-confirm" />
      <AppButton label="Tiếp tục sau" onPress={onBack} variant="outline" />
    </> : null}
    {step === 4 && option ? <>
      <OptionCard active index={options.indexOf(option)} option={option} />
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

function OptionCard({ option, index, active, onPress }: { option: IncidentOption; index: number; active: boolean; onPress?: () => void }) {
  const cost = option.cost_delta_vnd === null ? "Chưa xác minh" : option.cost_delta_vnd.toLocaleString("vi-VN") + " ₫";
  return <Pressable accessibilityRole="radio" accessibilityState={{ checked: active, disabled: !onPress }} disabled={!onPress} onPress={onPress} style={[styles.option, active && styles.optionActive]} testID={"incident-option-" + option.option_id}>
    <View style={styles.cardHead}><Text style={styles.cardTitle}>Phương án {index + 1}</Text>{active ? <Check color={tokens.color.primary} size={18} /> : null}</View>
    {option.itinerary.days.map((day) => <View key={day.day_number}>
      <Text style={styles.typeLabel}>Ngày {day.day_number}</Text>
      {day.slots.map((slot) => <View key={slot.slot_id} style={styles.slotRow}>
        <Text style={styles.slotTime}>{slot.start_time.slice(0, 5)}</Text><View style={styles.slotCopy}><Text style={styles.slotPlace}>{slot.poi_name ?? "Hoạt động"} · {slot.end_time.slice(0, 5)}</Text><Text style={styles.typeCaption}>Di chuyển: {slot.travel_minutes_from_prev == null || slot.travel_status !== "verified" ? "Chưa xác minh" : slot.travel_minutes_from_prev + " phút"}</Text></View>
      </View>)}
    </View>)}
    <Text style={styles.factValue}>Chênh lệch chi phí: {cost}</Text>
    {option.requires_booking_change || !option.validation.is_valid ? <View style={styles.factRow}><TriangleAlert color={tokens.color.warningText} size={15} /><Text style={styles.warning}>{option.requires_booking_change ? "Cần phê duyệt đặt chỗ riêng" : "Phương án chưa đạt kiểm tra"}</Text></View> : null}
  </Pressable>;
}
