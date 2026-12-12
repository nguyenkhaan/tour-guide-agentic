import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useEffect, useRef, useState, type ComponentProps } from "react";
import { ActivityIndicator, Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { IncidentDecision, IncidentOption, ReportIncidentRequest, TripApi, TripResponse } from "../../../api/client/tourGuideApi";
import { ApiClientError } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { Badge } from "../../../components/Badge";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import { StepProgressBar } from "../../../components/StepProgressBar";
import type { RootStackParamList } from "../../../navigation/types";
import { materialIcon } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useUiLanguage, type UiLanguage } from "../../../config/uiLanguage";
import { useAuth } from "../../auth/AuthContext";
import { useTripDraft } from "../../trip/TripDraftContext";
import { tripResponseToItineraryResponse } from "../../trip/models/itineraryContracts";
import { styles } from "./IncidentReportScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "IncidentReport">;
type IncidentType = ReportIncidentRequest["incident_type"];
type Step = 1 | 2 | 3 | 4 | 5;
const stepTitlesVi: Record<Step, { light: string; bold: string }> = {
  1: { light: "Bạn gặp ", bold: "vấn đề gì?" },
  2: { light: "Phần lịch ", bold: "bị ảnh hưởng" },
  3: { light: "Chọn ", bold: "phương án" },
  4: { light: "Xác nhận ", bold: "thay đổi" },
  5: { light: "Đã ", bold: "cập nhật" }
};
const stepTitlesEn: Record<Step, { light: string; bold: string }> = {
  1: { light: "What ", bold: "happened?" },
  2: { light: "Affected ", bold: "schedule" },
  3: { light: "Choose ", bold: "an option" },
  4: { light: "Confirm ", bold: "changes" },
  5: { light: "Itinerary ", bold: "updated" }
};
/** 05-on-trip.html shows 4 steps: INC-01 problem, INC-02 affected schedule, INC-03 options, INC-04 confirm/done. */
const displayStep: Record<Step, number> = { 1: 1, 2: 2, 3: 3, 4: 4, 5: 4 };

function tripDayIndex(start: string | null, end: string | null): number | null {
  if (!start || !end) return null;
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const first = Date.parse(`${start}T00:00:00Z`);
  const last = Date.parse(`${end}T00:00:00Z`);
  if (Number.isNaN(first) || Number.isNaN(last) || today < first || today > last) return null;
  return Math.round((today - first) / 86_400_000) + 1;
}
const SearchMatIcon = materialIcon("search");
const ArrowForwardMatIcon = materialIcon("arrow-forward");
const CheckMatIcon = materialIcon("check");

type IncidentTypeMeta = {
  id: IncidentType;
  label: string;
  caption: string;
  icon: ComponentProps<typeof MaterialIcons>["name"];
  tileBg: string;
  iconColor: string;
};

const incidentTypesVi: ReadonlyArray<IncidentTypeMeta> = [
  { id: "delay", label: "Bị trễ giờ", caption: "Không kịp lịch kế tiếp", icon: "schedule", tileBg: tokens.color.cautionWash, iconColor: tokens.color.cautionAmber },
  { id: "fatigue", label: "Cảm thấy mệt", caption: "Muốn đi nhẹ nhàng hơn", icon: "battery-2-bar", tileBg: tokens.color.lagoonWash, iconColor: tokens.color.lagoonInk },
  { id: "poi_closed", label: "Địa điểm đóng cửa", caption: "Điểm đến không mở", icon: "door-front", tileBg: tokens.color.alertWash, iconColor: tokens.color.alertRed },
  { id: "heavy_rain", label: "Thời tiết xấu", caption: "Mưa lớn, không thể đi ngoài trời", icon: "thunderstorm", tileBg: tokens.color.roamBlueWash, iconColor: tokens.color.roamBlue },
  { id: "other", label: "Vấn đề khác", caption: "Chọn hoạt động bị ảnh hưởng", icon: "more-horiz", tileBg: tokens.color.mist, iconColor: tokens.color.slateMuted }
];
const incidentTypesEn: ReadonlyArray<IncidentTypeMeta> = [
  { id: "delay", label: "Running late", caption: "Cannot make the next stop", icon: "schedule", tileBg: tokens.color.cautionWash, iconColor: tokens.color.cautionAmber },
  { id: "fatigue", label: "Feeling tired", caption: "Prefer a lighter pace", icon: "battery-2-bar", tileBg: tokens.color.lagoonWash, iconColor: tokens.color.lagoonInk },
  { id: "poi_closed", label: "Place closed", caption: "Destination is not open", icon: "door-front", tileBg: tokens.color.alertWash, iconColor: tokens.color.alertRed },
  { id: "heavy_rain", label: "Bad weather", caption: "Heavy rain, cannot go outdoors", icon: "thunderstorm", tileBg: tokens.color.roamBlueWash, iconColor: tokens.color.roamBlue },
  { id: "other", label: "Other issue", caption: "Select affected activities", icon: "more-horiz", tileBg: tokens.color.mist, iconColor: tokens.color.slateMuted }
];

