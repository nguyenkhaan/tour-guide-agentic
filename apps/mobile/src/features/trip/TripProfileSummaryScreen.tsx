import { CheckCircle2, CircleAlert } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { buildProfilePreview } from "./profilePreview";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./TripProfileSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripProfileSummary">;
const paceLabels = { relaxed: "Thong thả", moderate: "Cân bằng", packed: "Nhanh · Check-in" };

export function TripProfileSummaryScreen({ navigation }: Props) {
  const { draft } = useTripDraft();
  const profile = buildProfilePreview(draft);
  const budget = profile.budget_vnd?.total === null ? "Chưa xác minh từ mô tả" : `${profile.budget_vnd?.total?.toLocaleString("vi-VN")} VND`;
  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>Tổng quan</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Tổng quan hồ sơ</Text>
        <StepProgressBar currentStep={4} label="Bước 4/4 · Xem lại trước khi tạo" />
        <View style={styles.destinationBanner}><Text style={styles.destinationName}>{draft.destination?.name_vi ?? "Chưa chọn điểm đến"}</Text><Text style={styles.destinationDates}>{draft.startDate || "Chưa cung cấp"} – {draft.endDate || "Chưa cung cấp"}</Text></View>
        <ProfileRow label="Người đi" value={`${draft.adults} người lớn · ${draft.children} trẻ em`} />
        <ProfileRow label="Ngân sách" value={budget} />
        <ProfileRow label="Nhịp độ" value={profile.pace ? paceLabels[profile.pace] : "Chưa cung cấp"} />
        <ProfileRow label="Sở thích" value={draft.interests.length ? draft.interests.join(", ") : "Chưa cung cấp"} />
        <ProfileRow label="Ràng buộc" value={profile.hard_constraints?.length ? profile.hard_constraints.join(" · ") : "Chưa có ràng buộc"} />
        <View style={profile.route === "plan" ? styles.readyNotice : styles.pendingNotice}>{profile.route === "plan" ? <CheckCircle2 color={tokens.color.success} size={20} /> : <CircleAlert color={tokens.color.warning} size={20} />}<Text style={styles.noticeText}>{profile.route === "plan" ? "Hồ sơ đã đủ dữ kiện để tạo lịch trình mock." : "Ngân sách sẽ cần agent làm rõ khi tích hợp API thật."}</Text></View>
        <View style={styles.action}><AppButton label="Tạo lịch trình với AI" onPress={() => navigation.navigate("PlanGenerating")} /><AppButton label="Chỉnh sửa thông tin" onPress={() => navigation.navigate("TripBasic")} variant="outline" /></View>
      </View>
    </AppScreen>
  );
}

function ProfileRow({ label, value }: { label: string; value: string }) {
  return <View style={styles.row}><Text style={styles.rowLabel}>{label}</Text><Text style={styles.rowValue}>{value}</Text></View>;
}
