import { Bot, MessageCircleQuestion } from "lucide-react-native";
import { useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { ApiClientError } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState } from "../../components/AsyncState";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton, TextField } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./TripSuggestionsScreen.styles";
import { TripRequestState } from "../../components/trip/TripRequestState";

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

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>AI hỗ trợ</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Làm rõ chuyến đi</Text>
        <StepProgressBar currentStep={3} label="Bước 3/4 · Làm rõ mong muốn" />
        <View style={styles.aiHeader}><Bot color={tokens.color.primary} size={28} /><Text style={styles.aiName}>TourGuide AI</Text></View>
        <Text style={styles.notice}>{trip?.status === "ready_for_plan" ? "Hồ sơ đã đủ dữ kiện. Bạn có thể bổ sung mong muốn hoặc xem lại hồ sơ." : "TourGuide AI cần thêm vài thông tin để hoàn thiện hồ sơ trước khi lập lịch trình."}</Text>
        <View style={styles.options}>
          {questions.map((question) => (
            <View key={question} style={styles.message}><Text style={styles.messageTitle}>{question}</Text></View>
          ))}
        </View>
        <View style={styles.questionTitle}><MessageCircleQuestion color={tokens.color.muted} size={20} /><Text style={styles.sectionTitle}>Trả lời</Text></View>
        <TextField label="Câu trả lời của bạn" multiline onChangeText={setAnswer} placeholder="Ví dụ: tổng ngân sách khoảng 5 triệu cho 2 người…" value={answer} />
        <TripRequestState />
        {submitError ? <RetryState message={submitError} onRetry={submitAnswer} title="Chưa gửi được câu trả lời" /> : null}
        <View style={styles.action}>
          {trip?.status === "ready_for_plan" ? <AppButton label="Xem hồ sơ chuyến đi" disabled={submitting || Boolean(answer.trim())} onPress={() => navigation.navigate("TripProfileSummary")} /> : null}
          <AppButton disabled={!trip || !answer.trim()} label="Gửi câu trả lời" loading={submitting} onPress={submitAnswer} />
          <AppButton label="Quay lại chỉnh sửa" onPress={() => navigation.navigate("TripBasic")} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}
