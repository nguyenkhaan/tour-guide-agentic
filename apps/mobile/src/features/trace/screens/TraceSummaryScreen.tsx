import { CircleCheck, CircleX, Info, TriangleAlert } from "lucide-react-native";
import { useEffect, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { TraceSummaryItem, TraceSummaryResponse, TripApi, TripResponse } from "../../../api/client/tourGuideApi";
import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import { EmptyState } from "../../../components/AsyncState";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { errorMessages, TraceEvent, TraceRunSummary, unknown } from "./TraceRunSummary";
import { styles } from "./TraceSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TraceSummary">;

const eventLabels: Record<TraceSummaryItem["event_type"], string> = {
  workflow_step: "Xử lý yêu cầu", model_call: "Phân tích bằng trợ lý", tool_call: "Tra cứu dữ liệu",
  skill_call: "Thực hiện tác vụ", validator_run: "Kiểm tra lịch trình", review_finding: "Đánh giá lịch trình",
  approval_decision: "Kiểm tra phê duyệt", checkpoint: "Lưu tiến trình", compaction: "Tóm tắt ngữ cảnh",
  guardrail: "Kiểm tra an toàn", error: "Gặp lỗi xử lý"
};

const nodeLabels: Record<string, string> = {
  draft_itinerary: "Soạn lịch trình", validate_draft: "Kiểm tra lịch trình", gather_facts: "Thu thập thông tin",
  persist_itinerary: "Lưu lịch trình", local_expert: "Đánh giá địa phương", budget_checker: "Kiểm tra ngân sách",
  safety_reviewer: "Kiểm tra an toàn", narration_retrieve: "Tìm nguồn thuyết minh",
  narration_generate: "Soạn thuyết minh", incident: "Xử lý sự cố", resume: "Tiếp tục xử lý"
};

function TraceTimeline({ api, tripId }: { api: TripApi; tripId: string }) {
  const [error, setError] = useState<ApiErrorKind>();
  const [summary, setSummary] = useState<TraceSummaryResponse>();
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
        const trip = await api.getTrip(tripId);
        if (!trip.destination_id) return;
        const data = await api.getTraceSummary({ trip_id: tripId, destination_id: trip.destination_id });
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

  return <>
          <Text style={styles.stepDetail}>Tổng chi phí (USD): {summary?.total_api_cost_usd ?? unknown}</Text>
          <Text style={styles.stepDetail}>Độ đầy đủ chi phí: {summary?.cost_status === "complete" ? "Đầy đủ" : summary?.cost_status === "incomplete" ? "Chưa đầy đủ" : "Chưa khả dụng"}</Text>
          {summary?.truncated ? <StatusRow label="Bản tóm tắt đã rút gọn; chưa hiển thị đầy đủ các bước." variant="muted" /> : null}
    {runs.length > 1 ? <ScrollView contentContainerStyle={styles.chips} horizontal showsHorizontalScrollIndicator={false}>
      {[null, ...runs].map((id, index) => <Pressable key={id ?? "all"} accessibilityRole="button" accessibilityState={{ selected: run === id }} onPress={() => setRun(id)} style={[styles.chip, run === id && styles.chipActive]}><Text style={[styles.chipText, run === id && styles.chipTextActive]}>{index === 0 ? "Tất cả" : `Lần xử lý ${index}`}</Text></Pressable>)}
    </ScrollView> : null}
    {status === "loading" ? <StatusRow label="Đang tải tiến trình" variant="info" /> : null}
    {status === "error" ? <><Text style={styles.stepTitle}>Chưa tải được tiến trình</Text>{error && errorMessages[error] ? <Text>{errorMessages[error]}</Text> : null}<StatusRow label="Không thể tải tiến trình" variant="danger" /><AppButton label="Thử lại" variant="outline" onPress={() => setRequest({ ...request })} /></> : null}
    {status === "ready" && visible.length === 0 ? <EmptyState title="Chưa có tiến trình" message="Chưa có tiến trình được ghi nhận" actionLabel="Thử lại" onRetry={() => setRequest({ ...request })} /> : null}
    {visible.length > 0 ? <View style={styles.timeline}>
      {visible.map((item, index) => {
        const failed = item.status === "error" || item.event_type === "error";
        const meta = failed ? { Icon: CircleX, color: tokens.color.danger, label: "Gặp lỗi" }
          : item.status === "success" ? { Icon: CircleCheck, color: tokens.color.success, label: "Hoàn tất" }
            : item.status === "unavailable" ? { Icon: TriangleAlert, color: tokens.color.warningText, label: "Không khả dụng" }
              : { Icon: Info, color: tokens.color.muted, label: "Đã ghi nhận" };
        return <View key={item.event_id} style={styles.step}>
          <View style={styles.rail}><View style={[styles.dot, { borderColor: meta.color }]}><meta.Icon color={meta.color} size={16} /></View>{index < visible.length - 1 ? <View style={styles.line} /> : null}</View>
          {item.summary ? <TraceEvent event={item.summary} /> : <View style={styles.stepCopy}>
            <Text style={styles.stepTitle}>{(item.node && Object.prototype.hasOwnProperty.call(nodeLabels, item.node) ? nodeLabels[item.node] : null) ?? eventLabels[item.event_type]}</Text>
            <Text style={styles.stepDetail}>{new Date(item.created_at).toLocaleString("vi-VN")}</Text>
            <View style={styles.stepMeta}><Text style={[styles.stepState, { color: meta.color }]}>{meta.label}</Text>{item.duration_ms !== null ? <Text style={styles.stepTime}>· {Math.round(item.duration_ms)} ms</Text> : null}</View>
          </View>}
        </View>;
      })}
    </View> : null}
    {next && status === "ready" ? <AppButton label="Tải thêm tiến trình" variant="outline" onPress={() => setRequest({ cursor: next })} /> : null}
  </>;
}

function TripTracePicker({ api, initialTripId }: { api: TripApi; initialTripId?: string }) {
  const [selected, setSelected] = useState(initialTripId);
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
    {!initialTripId ? <>
      <Text style={styles.stepTitle}>Chọn chuyến đi</Text>
      {trips.map((trip, index) => <AppButton key={trip.trip_id} label={(trip.title || `Chuyến đi ${index + 1}`) + (trip.start_date ? ` · ${trip.start_date}` : "")} variant={selected === trip.trip_id ? "primary" : "outline"} onPress={() => setSelected(trip.trip_id)} />)}
      {status === "loading" ? <StatusRow label="Đang tải chuyến đi" variant="info" /> : null}
      {status === "error" ? <><StatusRow label="Không thể tải chuyến đi" variant="danger" /><AppButton label="Thử lại" variant="outline" onPress={() => setRequest({ ...request })} /></> : null}
      {status === "ready" && trips.length === 0 ? <StatusRow label="Chưa có chuyến đi" variant="muted" /> : null}
      {next && status === "ready" ? <AppButton label="Tải thêm chuyến đi" variant="outline" onPress={() => setRequest({ cursor: next })} /> : null}
    </> : null}
    {selected ? <TraceTimeline key={selected} api={api} tripId={selected} /> : null}
  </>;
}

function PagedTraceSummaryScreen({ navigation, route }: Props) {
  const { tripApi, identity } = useAuth();
  return <AppScreen>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle="Các bước trợ lý đã thực hiện" title="Tiến trình xử lý" />
    <View style={styles.container} testID="trace-summary-screen">
      <StatusRow label="Thông tin riêng tư đã được ẩn" variant="muted" />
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
