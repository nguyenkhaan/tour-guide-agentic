import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useEffect, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { TraceSummaryItem, TraceSummaryResponse, TripApi, TripResponse } from "../../../api/client/tourGuideApi";
import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import { EmptyState } from "../../../components/AsyncState";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ChoiceChip } from "../../../components/FormControls";
import { Badge } from "../../../components/Badge";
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
import { SkeletonList } from "../../../components/Skeleton";
import { FeatureTraceBrowser } from "./FeatureTraceBrowser";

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

/** Recorded duration as `15 ms` / `1,8 giây` / `1 phút 5 giây`; null when nothing was recorded. */
function durationLabel(ms: number | null | undefined, language: UiLanguage = "vi"): string | null {
  if (ms == null) return null;
  const en = language === "en";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60_000) {
    const secs = (ms / 1000).toFixed(1).replace(/\.0$/, "");
    return `${en ? secs : secs.replace(".", ",")} ${en ? "s" : "giây"}`;
  }
  const total = Math.round(ms / 1000);
  return en ? `${Math.floor(total / 60)} min ${total % 60} s` : `${Math.floor(total / 60)} phút ${total % 60} giây`;
}

const itineraryNodes = new Set(["draft_itinerary", "validate_draft", "gather_facts", "persist_itinerary", "local_expert", "budget_checker", "safety_reviewer"]);

/** Card title for one run, derived from the workflow nodes it recorded. */
function runTitle(items: TraceSummaryItem[], language: UiLanguage): string {
  const en = language === "en";
  const nodes = items.map((item) => item.node ?? "");
  if (nodes.some((node) => itineraryNodes.has(node))) return en ? "Itinerary planning" : "Lập lịch trình";
  if (nodes.some((node) => node.startsWith("narration_"))) return en ? "Narration" : "Thuyết minh";
  if (nodes.some((node) => node === "incident" || node === "resume")) return en ? "Incident recovery" : "Xử lý sự cố";
  return en ? "Assistant run" : "Lượt xử lý";
}

