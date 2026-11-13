import { Bot, MessageCircleQuestion } from "lucide-react-native";
import { useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState } from "../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../components/BottomNavigator";
import { BackButton, TextField } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./TripSuggestionsScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripSuggestions">;

export function TripSuggestionsScreen({ navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const { tripApi } = useAuth();
  const [answer, setAnswer] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const trip = draft.trip;
  const questions = trip?.clarification_questions ?? [];

  const submitAnswer = async () => {
    if (!trip || !answer.trim()) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const updated = await tripApi.updateTripProfile(trip.trip_id, {
        destination_id: trip.destination_id ?? null,
        expected_version: trip.version,
        request_text: answer.trim()
      });
      updateDraft({ trip: updated, itinerary: null });
      setAnswer("");
      if (updated.status !== "clarifying") navigation.navigate("TripProfileSummary");
    } catch (error) {
      if (error instanceof ApiClientError && error.kind === "conflict") {
        setSubmitError("Hồ sơ đã thay đổi, vui lòng tạo lại chuyến đi.");
      } else {
        setSubmitError(error instanceof Error ? error.message : "Không thể gửi câu trả lời");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const selectTab = (tab: FooterTab) => {
    if (tab === "explore") navigation.navigate("CreateTrip");
    if (tab === "sessions") navigation.navigate("AgentSessions");
    if (tab === "plan") navigation.navigate("PlansList");
    if (tab === "profile") navigation.navigate("Profile");
  };

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={selectTab} />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>AI hỗ trợ</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>AI tối ưu hóa</Text>
        <StepProgressBar currentStep={3} label="Bước 3/4 · Làm rõ mong muốn" />
        <View style={styles.aiHeader}><Bot color={tokens.color.primary} size={28} /><Text style={styles.aiName}>TourGuide AI</Text></View>
        <Text style={styles.notice}>TourGuide AI cần thêm vài thông tin để hoàn thiện hồ sơ trước khi lập lịch trình.</Text>
        <View style={styles.options}>
          {questions.map((question) => (
            <View key={question} style={styles.message}><Text style={styles.messageTitle}>{question}</Text></View>
          ))}
        </View>
        <View style={styles.questionTitle}><MessageCircleQuestion color={tokens.color.muted} size={20} /><Text style={styles.sectionTitle}>Trả lời</Text></View>
        <TextField label="Câu trả lời của bạn" multiline onChangeText={setAnswer} placeholder="Ví dụ: tổng ngân sách khoảng 5 triệu cho 2 người…" value={answer} />
        {submitError ? <RetryState message={submitError} onRetry={submitAnswer} title="Chưa gửi được câu trả lời" /> : null}
        <View style={styles.action}>
          <AppButton disabled={!trip || !answer.trim()} label="Gửi câu trả lời" loading={submitting} onPress={submitAnswer} />
          <AppButton label="Quay lại chỉnh sửa" onPress={() => navigation.navigate("TripBasic")} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}
