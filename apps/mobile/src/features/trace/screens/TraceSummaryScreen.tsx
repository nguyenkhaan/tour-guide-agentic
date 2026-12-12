import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { Map } from "lucide-react-native";
import { useEffect, useState } from "react";
import { ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { TraceSummaryItem, TraceSummaryResponse, TripApi, TripResponse } from "../../../api/client/tourGuideApi";
import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import { EmptyState } from "../../../components/AsyncState";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ChoiceChip } from "../../../components/FormControls";
import { IconBadge } from "../../../components/IconBadge";
import { ListItem } from "../../../components/ListItem";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useUiLanguage, type UiLanguage } from "../../../config/uiLanguage";
import { useAuth } from "../../auth/AuthContext";
import { errorMessages, TraceEvent, TraceRunSummary, unknown } from "./TraceRunSummary";
import { styles } from "./TraceSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TraceSummary">;

const eventLabelsVi: Record<TraceSummaryItem["event_type"], string> = {
  workflow_step: "Xử lý yêu cầu", model_call: "Phân tích bằng trợ lý", tool_call: "Tra cứu dữ liệu",
  skill_call: "Thực hiện tác vụ", validator_run: "Kiểm tra lịch trình", review_finding: "Đánh giá lịch trình",
  approval_decision: "Kiểm tra phê duyệt", checkpoint: "Lưu tiến trình", compaction: "Tóm tắt ngữ cảnh",
  guardrail: "Kiểm tra an toàn", error: "Gặp lỗi xử lý"
};
const eventLabelsEn: Record<TraceSummaryItem["event_type"], string> = {
  workflow_step: "Request processing", model_call: "Assistant analysis", tool_call: "Data lookup",
  skill_call: "Task execution", validator_run: "Itinerary validation", review_finding: "Itinerary review",
  approval_decision: "Approval check", checkpoint: "Checkpoint saved", compaction: "Context summary",
  guardrail: "Safety check", error: "Processing error"
};

const nodeLabelsVi: Record<string, string> = {
  draft_itinerary: "Soạn lịch trình", validate_draft: "Kiểm tra lịch trình", gather_facts: "Thu thập thông tin",
  persist_itinerary: "Lưu lịch trình", local_expert: "Đánh giá địa phương", budget_checker: "Kiểm tra ngân sách",
  safety_reviewer: "Kiểm tra an toàn", narration_retrieve: "Tìm nguồn thuyết minh",
  narration_generate: "Soạn thuyết minh", incident: "Xử lý sự cố", resume: "Tiếp tục xử lý"
};
const nodeLabelsEn: Record<string, string> = {
  draft_itinerary: "Draft itinerary", validate_draft: "Validate itinerary", gather_facts: "Gather facts",
  persist_itinerary: "Save itinerary", local_expert: "Local review", budget_checker: "Budget check",
  safety_reviewer: "Safety check", narration_retrieve: "Retrieve narration sources",
  narration_generate: "Generate narration", incident: "Incident handling", resume: "Resume workflow"
};

type TimelineTone = { color: string; label: string; group: "done" | "check" | "error" };

function eventTone(item: TraceSummaryItem, language: UiLanguage = "vi"): TimelineTone {
  const en = language === "en";
  if (item.status === "error" || item.event_type === "error") return { color: tokens.color.alertRed, label: en ? "Error" : "Gặp lỗi", group: "error" };
  if (item.status === "success") return { color: tokens.color.verifiedGreen, label: en ? "Completed" : "Hoàn tất", group: "done" };
  if (item.status === "unavailable") return { color: tokens.color.cautionAmber, label: en ? "Unavailable" : "Không khả dụng", group: "check" };
  return { color: tokens.color.cautionAmber, label: en ? "Recorded" : "Đã ghi nhận", group: "check" };
}

/** `1,8S` like the mono timeline labels; `—` when the duration was not recorded. */
function durationLabel(ms: number | null | undefined, language: UiLanguage = "vi"): string {
  if (ms == null) return "—";
  if (ms < 1000) return `${Math.round(ms)}MS`;
  const secs = (ms / 1000).toFixed(1);
  return `${language === "en" ? secs : secs.replace(".", ",")}S`;
}

function TripRow({ trip, onPress, language = "vi" }: { trip: Pick<TripResponse, "trip_id" | "title" | "start_date">; onPress?: () => void; language?: UiLanguage }) {
  const en = language === "en";
  return <ListItem
    accessibilityLabel={trip.title || (en ? "Trip" : "Chuyến đi")}
    end={onPress ? "chevron" : undefined}
    leading={<IconBadge Icon={Map} tone="green" />}
    onPress={onPress}
    eyebrow={trip.start_date ? `${en ? "Trip" : "Chuyến đi"} · ${trip.start_date.split("-").reverse().join("/")}` : (en ? "Trip" : "Chuyến đi")}
    style={styles.tripRow}
    title={trip.title || (en ? "Untitled trip" : "Chuyến đi chưa đặt tên")}
  />;
}

