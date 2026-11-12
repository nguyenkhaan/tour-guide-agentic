import { CarFront } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton, ChoiceChip, TextField } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import { TravelerCounter } from "../../components/trip/TravelerCounter";
import { CalendarView } from "../../components/trip/CalendarView";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./TripBasicScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripBasic">;
const transportOptions = ["Xe máy", "Xe ô tô / Taxi", "Xe khách", "Đi bộ"];

export function TripBasicScreen({ navigation }: Props) {
  const { draft, updateDraft } = useTripDraft();
  const totalTravelers = draft.adults + draft.children;
  const dateError = validateDates(draft.startDate, draft.endDate);

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>Thiết lập</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Thiết lập cơ bản</Text>
        <StepProgressBar currentStep={1} label="Bước 1/4 · Thông tin chuyến đi" />
        <View style={styles.destinationCard}><Text style={styles.saved}>Nháp trong phiên</Text><Text style={styles.destinationName}>{draft.destination?.name_vi ?? "Chưa chọn điểm đến"}</Text><Text style={styles.destinationDetail}>Bạn có thể quay lại để thay đổi điểm đến.</Text></View>
        <View style={styles.dateInput}><View style={styles.fieldContent}><TextField label="Ngày khởi hành" onChangeText={(startDate) => updateDraft({ startDate })} placeholder="DD/MM/YYYY" value={draft.startDate} /></View><CalendarView label="ngày khởi hành" onSelect={(startDate) => updateDraft({ startDate })} value={draft.startDate} /></View>
        <View style={styles.dateInput}><View style={styles.fieldContent}><TextField error={dateError} label="Ngày kết thúc" onChangeText={(endDate) => updateDraft({ endDate })} placeholder="DD/MM/YYYY" value={draft.endDate} /></View><CalendarView label="ngày kết thúc" onSelect={(endDate) => updateDraft({ endDate })} value={draft.endDate} /></View>
        <Text style={styles.sectionTitle}>Số lượng thành viên</Text>
        <View style={styles.stack}>
          <TravelerCounter label="Người lớn" max={6 - draft.children} min={1} onChange={(adults) => updateDraft({ adults })} value={draft.adults} />
          <TravelerCounter label="Trẻ em" max={6 - draft.adults} onChange={(children) => updateDraft({ children })} value={draft.children} />
          <Text style={styles.helper}>Tổng cộng: {totalTravelers} thành viên</Text>
        </View>
        <Text style={styles.sectionTitle}>Phương tiện di chuyển chính</Text>
        <View style={styles.transportTitle}><CarFront color={tokens.color.muted} size={20} /><Text style={styles.helper}>Thông tin này sẽ được gửi như một ràng buộc ưu tiên.</Text></View>
        <View style={styles.chips}>{transportOptions.map((option) => <ChoiceChip key={option} label={option} onPress={() => updateDraft({ transport: draft.transport === option ? null : option })} selected={draft.transport === option} />)}</View>
        <View style={styles.action}><AppButton disabled={Boolean(dateError) || !draft.startDate || !draft.endDate} label="Tiếp theo: Sở thích" onPress={() => navigation.navigate("TripPreferences")} /></View>
      </View>
    </AppScreen>
  );
}

function validateDates(start: string, end: string): string | undefined {
  if (!start || !end) return undefined;
  const parse = (value: string) => {
    const parts = value.split("/").map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
    return new Date(Date.UTC(parts[2], parts[1] - 1, parts[0]));
  };
  const startDate = parse(start);
  const endDate = parse(end);
  if (!startDate || !endDate) return "Nhập ngày theo định dạng DD/MM/YYYY";
  const days = Math.round((endDate.getTime() - startDate.getTime()) / 86_400_000) + 1;
  if (days < 1 || days > 5) return "Chuyến đi cần có từ 1 đến 5 ngày";
  return undefined;
}