export function IncidentReportScreen({ navigation, route }: Props) {
  const { tripApi, identity } = useAuth();
  const { language } = useUiLanguage();
  const en = language === "en";
  const tripId = route.params?.tripId;
  return <AppScreen>
    {tripId && identity ? <IncidentFlow key={identity.email + ":" + tripId} api={tripApi} tripId={tripId} onBack={() => navigation.goBack()} onReplan={() => navigation.navigate("ItineraryEdit", { tripId, initialMode: "replan" })} /> : <>
      <ScreenHeader backLabel={en ? "Back to itinerary" : "Quay lại lịch trình"} onBack={() => navigation.goBack()} title={en ? "Report incident" : "Báo sự cố"} />
      <StatusRow label={en ? "Sign in and open a trip to report an incident" : "Cần đăng nhập và mở một chuyến đi để báo sự cố"} variant="muted" />
    </>}
  </AppScreen>;
}

function IncidentFlow({ api, tripId, onBack, onReplan }: { api: TripApi; tripId: string; onBack: () => void; onReplan: () => void }) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const stepTitles = en ? stepTitlesEn : stepTitlesVi;
  const incidentTypes = en ? incidentTypesEn : incidentTypesVi;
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
      setError(en ? "No suitable alternative is available right now. Try selecting a different activity or incident type." : "Hiện tại không có phương án tối ưu phù hợp với lịch trình. Hãy thử chọn hoạt động hoặc loại sự cố khác.");
      return;
    }
    // Backend 409 for itineraries saved before the current rules (e.g. lodging): only a full re-optimization can fix it.
    if (failure instanceof ApiClientError && failure.kind === "conflict" && failure.message.includes("re-optimized")) {
      setNeedsReplan(true);
      setError(en ? "This itinerary uses older rules and cannot run incident recovery yet. Re-optimize the full itinerary and try again." : "Lịch trình này được tạo theo quy tắc cũ nên chưa thể xử lý sự cố. Hãy tối ưu lại toàn bộ lịch trình rồi báo sự cố lại.");
      return;
    }
    setNeedsReplan(false);
    setError(failure instanceof ApiClientError && failure.kind === "conflict"
      ? (en ? "The itinerary or decision was updated. Reload to continue." : "Lịch trình hoặc quyết định đã thay đổi. Tải lại để tiếp tục.")
      : (en ? "Could not handle the incident. Check your connection and reload." : "Không thể xử lý sự cố. Kiểm tra kết nối và tải lại tiến trình."));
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

  const handleHeaderBack = () => {
    if (step === 2 && !busy) { setStep(1); return; }
    if (step === 3 && !busy) { setStep(2); return; }
    if (step === 4 && !busy) { setStep(3); return; }
    onBack();
  };

  const header = (
    <View style={styles.steps}>
      <Pressable accessibilityLabel={en ? "Back to itinerary" : "Quay lại lịch trình"} accessibilityRole="button" hitSlop={6} onPress={handleHeaderBack} style={styles.backButton}>
        <MaterialIcons color={tokens.color.inkSoft} name={step === 1 || step === 5 ? "close" : "arrow-back-ios-new"} size={18} />
      </Pressable>
      <View style={styles.progress}><StepProgressBar currentStep={displayStep[step]} totalSteps={4} /></View>
      <MonoLabel color={tokens.color.slateMuted}>{`${displayStep[step]} / 4`}</MonoLabel>
    </View>
  );
  if (status === "loading") return <>{header}<StatusRow label={en ? "Loading incident report form" : "Đang tải biểu mẫu báo sự cố"} variant="info" /></>;
  if (status === "error") return <>{header}<StatusRow label={en ? "Could not load trip or pending decision" : "Không thể tải chuyến đi hoặc quyết định đang chờ"} variant="danger" /><AppButton label={en ? "Retry" : "Thử lại"} onPress={refresh} /></>;
  if (!trip?.itinerary) return <>{header}<StatusRow label={en ? "This trip has no itinerary to adjust yet" : "Chuyến đi chưa có lịch trình để điều chỉnh"} variant="muted" /></>;
  const dayIndex = tripDayIndex(trip.start_date, trip.end_date);

  return <View style={styles.container} testID="incident-report-screen">
    {header}
    <Text style={styles.lead}>{dayIndex ? (en ? `Report incident · Day ${String(dayIndex).padStart(2, "0")}` : `Báo sự cố · Ngày ${String(dayIndex).padStart(2, "0")}`) : (en ? "Report incident" : "Báo sự cố")}</Text>
    <Text accessibilityRole="header" style={styles.headline}>{stepTitles[step].light}<Text style={styles.headlineBold}>{stepTitles[step].bold}</Text></Text>
    {error ? <><StatusRow label={error} variant="danger" />{needsReplan ? <AppButton label={en ? "Re-optimize itinerary" : "Tối ưu lại lịch trình"} onPress={onReplan} testID="incident-replan-entry" /> : <AppButton label={en ? "Reload progress" : "Tải lại tiến trình"} variant="outline" disabled={busy} onPress={refresh} />}</> : null}
    {busy ? <View style={styles.card} accessibilityLiveRegion="polite">
      <ActivityIndicator color={tokens.color.primary} />
      <Text style={styles.typeCaption}>{en ? `Elapsed ${seconds}s` : `Đã chờ ${seconds} giây`}</Text>
      <Text style={styles.cardTitle}>{en ? "Incident handling progress" : "Tiến trình xử lý sự cố"}</Text>
      <Text style={styles.typeCaption}>{step <= 2 ? (en ? "1. Sent incident and affected schedule" : "1. Đã gửi sự cố và phần lịch bị ảnh hưởng") : (en ? "1. Sent your confirmed option" : "1. Đã gửi phương án bạn xác nhận")}</Text>
      <StatusRow label={step <= 2 ? (en ? "Finding adjustment options for selected stops…" : "Đang tìm phương án điều chỉnh cho phần lịch đã chọn…") : (en ? "Saving your confirmed option…" : "Đang lưu phương án đã xác nhận…")} variant="info" />
    </View> : null}
    {step === 1 ? <>
      <View style={styles.grid}>
        {incidentTypes.map((item) => {
          const active = type === item.id;
          const isOther = item.id === "other";
          return (
            <Pressable
              accessibilityLabel={item.label}
              accessibilityHint={item.caption}
              accessibilityRole="radio"
              accessibilityState={{ checked: active }}
              key={item.id}
              onPress={() => setType(item.id)}
              style={[styles.typeTile, isOther && styles.typeTileFull, active && styles.typeTileActive]}
              testID={"incident-type-" + item.id}
            >
              <View style={[styles.typeIcon, { backgroundColor: active ? tokens.color.white : item.tileBg }]}>
                <MaterialIcons color={item.iconColor} name={item.icon} size={22} />
              </View>
              <View style={styles.typeCopy}>
                <Text style={[styles.typeLabel, active && styles.typeLabelActive]}>{item.label}</Text>
                <Text style={[styles.typeCaption, active && styles.typeCaptionActive]}>{item.caption}</Text>
              </View>
            </Pressable>
          );
        })}
      </View>
      <AppButton
        disabled={!type || busy}
        icon={ArrowForwardMatIcon}
        label={en ? "Continue" : "Tiếp tục"}
        onPress={() => setStep(2)}
        testID="incident-next-scope"
      />
    </> : null}
    {step === 2 ? <>
      <SectionHeader spaced title={en ? "Select days to adjust" : "Chọn ngày điều chỉnh"} />
      <View style={styles.dayChipsRow}>
        {trip.itinerary.days.map((day) => {
          const selected = selectedDays.includes(day.day_number);
          return (
            <Pressable
              accessibilityRole="checkbox"
              accessibilityState={{ checked: selected, disabled: busy }}
              disabled={busy}
              key={day.day_number}
              onPress={() => {
                setSelectedDays((previous) => selected ? previous.filter((number) => number !== day.day_number) : [...previous, day.day_number]);
                if (selected) setAffected((previous) => previous.filter((id) => !day.slots.some((slot) => slot.slot_id === id)));
              }}
              style={[styles.dayChip, selected && styles.dayChipOn]}
              testID={`incident-day-${day.day_number}`}
            >
              {selected ? <MaterialIcons color={tokens.color.lagoonInk} name="check" size={15} /> : null}
              <Text style={[styles.dayChipText, selected && styles.dayChipTextOn]}>
                {en ? `Day ${day.day_number}` : `Ngày ${day.day_number}`}
              </Text>
            </Pressable>
          );
        })}
      </View>
      <SectionHeader spaced title={en ? "Affected activities" : "Hoạt động bị ảnh hưởng"} />
      {trip.itinerary.days.filter((day) => selectedDays.includes(day.day_number)).map((day) => <View key={day.day_number} style={styles.dayGroup}>
        {trip.itinerary!.days.length > 1 ? <MonoLabel>{en ? `Day ${String(day.day_number).padStart(2, "0")}` : `Ngày ${String(day.day_number).padStart(2, "0")}`}</MonoLabel> : null}
        {day.slots.map((slot) => {
          const done = (trip.completed_slot_ids ?? []).includes(slot.slot_id);
          const selected = affected.includes(slot.slot_id);
          const fallbackActivity = en ? "Activity" : "Hoạt động";
          return (
            <Pressable
              accessibilityLabel={slot.poi_name ?? fallbackActivity}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: selected, disabled: done || busy }}
              disabled={done || busy}
              key={slot.slot_id}
              onPress={() => setAffected((previous) => selected ? previous.filter((id) => id !== slot.slot_id) : [...previous, slot.slot_id])}
              style={[styles.slotOption, selected && styles.slotOptionOn, done && styles.slotOptionDone]}
              testID={"incident-slot-" + slot.slot_id}
            >
              <View style={styles.slotCopy}>
                <Text numberOfLines={1} style={styles.slotPlace}>
                  {`${slot.start_time.slice(0, 5)} · ${slot.poi_name ?? fallbackActivity}`}
                </Text>
                <Text style={styles.typeCaption}>
                  {done ? (en ? "Completed · protected" : "Đã xong · được bảo vệ") : (slot.is_outdoor ? (en ? "Outdoor" : "Ngoài trời") : (en ? "Indoor" : "Trong nhà"))}
                </Text>
              </View>
              {done ? (
                <MaterialIcons color={tokens.color.slateMuted} name="lock" size={20} />
              ) : (
                <View style={[styles.checkBox, selected && styles.checkBoxOn]}>
                  {selected ? <MaterialIcons color={tokens.color.white} name="check" size={16} /> : null}
                </View>
              )}
            </Pressable>
          );
        })}
      </View>)}
      <View style={styles.infoBanner}>
        <MaterialIcons color={tokens.color.roamBlue} name="shield" size={20} />
        <Text style={styles.infoBannerText}>
          {en ? "Completed activities and confirmed bookings are protected during adjustments." : "Hoạt động đã hoàn thành và đặt chỗ đã xác nhận được bảo vệ khi điều chỉnh."}
        </Text>
      </View>
      <AppButton disabled={!type || !affected.length || selectedDays.some((number) => !trip.itinerary!.days.find((day) => day.day_number === number)?.slots.some((slot) => affected.includes(slot.slot_id))) || busy || !!error || !api.reportIncident} icon={SearchMatIcon} label={en ? "Find adjustment options" : "Tìm phương án điều chỉnh"} onPress={() => void report()} testID="incident-next-options" />
      <Text style={styles.note}>{en ? "Select at least one activity for each day to adjust." : "Chọn ít nhất một hoạt động cho mỗi ngày cần điều chỉnh."}</Text>
      {busy && reportController.current ? <AppButton label={en ? "Cancel" : "Hủy"} onPress={() => reportController.current?.abort()} variant="outline" testID="incident-cancel" /> : null}
    </> : null}
    {step === 3 ? <>
      {!options.length ? <View style={styles.card} testID="incident-empty-options">
        <Text style={styles.headline}>0</Text>
        <Text style={styles.cardTitle}>{en ? "No alternative itineraries available" : "Hiện tại không có lịch trình nào"}</Text>
        <AppButton label={en ? "Back to incident report" : "Quay lại báo sự cố"} onPress={refresh} variant="outline" />
      </View> : null}
      {options.length === 1 ? <StatusRow label={en ? "Only 1 suitable option was found." : "Hiện chỉ tìm được 1 phương án phù hợp."} variant="info" /> : null}
      {options.length > 1 ? <StatusRow label={en ? `${options.length} suitable options available to compare.` : `Có ${options.length} phương án phù hợp để so sánh.`} variant="info" /> : null}
      {options.map((item, index) => <OptionCard original={trip.itinerary!} active={optionId === item.option_id} index={index} key={item.option_id} language={language} onPress={() => setOptionId(item.option_id)} option={item} />)}
      {options.length ? <AppButton disabled={!option || option.requires_booking_change || !option.validation.is_valid || !!error} icon={ArrowForwardMatIcon} label={en ? "Continue" : "Tiếp tục"} onPress={() => setStep(4)} testID="incident-next-confirm" /> : null}
      <AppButton label={en ? "Continue later" : "Tiếp tục sau"} onPress={onBack} variant="outline" />
    </> : null}
    {step === 4 && option ? <>
      <OptionCard original={trip.itinerary!} active index={options.indexOf(option)} language={language} option={option} />
      <StatusRow label={en ? "Your itinerary only changes once you confirm." : "Lịch trình chỉ thay đổi khi bạn xác nhận."} variant="info" />
      <AppButton disabled={busy || !!error || !decision?.decision_id || !api.chooseIncident} icon={CheckMatIcon} label={en ? "Confirm option" : "Xác nhận phương án"} onPress={() => void choose()} testID="incident-confirm" />
      <AppButton label={en ? "Previous step" : "Bước trước"} disabled={busy} onPress={() => setStep(3)} variant="outline" />
    </> : null}
    {step === 5 ? <View style={styles.done} testID="incident-done">
      <View style={styles.doneIconTile}>
        <MaterialIcons color={tokens.color.verifiedGreen} name="event-available" size={30} />
      </View>
      <Text style={styles.doneTitle}>{en ? "Itinerary updated" : "Đã cập nhật lịch trình"}</Text>
      <Text style={styles.doneText}>{en ? "Your chosen option has been saved on the server." : "Phương án đã được lưu trên máy chủ."}</Text>
      <View style={styles.doneTimelineCard}>
        <Text style={styles.doneTimelineOverline}>{en ? "Incident handling progress" : "Tiến trình xử lý sự cố"}</Text>
        {[
          en ? "Sent incident and affected schedule" : "Đã gửi sự cố và phần lịch bị ảnh hưởng",
          en ? "Sent your confirmed option" : "Đã gửi phương án bạn xác nhận",
          en ? "Saved updated itinerary" : "Đã lưu lịch trình mới"
        ].map((stepLabel) => (
          <View key={stepLabel} style={styles.doneStepRow}>
            <View style={styles.doneStepDot}><MaterialIcons color={tokens.color.white} name="check" size={14} /></View>
            <Text style={styles.doneStepLabel}>{stepLabel}</Text>
          </View>
        ))}
      </View>
      <View style={styles.doneActions}>
        <AppButton label={en ? "Back to itinerary" : "Quay lại lịch trình"} onPress={onBack} variant="primary" />
        <AppButton label={en ? "Re-optimize itinerary" : "Tối ưu lại lịch trình"} onPress={onReplan} variant="outline" />
      </View>
    </View> : null}
  </View>;
}