function shortTime(iso: string, language: UiLanguage): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (value: number) => String(value).padStart(2, "0");
  return language === "en"
    ? `${pad(date.getMonth() + 1)}/${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
    : `${pad(date.getDate())}/${pad(date.getMonth() + 1)} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function TripRow({ trip, onPress, onChange, language = "vi" }: { trip: Pick<TripResponse, "trip_id" | "title" | "start_date">; onPress?: () => void; onChange?: () => void; language?: UiLanguage }) {
  const en = language === "en";
  const title = trip.title || (en ? "Untitled trip" : "Chuyến đi chưa đặt tên");
  const overline = trip.start_date ? `${en ? "Trip" : "Chuyến đi"} · ${trip.start_date.split("-").reverse().join("/")}` : (en ? "Trip" : "Chuyến đi");
  const body = <>
    <View style={styles.tripIcon}><MaterialIcons color={tokens.color.roamBlue} name="luggage" size={22} /></View>
    <View style={styles.tripCopy}>
      <Text style={styles.overline}>{overline.toUpperCase()}</Text>
      <Text numberOfLines={1} style={styles.tripTitle}>{title}</Text>
    </View>
  </>;
  if (onPress) {
    return <Pressable accessibilityLabel={title} accessibilityRole="button" onPress={onPress} style={styles.tripRow}>
      {body}
      <MaterialIcons color={tokens.color.slateMuted} name="chevron-right" size={22} />
    </Pressable>;
  }
  return <View style={styles.tripRow}>
    {body}
    {onChange ? <Pressable accessibilityLabel={en ? "Change trip" : "Đổi chuyến đi"} accessibilityRole="button" hitSlop={8} onPress={onChange} style={styles.tripChange}>
      <Text style={styles.link}>{en ? "Change" : "Đổi"}</Text>
    </Pressable> : null}
  </View>;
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
  // One card per run (`.card` in TRC-01); events without a run share a single card.
  const groups: Array<{ id: string | null; events: TraceSummaryItem[] }> = [];
  for (const item of visible) {
    const existing = groups.find((group) => group.id === item.run_id);
    if (existing) existing.events.push(item);
    else groups.push({ id: item.run_id, events: [item] });
  }

  return <>
    {trip ? <TripRow language={language} onChange={onChangeTrip} trip={trip} /> : null}
    {runs.length > 1 ? <ScrollView contentContainerStyle={styles.chips} horizontal showsHorizontalScrollIndicator={false} style={styles.chipScroll}>
      {[null, ...runs].map((id, index) => <ChoiceChip key={id ?? "all"} label={index === 0 ? (en ? "All" : "Tất cả") : (en ? `Run ${index}` : `Lần xử lý ${index}`)} onPress={() => setRun(id)} selected={run === id} />)}
    </ScrollView> : null}
    {summary ? <Text style={styles.cost}>{en ? "Total cost (USD): " : "Tổng chi phí (USD): "}{summary.total_api_cost_usd ?? (en ? "Unverified" : unknown)} · {summary.cost_status === "complete" ? (en ? "Complete" : "Đầy đủ") : summary.cost_status === "incomplete" ? (en ? "Incomplete" : "Chưa đầy đủ") : (en ? "Unavailable" : "Chưa khả dụng")}</Text> : null}
    {summary?.truncated ? <StatusRow label={en ? "Summary is truncated; not all steps are shown." : "Bản tóm tắt đã rút gọn; chưa hiển thị đầy đủ các bước."} variant="muted" /> : null}
    {status === "loading" ? <SkeletonList count={2} label={en ? "Loading activity trace" : "Đang tải tiến trình"} variant="text" /> : null}
    {status === "error" ? <><Text style={styles.stepTitle}>{en ? "Could not load trace" : "Chưa tải được tiến trình"}</Text>{error && errorMessages[error] ? <Text style={styles.stepDetail}>{errorMessages[error]}</Text> : null}<StatusRow label={en ? "Unable to load activity trace" : "Không thể tải tiến trình"} variant="danger" /><AppButton label={en ? "Retry" : "Thử lại"} variant="outline" onPress={() => setRequest({ ...request })} /></> : null}
    {status === "ready" && visible.length === 0 ? <EmptyState title={en ? "No activity yet" : "Chưa có tiến trình"} message={en ? "No trace events have been recorded yet" : "Chưa có tiến trình được ghi nhận"} actionLabel={en ? "Retry" : "Thử lại"} onRetry={() => setRequest({ ...request })} /> : null}
    {groups.map((group) => {
      const tones = group.events.map((item) => eventTone(item, language));
      const badge = tones.some((tone) => tone.group === "error")
        ? { label: en ? "Error" : "Gặp lỗi", tone: "red" as const }
        : tones.some((tone) => tone.group === "check")
          ? { label: en ? "Needs check" : "Cần kiểm tra", tone: "clay" as const }
          : { label: en ? "Completed" : "Hoàn tất", tone: "green" as const };
      const durations = group.events.flatMap((item) => item.duration_ms == null ? [] : [item.duration_ms]);
      const totalDuration = durations.length ? durationLabel(durations.reduce((sum, value) => sum + value, 0), language) : null;
      // Cost is only known per run when the summary was scoped to this run.
      const runCost = group.id && summary?.run_id === group.id && summary.total_api_cost_usd != null ? `${summary.total_api_cost_usd} USD` : null;
      const startedAt = group.events.reduce((first, item) => item.created_at < first ? item.created_at : first, group.events[0].created_at);
      const unverified = en ? "Unverified" : "Chưa xác minh";
      return <View key={group.id ?? "no-run"} style={styles.runCard}>
        <View style={styles.runHead}>
          <View style={styles.runCopy}>
            <Text style={styles.runTitle}>{runTitle(group.events, language)}</Text>
            <Text style={styles.runMeta}>{`${group.id ? `run ${group.id.slice(0, 4)}…` : (en ? "no run" : "không có run")} · ${shortTime(startedAt, language)}`}</Text>
          </View>
          <Badge label={badge.label} tone={badge.tone} />
        </View>
        <View style={styles.infoTiles}>
          <InfoTile label={en ? "Steps" : "Bước"} value={String(group.events.length)} />
          <InfoTile label={en ? "Duration" : "Thời gian"} value={totalDuration ?? unverified} />
          <InfoTile label={en ? "Cost" : "Chi phí"} value={runCost ?? unverified} />
        </View>
        <View style={styles.timeline}>
          {group.events.map((item, index) => {
            const tone = tones[index];
            const last = index === group.events.length - 1;
            const duration = durationLabel(item.duration_ms, language);
            return <View key={item.event_id} style={styles.tlItem}>
              <View style={styles.tlRail}>
                <View style={[styles.dot, tone.group === "done" ? styles.dotDone : tone.group === "error" ? styles.dotError : styles.dotWarn]}>
                  <MaterialIcons color={tone.color} name={tone.group === "done" ? "check" : tone.group === "error" ? "close" : "priority-high"} size={15} />
                </View>
                {!last ? <View style={styles.tlLine} /> : null}
              </View>
              <View style={[styles.step, !last && styles.stepSpaced]}>
                {item.summary ? <TraceEvent event={item.summary} /> : <>
                  <Text style={styles.stepTitle}>{(item.node && Object.prototype.hasOwnProperty.call(nodeLabels, item.node) ? nodeLabels[item.node] : null) ?? eventLabels[item.event_type]}</Text>
                  <Text style={styles.stepDetail}><Text style={{ color: tone.color }}>{tone.label}</Text>{duration ? ` · ${duration}` : ""}</Text>
                </>}
              </View>
            </View>;
          })}
        </View>
      </View>;
    })}
    {next && status === "ready" ? <AppButton label={en ? "Load more" : "Tải thêm tiến trình"} variant="outline" onPress={() => setRequest({ cursor: next })} /> : null}
    <View style={styles.alert}><MaterialIcons color={tokens.color.slateMuted} name="visibility-off" size={20} /><Text style={styles.alertText}>{en ? "Only redacted summaries are shown; private data is hidden." : "Chỉ hiển thị bản tóm tắt đã che dữ liệu riêng tư."}</Text></View>
  </>;
}

function InfoTile({ label, value }: { label: string; value: string }) {
  return <View style={styles.infoTile}>
    <Text style={styles.overline}>{label.toUpperCase()}</Text>
    <Text numberOfLines={1} style={styles.infoValue}>{value}</Text>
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
      {status === "loading" ? <SkeletonList count={3} label={en ? "Loading trips" : "Đang tải chuyến đi"} /> : null}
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
    <ScreenHeader onBack={() => navigation.goBack()} title={en ? "Activity trace" : "Tiến trình xử lý"} variant="centered" />
    <View testID="trace-summary-screen">
      <TripTracePicker key={`${identity?.email ?? "anonymous"}:${route.params?.tripId ?? "picker"}`} api={tripApi} initialTripId={route.params?.tripId} />
    </View>
  </AppScreen>;
}

export function TraceSummaryScreen(props: Props) {
  const auth = useAuth();
  const api = auth.tripApi ?? auth.api;
  if (props.route.params?.runId) return <TraceRunSummary {...props} />;
  if (!props.route.params?.tripId && api?.listFeatureTraceRuns) return <FeatureTraceBrowser {...props} api={api} />;
  if (!api?.listTripTraces) return <TraceRunSummary {...props} />;
  return <PagedTraceSummaryScreen {...props} />;
}
