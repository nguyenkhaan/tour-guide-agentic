import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError, asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { TraceRunDetail, TraceSummaryEvent, TraceSummaryResponse } from "../../../api/client/tourGuideApi";
import { AppScreen } from "../../../components/AppScreen";
import { Badge } from "../../../components/Badge";
import { EmptyState, RetryState } from "../../../components/AsyncState";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import { useAuth } from "../../auth/AuthContext";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { featureLabels } from "./FeatureTraceBrowser";
import { styles } from "./TraceSummaryScreen.styles";
import { SkeletonList } from "../../../components/Skeleton";

type Props = NativeStackScreenProps<RootStackParamList, "TraceSummary">;
type Result = { selection: string; data?: TraceSummaryResponse | TraceRunDetail; error?: ApiErrorKind; missing?: boolean };
export const unknown = "Chưa có dữ liệu";
const eventLabels: Record<TraceSummaryEvent["event_type"], string> = {
  workflow_step: "Bước xử lý", model_call: "Gọi mô hình", tool_call: "Gọi công cụ",
  skill_call: "Kỹ năng lập kế hoạch", validator_run: "Kiểm tra lịch trình",
  review_finding: "Kết quả đánh giá", approval_decision: "Xác nhận thao tác",
  checkpoint: "Lưu tiến trình", compaction: "Rút gọn ngữ cảnh", guardrail: "Kiểm tra an toàn", error: "Lỗi xử lý"
};
const statusLabels: Record<TraceSummaryEvent["status"], string> = {
  success: "Hoàn tất", error: "Có lỗi", unavailable: "Chưa khả dụng", unknown: "Chưa xác định"
};
const errorLabels: Record<NonNullable<TraceSummaryEvent["code"]>, string> = {
  timeout: "Hết thời gian chờ", unavailable: "Dịch vụ chưa khả dụng", not_found: "Không tìm thấy dữ liệu",
  invalid_data: "Dữ liệu chưa hợp lệ", permission_denied: "Không có quyền thực hiện",
  conflict: "Dữ liệu đã thay đổi", approval_required: "Cần xác nhận"
};
const dataLabels: Record<NonNullable<TraceSummaryEvent["data_status"]>, string> = {
  available: "Có dữ liệu", unavailable: "Chưa khả dụng", verified: "Đã xác minh", unverified: "Chưa xác minh",
  anomalous: "Cần kiểm tra", cached: "Bộ nhớ đệm", fresh: "Mới cập nhật", unknown: "Chưa xác định",
  summary_stored: "Đã lưu bản tóm tắt", summary_from_checkpoint: "Tóm tắt từ tiến trình đã lưu"
};
const sourceLabels = { provider: "Nhà cung cấp", estimated: "Ước tính", unavailable: "Chưa khả dụng" };
const decisionLabels: Record<string, string> = {
  approve: "Đồng ý", request_changes: "Cần điều chỉnh", approved: "Đã chấp thuận",
  rejected: "Đã từ chối", denied: "Đã từ chối", allowed: "Được phép",
  plan: "Tiếp tục lập kế hoạch", ask_user: "Cần bổ sung thông tin", unsupported: "Chưa hỗ trợ"
};
const approvalLabels: Record<string, string> = {
  confirm: "Xác nhận đặt chỗ", cancel: "Hủy đặt chỗ",
  confirmed: "Đã xác nhận đặt chỗ", cancelled: "Đã hủy đặt chỗ"
};
const nameLabels: Record<string, string> = {
  planner: "Lập kế hoạch", load_skill: "Đọc hướng dẫn lập lịch", gather_facts: "Thu thập dữ kiện",
  draft_itinerary: "Soạn lịch trình", enrich_slots: "Bổ sung chi tiết hoạt động", validate_draft: "Kiểm tra lịch trình",
  local_expert: "Chuyên gia địa phương", budget_checker: "Kiểm tra ngân sách", safety_reviewer: "Đánh giá an toàn",
  validate: "Kiểm tra lịch trình", review: "Đánh giá lịch trình", revise: "Điều chỉnh lịch trình", finish: "Hoàn thành",
  extract_profile: "Đọc nhu cầu chuyến đi", route_profile: "Chọn bước tiếp theo", assemble: "Tổng hợp đánh giá",
  compaction: "Rút gọn ngữ cảnh", trip_companion_compact: "Rút gọn hội thoại", trip_companion_agent: "Trợ lý chuyến đi",
  trip_companion_tool: "Tra cứu cho chuyến đi", trip_assistant_generate: "Soạn câu trả lời",
  assistant_chat_respond: "Soạn câu trả lời của trợ lý",
  assistant_chat_tools: "Gọi công cụ của trợ lý",
  narration_retrieve: "Tra cứu nguồn thuyết minh", narration_generate: "Soạn thuyết minh", narration_check: "Kiểm tra trích dẫn",
  weather: "Tra cứu thời tiết", get_weather_forecast: "Tra cứu thời tiết", get_travel_time: "Tính thời gian di chuyển",
  search_poi: "Tìm địa điểm", get_poi: "Xem thông tin địa điểm", get_opening_hours: "Tra cứu giờ mở cửa",
  check_restricted_area: "Kiểm tra khu vực hạn chế", get_user_preferences: "Đọc sở thích",
  get_trip_context: "Đọc thông tin chuyến đi", validate_itinerary_candidate: "Kiểm tra lịch trình đề xuất",
  memory_read: "Đọc bộ nhớ sở thích", memory_write: "Lưu bộ nhớ sở thích", opening_hours: "Giờ mở cửa",
  approval: "Xác nhận thao tác đặt chỗ", booking: "Đặt chỗ mô phỏng"
};
export const errorMessages: Partial<Record<ApiErrorKind, string>> = {
  unauthorized: "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
  validation_error: "Thông tin chuyến đi hoặc lần chạy chưa hợp lệ.",
  conflict: "Tiến trình đã thay đổi. Vui lòng thử lại."
};