function OptionCard({ option, original, index, active, language, onPress }: { option: IncidentOption; original: IncidentOption["itinerary"]; index: number; active: boolean; language: UiLanguage; onPress?: () => void }) {
  const en = language === "en";
  const cost = option.cost_delta_vnd === null
    ? (en ? "Unverified" : "Chưa xác minh")
    : option.cost_delta_vnd.toLocaleString(en ? "en-US" : "vi-VN") + " ₫";
  const flatten = (itinerary: IncidentOption["itinerary"]) => itinerary.days.flatMap((day) => day.slots.map((slot) => ({ day: day.day_number, slot })));
  const before = flatten(original);
  const after = flatten(option.itinerary);
  const same = (a: typeof before[number], b: typeof before[number]) => a.day === b.day && (a.slot.poi_id ?? a.slot.poi_name) === (b.slot.poi_id ?? b.slot.poi_name) && a.slot.start_time === b.slot.start_time && a.slot.end_time === b.slot.end_time;
  const removed = before.filter((item) => !after.some((other) => same(item, other)));
  const added = after.filter((item) => !before.some((other) => same(item, other)));
  return <Pressable accessibilityRole="radio" accessibilityState={{ checked: active, disabled: !onPress }} disabled={!onPress} onPress={onPress} style={[styles.option, active && styles.optionActive]} testID={"incident-option-" + option.option_id}>
    <View style={styles.cardHead}>
      <Text style={styles.cardTitle}>{en ? `Option ${index + 1}` : `Phương án ${index + 1}`}</Text>
      {index === 0 ? <Badge label={en ? "Recommended" : "Đề xuất"} tone="sky" /> : null}
      {active ? <MaterialIcons color={tokens.color.lagoon} name="check-circle" size={20} /> : null}
    </View>
    {Object.entries(option.weather_status ?? {}).filter(([, status]) => status !== "available").map(([date]) => <Text key={date} style={styles.warning}>{en ? `Date ${date}: weather not verified.` : `Ngày ${date}: thời tiết chưa được xác minh.`}</Text>)}
    {option.itinerary.days.map((day) => <View key={day.day_number}>
      <Text style={styles.typeLabel}>{en ? `Day ${day.day_number}` : `Ngày ${day.day_number}`}</Text>
      {[...day.slots.map((slot) => ({ slot, removed: false })), ...removed.filter((item) => item.day === day.day_number).map(({ slot }) => ({ slot, removed: true }))].sort((a, b) => a.slot.start_time.localeCompare(b.slot.start_time)).map(({ slot, removed: isRemoved }) => {
        const isAdded = !isRemoved && added.some((item) => item.day === day.day_number && item.slot.slot_id === slot.slot_id);
        const name = slot.poi_name ?? (en ? "Activity" : "Hoạt động");
        return <View key={`${isRemoved ? "removed" : "current"}-${slot.slot_id}`} style={[styles.slotRow, isRemoved && styles.removedSlot]} accessibilityLabel={isRemoved ? (en ? `Removed: ${name}` : `Đã bỏ: ${name}`) : isAdded ? (en ? `Added: ${name}` : `Đã thêm: ${name}`) : undefined} accessible={isRemoved || isAdded}>
          {isRemoved ? (
            <MaterialIcons color={tokens.color.alertRed} name="remove-circle" size={18} />
          ) : isAdded ? (
            <MaterialIcons color={tokens.color.verifiedGreen} name="add-circle" size={18} />
          ) : (
            <Text style={styles.slotTime}>{slot.start_time.slice(0, 5)}</Text>
          )}
          <View style={styles.slotCopy}><Text style={[styles.slotPlace, isRemoved && styles.removedText, isAdded && styles.addedText]}>{isAdded ? "+ " : ""}{name} · {slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)}</Text>{!isRemoved ? <Text style={styles.typeCaption}>{en ? "Travel: " : "Di chuyển: "}{slot.travel_minutes_from_prev == null || slot.travel_status !== "verified" ? (en ? "Unverified" : "Chưa xác minh") : `${slot.travel_minutes_from_prev} ${en ? "min" : "phút"}`}</Text> : null}</View>
        </View>;
      })}
    </View>)}
    <Text style={styles.factValue}>{en ? "Cost difference: " : "Chênh lệch chi phí: "}{cost}</Text>
    {!option.requires_booking_change ? <Text style={styles.typeCaption}>{en ? "Confirmed bookings are protected." : "Đặt chỗ đã xác nhận được bảo vệ."}</Text> : null}
    {option.requires_booking_change || !option.validation.is_valid ? <View style={styles.factRow}><MaterialIcons color={tokens.color.cautionAmber} name="warning" size={16} /><Text style={styles.warning}>{option.requires_booking_change ? (en ? "Requires separate booking approval" : "Cần phê duyệt đặt chỗ riêng") : (en ? "Option failed validation" : "Phương án chưa đạt kiểm tra")}</Text></View> : null}
  </Pressable>;
}