function TraceTimeline({ api, tripId, onChangeTrip }: { api: TripApi; tripId: string; onChangeTrip?: () => void }) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const eventLabels = en ? eventLabelsEn : eventLabelsVi;
  const nodeLabels = en ? nodeLabelsEn : nodeLabelsVi;
  const [error, setError] = useState<ApiErrorKind>();
  const [summary, setSummary] = useState<TraceSummaryResponse>();
  const [trip, setTrip] = useState<TripResponse>();
  const [items, setItems] = useState<TraceSummaryItem[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [request, setRequest] = useState<{ cursor?: string }>({});
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [run, setRun] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const loadCost = async () => {
      if (!api.getTraceSummary || !api.getTrip) return;
      try {
        const loaded = await api.getTrip(tripId);
        if (active) setTrip(loaded);
        if (!loaded.destination_id) return;
        const data = await api.getTraceSummary({ trip_id: tripId, destination_id: loaded.destination_id });
        if (active) setSummary(data);
      } catch {
        // Cost is optional; a failed summary request must not hide the timeline.
      }
    };
    void loadCost();
    return () => { active = false; };
  }, [api, tripId]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setStatus("loading");
      try {
        if (!api.listTripTraces) throw new Error("unavailable");
        const page = await api.listTripTraces(tripId, { limit: 30, cursor: request.cursor });
        if (!active) return;
        setItems((previous) => request.cursor ? [...previous, ...page.items] : page.items);
        setNext(page.next_cursor ?? null);
        setStatus("ready");
      } catch (cause) {
        if (active) { setError(asApiClientError(cause).kind); setStatus("error"); }
      }
    };
    void load();
    return () => { active = false; };
  }, [api, tripId, request]);

  const runs = [...new Set(items.flatMap((item) => item.run_id ? [item.run_id] : []))];
  const visible = run ? items.filter((item) => item.run_id === run) : items;
  const counts = { done: 0, check: 0, error: 0 };
  visible.forEach((item) => { counts[eventTone(item, language).group] += 1; });

  return <>
    {trip ? <TripRow language={language} onPress={onChangeTrip} trip={trip} /> : null}
    <View style={styles.alert}><MaterialIcons color={tokens.color.slateMuted} name="visibility-off" size={20} /><Text style={styles.alertText}>{en ? "Only redacted summaries are shown; private data is hidden." : "Chỉ hiển thị bản tóm tắt đã che dữ liệu riêng tư."}</Text></View>
    {summary ? <Text style={styles.cost}>{en ? "Total cost (USD): " : "Tổng chi phí (USD): "}{summary.total_api_cost_usd ?? (en ? "Unverified" : unknown)} · {summary.cost_status === "complete" ? (en ? "Complete" : "Đầy đủ") : summary.cost_status === "incomplete" ? (en ? "Incomplete" : "Chưa đầy đủ") : (en ? "Unavailable" : "Chưa khả dụng")}</Text> : null}
    {summary?.truncated ? <StatusRow label={en ? "Summary is truncated; not all steps are shown." : "Bản tóm tắt đã rút gọn; chưa hiển thị đầy đủ các bước."} variant="muted" /> : null}
    {visible.length > 0 ? <View style={styles.stats}>
      <Stat color={tokens.color.verifiedGreen} label={en ? "Completed" : "Hoàn tất"} value={counts.done} />
      <Stat color={tokens.color.cautionAmber} label={en ? "Needs check" : "Cần kiểm tra"} value={counts.check} />
      <Stat color={tokens.color.alertRed} label={en ? "Errors" : "Gặp lỗi"} value={counts.error} />
    </View> : null}
    {runs.length > 1 ? <ScrollView contentContainerStyle={styles.chips} horizontal showsHorizontalScrollIndicator={false} style={styles.chipScroll}>
      {[null, ...runs].map((id, index) => <ChoiceChip key={id ?? "all"} label={index === 0 ? (en ? "All" : "Tất cả") : (en ? `Run ${index}` : `Lần xử lý ${index}`)} onPress={() => setRun(id)} selected={run === id} />)}
    </ScrollView> : null}
    {status === "loading" ? <StatusRow label={en ? "Loading activity trace" : "Đang tải tiến trình"} variant="info" /> : null}
    {status === "error" ? <><Text style={styles.stepTitle}>{en ? "Could not load trace" : "Chưa tải được tiến trình"}</Text>{error && errorMessages[error] ? <Text style={styles.stepDetail}>{errorMessages[error]}</Text> : null}<StatusRow label={en ? "Unable to load activity trace" : "Không thể tải tiến trình"} variant="danger" /><AppButton label={en ? "Retry" : "Thử lại"} variant="outline" onPress={() => setRequest({ ...request })} /></> : null}
    {status === "ready" && visible.length === 0 ? <EmptyState title={en ? "No activity yet" : "Chưa có tiến trình"} message={en ? "No trace events have been recorded yet" : "Chưa có tiến trình được ghi nhận"} actionLabel={en ? "Retry" : "Thử lại"} onRetry={() => setRequest({ ...request })} /> : null}
    {visible.length > 0 ? <View style={styles.timeline}>
      <View style={styles.dash} />
      {visible.map((item) => {
        const tone = eventTone(item, language);
        return <View key={item.event_id}>
          <View style={styles.tlh}>
            <View style={[styles.dot, tone.group === "done" ? styles.dotDone : tone.group === "error" ? styles.dotError : styles.dotWarn]}>
              <MaterialIcons
                color={tone.color}
                name={tone.group === "done" ? "check" : tone.group === "error" ? "close" : "priority-high"}
                size={14}
              />
            </View>
            <MonoLabel color={tokens.color.slateMuted}>{durationLabel(item.duration_ms, language)}</MonoLabel>
            <View style={styles.tlhLine} />
          </View>
          <View style={styles.step}>
            {item.summary ? <TraceEvent event={item.summary} /> : <>
              <Text style={styles.stepTitle}>{(item.node && Object.prototype.hasOwnProperty.call(nodeLabels, item.node) ? nodeLabels[item.node] : null) ?? eventLabels[item.event_type]}</Text>
              <Text style={styles.stepDetail}><Text style={{ color: tone.color }}>{tone.label}</Text> · {new Date(item.created_at).toLocaleString(en ? "en-US" : "vi-VN")}</Text>
            </>}
          </View>
        </View>;
      })}
    </View> : null}
    {next && status === "ready" ? <AppButton label={en ? "Load more" : "Tải thêm tiến trình"} variant="outline" onPress={() => setRequest({ cursor: next })} /> : null}
  </>;
}

