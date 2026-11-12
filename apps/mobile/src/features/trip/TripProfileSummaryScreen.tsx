import { CheckCircle2, CircleAlert } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./TripProfileSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripProfileSummary">;
const paceLabels = { relaxed: "Thong thả", moderate: "Cân bằng", packed: "Nhanh · Check-in" };
export function TripProfileSummaryScreen({ navigation }: Props) {
  const { draft, result, error, dirty } = useTripDraft();
  const profile = result?.profile;
  const ready = profile?.route === "plan" && !error && !dirty && !draft.additionalAnswer.trim();
  const total = profile?.budget_vnd?.total;
  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>Tổng quan</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Tổng quan hồ sơ</Text>
        <StepProgressBar currentStep={4} label="Bước 4/4 · Xem lại trước khi tạo" />
        <View style={styles.destinationBanner}><Text style={styles.destinationName}>{draft.destination?.name_vi ?? profile?.requested_destination ?? "Chưa chọn điểm đến"}</Text><Text style={styles.destinationDates}>{profile?.start_date ?? "Chưa cung cấp"} – {profile?.end_date ?? "Chưa cung cấp"}</Text></View>
        <ProfileRow label="Người đi" value={profile?.travelers ? `${profile.travelers.adults} người lớn · ${profile.travelers.children?.length ?? 0} trẻ em` : "Chưa cung cấp"} />
        <ProfileRow label="Ngân sách" value={total == null ? "Chưa xác minh" : `${total.toLocaleString("vi-VN")} VND`} />
        <ProfileRow label="Nhịp độ" value={profile?.pace ? paceLabels[profile.pace] : "Chưa cung cấp"} />
        <ProfileRow label="Sở thích" value={profile?.interests?.join(", ") || "Chưa cung cấp"} />
        <ProfileRow label="Ràng buộc" value={profile?.hard_constraints?.join(" · ") || "Chưa có ràng buộc"} />
        <View style={ready ? styles.readyNotice : styles.pendingNotice}>{ready ? <CheckCircle2 color={tokens.color.success} size={20} /> : <CircleAlert color={tokens.color.warning} size={20} />}<Text style={styles.noticeText}>{ready ? "Hồ sơ đã được lưu. Xác nhận để xem mô phỏng tạo lịch trình." : "Hồ sơ chưa sẵn sàng. Quay lại bổ sung hoặc kiểm tra thông tin."}</Text></View>
        <Text style={styles.noticeText}>Bước tạo lịch trình tiếp theo hiện là bản mô phỏng.</Text>
        <View style={styles.action}><AppButton disabled={!ready} label="Xác nhận · Xem mô phỏng lịch trình" onPress={() => navigation.navigate("PlanGenerating")} /><AppButton label="Chỉnh sửa thông tin" onPress={() => navigation.navigate("TripBasic")} variant="outline" /></View>
      </View>
    </AppScreen>
  );
}
function ProfileRow({ label, value }: { label: string; value: string }) {
  return <View style={styles.row}><Text style={styles.rowLabel}>{label}</Text><Text style={styles.rowValue}>{value}</Text></View>;
}
