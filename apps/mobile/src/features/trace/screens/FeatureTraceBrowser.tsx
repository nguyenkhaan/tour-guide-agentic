import { useEffect, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { TripApi, TraceFeature, TraceRunList } from "../../../api/client/tourGuideApi";
import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { EmptyState } from "../../../components/AsyncState";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ChoiceChip } from "../../../components/FormControls";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SkeletonList } from "../../../components/Skeleton";
import { StatusRow } from "../../../components/StatusRow";
import { useUiLanguage } from "../../../config/uiLanguage";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { styles } from "./TraceSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TraceSummary">;

export const featureLabels: Record<TraceFeature, { vi: string; en: string }> = {
  chatbot: { vi: "Trợ lý tổng", en: "General assistant" },
  trip_assistant: { vi: "Trợ lý lịch trình", en: "Trip assistant" },
  trip_companion: { vi: "Đồng hành chuyến đi", en: "Trip companion" },
  trip_profile: { vi: "Hồ sơ chuyến đi", en: "Trip profile" },
  trip_suggestions: { vi: "Gợi ý địa điểm", en: "Place suggestions" },
  itinerary: { vi: "Lập lịch trình", en: "Itinerary" },
  narration: { vi: "Thuyết minh", en: "Narration" },
  incident: { vi: "Xử lý sự cố", en: "Incident" },
  booking: { vi: "Đặt chỗ mô phỏng", en: "Mock booking" },
  memory: { vi: "Bộ nhớ sở thích", en: "Preferences" },
  unknown: { vi: "Chưa phân loại", en: "Unclassified" },
};
const features = Object.keys(featureLabels) as TraceFeature[];

export function FeatureTraceBrowser({ navigation, api }: Props & { api: TripApi }) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const [feature, setFeature] = useState<TraceFeature>("chatbot");
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<TraceRunList["items"]>([]);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<ApiErrorKind>();
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setStatus("loading");
    void (async () => {
      try {
        if (!api.listFeatureTraceRuns) throw new Error("Trace runs unavailable");
        const page = await api.listFeatureTraceRuns(feature, 20, offset);
        if (!active) return;
        setItems((current) => offset === 0 ? page.items : [...current, ...page.items]);
        setNextOffset(page.next_offset ?? null);
        setStatus("ready");
      } catch (cause) {
        if (active) { setError(asApiClientError(cause).kind); setStatus("error"); }
      }
    })();
    return () => { active = false; };
  }, [api, feature, offset, retry]);

  const selectFeature = (next: TraceFeature) => {
    if (next === feature) return;
    setItems([]);
    setNextOffset(null);
    setOffset(0);
    setFeature(next);
  };

  return <AppScreen footer={<BottomNavigator activeTab="profile" onSelect={(tab) => navigateFooterTab(navigation, tab, "profile")} />}>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle={en ? "Steps your assistant took" : "Các bước trợ lý đã làm"} title={en ? "System transparency" : "Minh bạch hệ thống"} />
    <View style={styles.container} testID="feature-trace-browser">
      <StatusRow label={en ? "Private details are removed from this activity log" : "Nhật ký đã che thông tin riêng tư"} variant="muted" />
      <ScrollView contentContainerStyle={styles.chips} horizontal showsHorizontalScrollIndicator={false} style={styles.chipScroll}>
        {features.map((item) => <ChoiceChip key={item} label={featureLabels[item][language]} onPress={() => selectFeature(item)} selected={feature === item} />)}
      </ScrollView>
      <Text style={styles.runTitle}>{featureLabels[feature][language]}</Text>
      {status === "loading" && offset === 0 ? <SkeletonList count={3} label={en ? "Loading activity" : "Đang tải hoạt động"} variant="text" /> : null}
      {status === "error" ? <>
        <StatusRow label={en ? "Could not load activity" : "Không thể tải hoạt động"} variant="danger" />
        {error === "unauthorized" ? <Text style={styles.stepDetail}>{en ? "Please sign in again" : "Vui lòng đăng nhập lại"}</Text> : null}
        <AppButton label={en ? "Retry" : "Thử lại"} variant="outline" onPress={() => setRetry((value) => value + 1)} />
      </> : null}
      {status === "ready" && items.length === 0 ? <EmptyState title={en ? "No activity yet" : "Chưa có hoạt động"} message={en ? "No runs were recorded for this feature in the last 14 days." : "Chưa có lượt xử lý của tính năng này trong 14 ngày gần đây."} /> : null}
      {items.map((run) => <Pressable key={run.run_id} accessibilityRole="button" accessibilityLabel={`${featureLabels[feature][language]}, ${new Date(run.ended_at).toLocaleString(en ? "en-US" : "vi-VN")}`} onPress={() => navigation.push("TraceSummary", { runId: run.run_id })} style={styles.runCard} testID={`feature-run-${run.run_id}`}>
        <View style={styles.runHead}>
          <View style={styles.runCopy}>
            <Text style={styles.overline}>{featureLabels[feature][language].toUpperCase()}</Text>
            <Text style={styles.runTitle}>{en ? "Assistant run" : "Lần xử lý"}</Text>
          </View>
          <MaterialIcons color={tokens.color.roamBlue} name="chevron-right" size={22} />
        </View>
        <Text style={styles.runMeta}>{new Date(run.ended_at).toLocaleString(en ? "en-US" : "vi-VN")}</Text>
        <Text style={styles.stepDetail}>{en ? "Steps" : "Số bước"}: {run.event_count} · {run.status === "error" ? (en ? "Error" : "Gặp lỗi") : run.status === "unavailable" ? (en ? "Unavailable" : "Chưa khả dụng") : run.status === "success" ? (en ? "Completed" : "Hoàn tất") : (en ? "Unknown" : "Chưa xác định")}</Text>
        <Text style={styles.stepDetail}>{run.trip_id ? (en ? "Linked to a trip" : "Gắn với chuyến đi") : (en ? "General activity" : "Hoạt động chung")}</Text>
      </Pressable>)}
      {nextOffset !== null && status === "ready" ? <AppButton label={en ? "Load more" : "Tải thêm"} variant="outline" onPress={() => setOffset(nextOffset)} /> : null}
    </View>
  </AppScreen>;
}