export function TraceEvent({ event }: { event: TraceSummaryEvent }) {
  return <View style={styles.stepCopy} testID={`trace-event-${event.event_id}`}>
    <Text accessibilityRole="header" style={styles.stepTitle}>{eventLabels[event.event_type]}</Text>
    <Text style={styles.stepNode}>Bước: {nameLabels[event.node] ?? event.node}</Text>
    <View style={styles.eventFacts}>
      <Text style={styles.stepDetail}>Trạng thái: {statusLabels[event.status]}</Text>
      <Text style={styles.stepDetail}>Thời điểm: {new Date(event.timestamp).toLocaleString("vi-VN")}</Text>
      <Text style={styles.stepDetail}>Thời gian xử lý: {event.duration_ms == null ? unknown : `${event.duration_ms} ms`}</Text>
    </View>
    <View style={styles.eventMore}>
    {event.tool_name && event.event_type === "tool_call" ? <Text style={styles.stepDetail}>Công cụ: {nameLabels[event.tool_name] ?? event.tool_name}</Text> : null}
    {event.event_type === "review_finding" ? <>
      <Text style={styles.stepDetail}>Người đánh giá: {nameLabels[event.node] ?? event.node}</Text>
      <Text style={styles.stepDetail}>Vòng đánh giá: {event.round ?? unknown}</Text>
      {event.rule ? <Text style={styles.stepDetail}>Quy tắc kiểm tra: {nameLabels[event.rule] ?? event.rule}</Text> : null}
    </> : null}
    {event.decision || event.event_type === "review_finding" ? <Text style={styles.stepDetail}>Kết luận: {event.decision ? decisionLabels[event.decision] ?? "Chưa xác định" : "Chưa xác định"}</Text> : null}
    {event.event_type === "approval_decision" && event.action ? <Text style={styles.stepDetail}>Đặt chỗ mô phỏng: {approvalLabels[event.action] ?? "Chưa xác định"}</Text> : null}
    {event.code ? <Text style={styles.stepDetail}>Lỗi: {errorLabels[event.code]}</Text> : null}
    {event.attempt != null || event.retry_count != null ? <Text style={styles.stepDetail}>Lần thực hiện: {event.attempt ?? unknown} · Số lần thử lại: {event.retry_count ?? unknown}</Text> : null}
    {event.event_type === "tool_call" || event.event_type === "compaction" ? <>
    <Text style={styles.stepDetail}>Phương án dự phòng: {event.fallback_used == null ? unknown : event.fallback_used ? "Có" : "Không"}</Text>
    <Text style={styles.stepDetail}>Dữ liệu: {event.data_status ? dataLabels[event.data_status] : "Chưa xác định"}</Text>
    {event.cache_at ? <Text style={styles.stepDetail}>Lưu đệm lúc: {new Date(event.cache_at).toLocaleString("vi-VN")}</Text> : null}
    </> : null}
    {event.event_type === "model_call" ? <>
    <Text style={styles.stepDetail}>Token đầu vào: {event.input_tokens ?? unknown}</Text>
    <Text style={styles.stepDetail}>Token từ bộ nhớ đệm: {event.cached_input_tokens ?? unknown}</Text>
    <Text style={styles.stepDetail}>Token đầu ra: {event.output_tokens ?? unknown}</Text>
    <Text style={styles.stepDetail}>Nguồn token: {event.token_source ? sourceLabels[event.token_source] : unknown}</Text>
    <Text style={styles.stepDetail}>Chi phí (USD): {event.api_cost_usd ?? unknown}</Text>
    <Text style={styles.stepDetail}>Nguồn chi phí: {event.cost_status ? sourceLabels[event.cost_status] : unknown}</Text>
    </> : null}
    </View>
  </View>;
}

