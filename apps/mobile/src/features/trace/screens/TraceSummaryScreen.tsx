import { CalendarDays, CircleCheck, CircleX, CloudSun, ListChecks, Lock, Route, ShieldCheck, TriangleAlert, type LucideIcon } from "lucide-react-native";
import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppScreen } from "../../../components/AppScreen";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { styles } from "./TraceSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TraceSummary">;
type StepState = "done" | "warning" | "failed";
type DemoStep = { label: string; detail: string; Icon: LucideIcon; state: StepState; ms: number };

/** Labeled demo trace (no trace viewer API yet); private values are shown redacted. */
const DEMO_RUNS: Array<{ id: string; label: string; steps: DemoStep[] }> = [
  { id: "plan", label: "Lập lịch", steps: [
    { label: "Đọc hồ sơ chuyến đi", detail: "Ngân sách ••••, 2 người lớn", Icon: CalendarDays, state: "done", ms: 120 },
    { label: "Lấy dữ liệu thời tiết", detail: "Open-Meteo · 3 ngày", Icon: CloudSun, state: "done", ms: 640 },
    { label: "Tính tuyến đường", detail: "2 chặng chưa xác minh", Icon: Route, state: "warning", ms: 910 },
    { label: "Kiểm tra lịch", detail: "Giờ mở cửa chưa xác minh · 1 hoạt động", Icon: ListChecks, state: "warning", ms: 85 },
    { label: "Ba reviewer đánh giá", detail: "Kiểm tra an toàn chưa hoàn thành", Icon: ShieldCheck, state: "failed", ms: 3000 }
  ] },
  { id: "replan", label: "Điều chỉnh", steps: [
    { label: "Nhận yêu cầu điều chỉnh", detail: "Lý do: mưa lớn", Icon: CloudSun, state: "done", ms: 40 },
    { label: "Giữ các điểm đã đi", detail: "1 hoạt động được khóa", Icon: Lock, state: "done", ms: 30 },
    { label: "Kiểm tra lại lịch", detail: "Không còn lỗi chặn", Icon: ListChecks, state: "done", ms: 90 }
  ] }
];

const stateMeta: Record<StepState, { Icon: LucideIcon; color: string; label: string }> = {
  done: { Icon: CircleCheck, color: tokens.color.success, label: "Hoàn tất" },
  warning: { Icon: TriangleAlert, color: tokens.color.warningText, label: "Có lưu ý" },
  failed: { Icon: CircleX, color: tokens.color.danger, label: "Chưa hoàn thành" }
};

export function TraceSummaryScreen({ navigation }: Props) {
  const [runId, setRunId] = useState(DEMO_RUNS[0]!.id);
  const run = DEMO_RUNS.find((item) => item.id === runId) ?? DEMO_RUNS[0]!;
  return <AppScreen>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle="Các bước trợ lý đã thực hiện" title="Tiến trình xử lý" />
    <View style={styles.container} testID="trace-summary-screen">
      <DemoBanner />
      <ScrollView contentContainerStyle={styles.chips} horizontal showsHorizontalScrollIndicator={false}>
        {DEMO_RUNS.map((item) => <Pressable accessibilityRole="button" accessibilityState={{ selected: item.id === runId }} key={item.id} onPress={() => setRunId(item.id)} style={[styles.chip, item.id === runId && styles.chipActive]}><Text style={[styles.chipText, item.id === runId && styles.chipTextActive]}>{item.label}</Text></Pressable>)}
      </ScrollView>
      <StatusRow label="Thông tin riêng tư đã được che (••••)" variant="muted" />
      <View style={styles.timeline}>
        {run.steps.map((step, index) => {
          const meta = stateMeta[step.state];
          return <View key={step.label} style={styles.step}>
            <View style={styles.rail}><View style={[styles.dot, { borderColor: meta.color }]}><step.Icon color={meta.color} size={16} /></View>{index < run.steps.length - 1 ? <View style={styles.line} /> : null}</View>
            <View style={styles.stepCopy}>
              <Text style={styles.stepTitle}>{step.label}</Text>
              <Text style={styles.stepDetail}>{step.detail}</Text>
              <View style={styles.stepMeta}><meta.Icon color={meta.color} size={13} /><Text style={[styles.stepState, { color: meta.color }]}>{meta.label}</Text><Text style={styles.stepTime}>· {step.ms < 1000 ? `${step.ms} ms` : `${(step.ms / 1000).toFixed(1)} giây`}</Text></View>
            </View>
          </View>;
        })}
      </View>
    </View>
  </AppScreen>;
}