function Stat({ color, label, value }: { color: string; label: string; value: number }) {
  return <View style={styles.stat}>
    <Text style={[styles.statValue, { color }]}>{String(value).padStart(2, "0")}</Text>
    <Text style={styles.statLabel}>{label}</Text>
  </View>;
}

function TripTracePicker({ api, initialTripId }: { api: TripApi; initialTripId?: string }) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const [selected, setSelected] = useState(initialTripId);
  const [picking, setPicking] = useState(!initialTripId);
  const [trips, setTrips] = useState<TripResponse[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [request, setRequest] = useState<{ cursor?: string }>({});
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    if (initialTripId) return;
    let active = true;
    const load = async () => {
      setStatus("loading");
      try {
        if (!api.listTrips) throw new Error("unavailable");
        const page = await api.listTrips({ limit: 20, cursor: request.cursor });
        if (!active) return;
        setTrips((previous) => request.cursor ? [...previous, ...page.items] : page.items);
        setNext(page.next_cursor ?? null);
        setStatus("ready");
      } catch {
        if (active) setStatus("error");
      }
    };
    void load();
    return () => { active = false; };
  }, [api, initialTripId, request]);

  return <>
    {!initialTripId && picking ? <View style={styles.picker}>
      <MonoLabel>{en ? "Select a trip" : "Chọn chuyến đi"}</MonoLabel>
      {trips.map((trip) => <TripRow key={trip.trip_id} language={language} onPress={() => { setSelected(trip.trip_id); setPicking(false); }} trip={trip} />)}
      {status === "loading" ? <StatusRow label={en ? "Loading trips" : "Đang tải chuyến đi"} variant="info" /> : null}
      {status === "error" ? <><StatusRow label={en ? "Could not load trips" : "Không thể tải chuyến đi"} variant="danger" /><AppButton label={en ? "Retry" : "Thử lại"} variant="outline" onPress={() => setRequest({ ...request })} /></> : null}
      {status === "ready" && trips.length === 0 ? <StatusRow label={en ? "No trips yet" : "Chưa có chuyến đi"} variant="muted" /> : null}
      {next && status === "ready" ? <AppButton label={en ? "Load more trips" : "Tải thêm chuyến đi"} variant="outline" onPress={() => setRequest({ cursor: next })} /> : null}
    </View> : null}
    {selected && !picking ? <TraceTimeline key={selected} api={api} onChangeTrip={initialTripId ? undefined : () => setPicking(true)} tripId={selected} /> : null}
  </>;
}

function PagedTraceSummaryScreen({ navigation, route }: Props) {
  const { tripApi, identity } = useAuth();
  const { language } = useUiLanguage();
  const en = language === "en";
  return <AppScreen footer={<BottomNavigator activeTab="profile" onSelect={(tab) => navigateFooterTab(navigation, tab, "profile")} />}>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle={en ? "Steps taken by the assistant" : "Các bước trợ lý đã làm"} title={en ? "System transparency" : "Minh bạch hệ thống"} />
    <View testID="trace-summary-screen">
      <TripTracePicker key={`${identity?.email ?? "anonymous"}:${route.params?.tripId ?? "picker"}`} api={tripApi} initialTripId={route.params?.tripId} />
    </View>
  </AppScreen>;
}

export function TraceSummaryScreen(props: Props) {
  const auth = useAuth();
  const api = auth.tripApi ?? auth.api;
  if (props.route.params?.runId || !api?.listTripTraces) return <TraceRunSummary {...props} />;
  return <PagedTraceSummaryScreen {...props} />;
}