export function TraceRunSummary({ navigation, route }: Props) {
  const auth = useAuth();
  const api = auth.tripApi ?? auth.api;
  const { tripId, destinationId, runId } = route.params ?? {};
  const selection = JSON.stringify([tripId, destinationId, runId]);
  const [result, setResult] = useState<Result>();
  const [retry, setRetry] = useState(0);
  const missing = (!tripId && !runId) || (!!runId && !tripId && !destinationId && !api.getFeatureTraceRun);

  useEffect(() => {
    if (missing) return;
    let active = true;
    setResult(undefined);
    void (async () => {
      try {
        if (runId && api.getFeatureTraceRun) {
          const data = await api.getFeatureTraceRun(runId);
          if (active) setResult({ selection, data });
          return;
        }
        const destination = destinationId ?? (tripId && api.getTrip ? (await api.getTrip(tripId)).destination_id : undefined);
        if (!active) return;
        if (!destination) {
          setResult({ selection, missing: true });
          return;
        }
        if (!api.getTraceSummary) throw new ApiClientError("unavailable", "Trace summary unavailable");
        const data = await api.getTraceSummary({ destination_id: destination, ...(tripId ? { trip_id: tripId } : {}), ...(runId ? { run_id: runId } : {}) });
        if (active) setResult({ selection, data });
      } catch (error) {
        if (active) setResult({ selection, error: asApiClientError(error).kind });
      }
    })();
    return () => { active = false; };
  }, [api, tripId, destinationId, runId, selection, missing, retry]);

  const current = result?.selection === selection ? result : undefined;
  const data = current?.data;
  const featureName = data?.feature ? featureLabels[data.feature]?.vi : undefined;
  const statuses = data?.items.map((event) => event.status) ?? [];
  const overallStatus = statuses.includes("error") ? "error" : statuses.includes("unavailable") ? "unavailable" : statuses.length && statuses.every((status) => status === "success") ? "success" : "unknown";
  const statusTone = overallStatus === "error" ? "red" : overallStatus === "success" ? "green" : "clay";
  const statusLabel = overallStatus === "error" ? "Gặp lỗi" : overallStatus === "success" ? "Hoàn tất" : overallStatus === "unavailable" ? "Chưa khả dụng" : "Đã ghi nhận";
  const durations = data?.items.map((event) => event.duration_ms).filter((duration): duration is number => duration != null) ?? [];
  const duration = data && durations.length === data.items.length ? `${Math.round(durations.reduce((sum, value) => sum + value, 0))} ms` : unknown;
  return <AppScreen>
    <ScreenHeader onBack={() => navigation.goBack()} backLabel="Về Minh bạch hệ thống" subtitle={featureName ?? "Các bước trợ lý đã làm"} title="Chi tiết xử lý" />
    <View style={styles.container} testID="trace-summary-screen" accessibilityLiveRegion="polite">
      {missing || current?.missing ? <EmptyState title="Chọn chuyến đi để xem tiến trình" message="Mở lịch trình của chuyến đi và chọn Tiến trình xử lý. Cần chuyến đi hoặc lần chạy cùng điểm đến đã xác định." />
        : current?.error ? <RetryState title="Chưa tải được tiến trình" message={errorMessages[current.error] ?? "Chưa kết nối được dịch vụ tiến trình. Vui lòng thử lại."} onRetry={() => setRetry((value) => value + 1)} />
        : !data ? <SkeletonList count={3} label="Đang tải tiến trình…" variant="text" />
        : <>
          <View style={styles.runCard}>
            <View style={styles.runHead}>
              <View style={styles.runCopy}>
                <Text style={styles.overline}>NHẬT KÝ HOẠT ĐỘNG</Text>
                <Text style={styles.detailHeroTitle}>{featureName ?? "Lần xử lý của trợ lý"}</Text>
                {data.items[0] ? <Text style={styles.runMeta}>{new Date(data.items[0].timestamp).toLocaleString("vi-VN")}</Text> : null}
              </View>
              <Badge label={statusLabel} tone={statusTone} />
            </View>
            <View style={styles.infoTiles}>
              <View style={styles.infoTile}><Text style={styles.overline}>SỐ BƯỚC</Text><Text style={styles.infoValue}>{data.items.length}</Text></View>
              <View style={styles.infoTile}><Text style={styles.overline}>THỜI GIAN</Text><Text style={styles.infoValue}>{duration}</Text></View>
              <View style={styles.infoTile}><Text style={styles.overline}>CHI PHÍ</Text><Text style={styles.infoValue}>{data.total_api_cost_usd == null ? unknown : `${data.total_api_cost_usd} USD`}</Text></View>
            </View>
            <View style={styles.detailCost}>
              <Text style={styles.stepDetail}>Tổng chi phí (USD): {data.total_api_cost_usd ?? unknown}</Text>
              <Text style={styles.stepDetail}>Độ đầy đủ chi phí: {data.cost_status === "complete" ? "Đầy đủ" : data.cost_status === "incomplete" ? "Chưa đầy đủ" : "Chưa khả dụng"}</Text>
            </View>
          </View>
          <StatusRow label="Chỉ hiển thị bản tóm tắt đã che dữ liệu riêng tư" variant="muted" />
          {data.truncated ? <StatusRow label="Bản tóm tắt đã rút gọn; chưa hiển thị đầy đủ các bước." variant="muted" /> : null}
          {data.items.length ? <View style={styles.detailTimeline}>{data.items.map((event, index) => {
            const error = event.status === "error" || event.event_type === "error";
            const success = event.status === "success" && !error;
            const color = error ? tokens.color.alertRed : success ? tokens.color.verifiedGreen : tokens.color.cautionAmber;
            return <View key={event.event_id} style={styles.tlItem}>
              <View style={styles.tlRail}>
                <View style={[styles.dot, error ? styles.dotError : success ? styles.dotDone : styles.dotWarn]}>
                  <MaterialIcons color={color} name={error ? "close" : success ? "check" : "priority-high"} size={15} />
                </View>
                {index < data.items.length - 1 ? <View style={styles.tlLine} /> : null}
              </View>
              <View style={[styles.detailEventCard, index < data.items.length - 1 && styles.detailEventSpaced]}>
                <Text style={styles.overline}>BƯỚC {String(index + 1).padStart(2, "0")}</Text>
                <TraceEvent event={event} />
              </View>
            </View>;
          })}</View>
            : <EmptyState title="Chưa có tiến trình" message="Chưa có bước xử lý được lưu cho lựa chọn này." actionLabel="Thử lại" onRetry={() => setRetry((value) => value + 1)} />}
        </>}
    </View>
  </AppScreen>;
}
