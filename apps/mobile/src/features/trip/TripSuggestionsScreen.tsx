import { Bot, MessageCircleQuestion } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton, TextField } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import { SuggestionOptionCard } from "../../components/trip/SuggestionOptionCard";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./TripSuggestionsScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripSuggestions">;
const suggestions = [
  { title: "Đồi chè Cầu Đất", description: "Săn mây, view thoáng" },
  { title: "Hồ Tuyền Lâm", description: "Yên bình, gần trung tâm hơn" },
  { title: "AI tự đề xuất", description: "Tối ưu đường đi theo hành trình" }
];

export function TripSuggestionsScreen({ navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const toggleSuggestion = (suggestion: string) => updateDraft({ suggestionSelections: draft.suggestionSelections.includes(suggestion) ? draft.suggestionSelections.filter((item) => item !== suggestion) : [...draft.suggestionSelections, suggestion] });

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>AI hỗ trợ</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>AI tối ưu hóa</Text>
        <StepProgressBar currentStep={3} label="Bước 3/4 · Làm rõ mong muốn" />
        <View style={styles.aiHeader}><Bot color={tokens.color.primary} size={28} /><Text style={styles.aiName}>TourGuide AI</Text></View>
        <Text style={styles.notice}>Đây là các gợi ý tùy chọn ở bản UI mock. Khi có API, agent sẽ trả gợi ý dựa trên hồ sơ của bạn.</Text>
        <View style={styles.message}><Text style={styles.messageTitle}>Bạn muốn bổ sung điều gì cho chuyến đi?</Text><Text style={styles.messageBody}>Chọn gợi ý phù hợp hoặc viết thêm mong muốn riêng. Bạn có thể bỏ qua bước này.</Text></View>
        <Text style={styles.sectionTitle}>Gợi ý cho bạn</Text>
        <View style={styles.options}>{suggestions.map((suggestion) => <SuggestionOptionCard description={suggestion.description} key={suggestion.title} onPress={() => toggleSuggestion(suggestion.title)} selected={draft.suggestionSelections.includes(suggestion.title)} title={suggestion.title} />)}</View>
        <View style={styles.questionTitle}><MessageCircleQuestion color={tokens.color.muted} size={20} /><Text style={styles.sectionTitle}>Trả lời thêm</Text></View>
        <TextField label="Mong muốn khác · Tùy chọn" multiline onChangeText={(additionalAnswer) => updateDraft({ additionalAnswer })} placeholder="Ví dụ: muốn dành một buổi tối thư giãn, ít di chuyển…" value={draft.additionalAnswer} />
        <View style={styles.action}><AppButton label="Hoàn tất câu trả lời" onPress={() => navigation.navigate("TripProfileSummary")} /><AppButton label="Bỏ qua lúc này" onPress={() => navigation.navigate("TripProfileSummary")} variant="outline" /></View>
      </View>
    </AppScreen>
  );
}
