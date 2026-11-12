import { Bot } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton, TextField } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import { TripRequestState } from "../../components/trip/TripRequestState";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./TripSuggestionsScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripSuggestions">;
export function TripSuggestionsScreen({ navigation }: Props) {
  const { draft, updateDraft, result, submitAnswer, busy, error, dirty } = useTripDraft();
  const route = result?.profile.route;
  const ready = route === "plan";
  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>AI hỗ trợ</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Làm rõ chuyến đi</Text>
        <StepProgressBar currentStep={3} label="Bước 3/4 · Làm rõ mong muốn" />
        <View style={styles.aiHeader}><Bot color={tokens.color.primary} size={28} /><Text style={styles.aiName}>TourGuide AI</Text></View>
        <View style={styles.message}>
          <Text style={styles.messageTitle}>{route === "unsupported" ? "Điểm đến chưa được hỗ trợ" : ready ? "Hồ sơ đã đủ dữ kiện" : "Cần bổ sung thông tin"}</Text>
          <Text style={styles.messageBody}>{route === "unsupported" ? `${result?.profile.requested_destination ?? "Điểm đến này"} chưa được hỗ trợ hoặc đang tạm tắt. Hãy quay lại chọn điểm đến.` : ready ? "Bạn có thể bổ sung mong muốn hoặc tiếp tục xem hồ sơ." : "Trả lời các câu hỏi dưới đây để AI hoàn thiện hồ sơ."}</Text>
        </View>
        {(result?.clarification_questions ?? []).slice(0, 3).map((question, index) => <View key={`${index}-${question}`} style={styles.message}><Text style={styles.messageBody}>{question}</Text></View>)}
        {route !== "unsupported" ? <>
          <Text style={styles.notice}>Gợi ý địa điểm sẽ được bổ sung khi dịch vụ sẵn sàng.</Text>
          <TextField label={ready ? "Mong muốn khác · Tùy chọn" : "Câu trả lời bổ sung"} multiline onChangeText={(additionalAnswer) => updateDraft({ additionalAnswer })} value={draft.additionalAnswer} />
          <TripRequestState />
          <AppButton disabled={busy || !draft.additionalAnswer.trim() || error?.kind === "conflict"} loading={busy} label="Gửi câu trả lời" onPress={() => { void submitAnswer(); }} />
          {ready ? <AppButton disabled={busy || dirty || Boolean(error) || Boolean(draft.additionalAnswer.trim())} label="Xem hồ sơ chuyến đi" onPress={() => navigation.navigate("TripProfileSummary")} /> : null}
        </> : <AppButton label="Chọn lại điểm đến" onPress={() => navigation.navigate("CreateTrip")} />}
      </View>
    </AppScreen>
  );
}
