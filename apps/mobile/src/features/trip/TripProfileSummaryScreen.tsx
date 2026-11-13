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
import { TRANSPORT_OPTIONS } from "./tripRequest";
import { styles } from "./TripProfileSummaryScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripProfileSummary">;
const paceLabels = { relaxed: "Thong thả", moderate: "Cân bằng", packed: "Nhanh · Check-in" };
const UNVERIFIED = "Chưa xác minh";

function formatDate(value: string | null | undefined): string {
  if (!value) return UNVERIFIED;
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year}`;
}

export function TripProfileSummaryScreen({ navigation }: Props) {
  const { draft, dirty, error } = useTripDraft();
  const trip = draft.trip;
  const profile = trip?.profile;
  const ready = trip?.status === "ready_for_plan" && !dirty && !error && !draft.additionalAnswer.trim() && draft.selectedSuggestionIds.length === 0;
  const planning = Boolean(trip) && draft.planningTripId === trip?.trip_id;
  const unsupported = trip?.status === "unsupported";
  const budgetTotal = profile?.budget_vnd?.total;
  const children = profile?.travelers?.children ?? [];
  const travelers = profile?.travelers
    ? `${profile.travelers.adults} người lớn · ${children.length} trẻ em${children.length ? ` (${children.join(", ")} tuổi)` : ""}`
    : UNVERIFIED;
  const transport = TRANSPORT_OPTIONS.find((option) => option.value === profile?.transport)?.label ?? UNVERIFIED;
  const notice = ready
    ? "Hồ sơ đã đủ dữ kiện để tạo lịch trình."
    : unsupported
      ? `Điểm đến ${profile?.requested_destination ?? ""} hiện chưa được hỗ trợ.`
      : "Hồ sơ còn thiếu thông tin. Hãy quay lại trả lời câu hỏi của AI hoặc chỉnh sửa.";


  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>Tổng quan</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Tổng quan hồ sơ</Text>
        <StepProgressBar currentStep={4} label="Bước 4/4 · Xem lại trước khi tạo" />
        <View style={styles.destinationBanner}><Text style={styles.destinationName}>{draft.destination?.name_vi ?? profile?.requested_destination ?? "Chưa chọn điểm đến"}</Text><Text style={styles.destinationDates}>{formatDate(profile?.start_date)} – {formatDate(profile?.end_date)}</Text></View>
        <ProfileRow label="Người đi" value={travelers} />
        <ProfileRow label="Ngân sách" value={budgetTotal == null ? UNVERIFIED : `${budgetTotal.toLocaleString("vi-VN")} VND`} />
        <ProfileRow label="Nhịp độ" value={profile?.pace ? paceLabels[profile.pace] : UNVERIFIED} />
        <ProfileRow label="Phương tiện" value={transport} />
        <ProfileRow label="Sở thích" value={profile?.interests?.length ? profile.interests.join(", ") : "Chưa cung cấp"} />
        <ProfileRow label="Ràng buộc" value={profile?.hard_constraints?.length ? profile.hard_constraints.join(" · ") : "Chưa có ràng buộc"} />
        <View style={ready ? styles.readyNotice : styles.pendingNotice}>{ready ? <CheckCircle2 color={tokens.color.success} size={20} /> : <CircleAlert color={tokens.color.warning} size={20} />}<Text style={styles.noticeText}>{notice}</Text></View>
        <View style={styles.action}>
          {draft.itinerary ? <AppButton label="Xem lịch trình" onPress={() => navigation.navigate("ItineraryResult")} variant="soft" /> : null}
          <AppButton disabled={!ready || planning} label={planning ? "Đang tạo lịch trình…" : "Tạo lịch trình với AI"} onPress={() => navigation.navigate("PlanGenerating")} />
          {trip?.status === "clarifying" ? <AppButton label="Trả lời câu hỏi của AI" onPress={() => navigation.navigate("TripSuggestions")} variant="soft" /> : null}
          <AppButton label="Chỉnh sửa thông tin" onPress={() => navigation.navigate("TripBasic")} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}
function ProfileRow({ label, value }: { label: string; value: string }) {
  return <View style={styles.row}><Text style={styles.rowLabel}>{label}</Text><Text style={styles.rowValue}>{value}</Text></View>;
}
