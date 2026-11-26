import { CalendarDays, CarFront, CheckCircle2, CircleAlert, Gauge, Heart, ListChecks, MapPin, MessageCircleQuestion, Pencil, Sparkles, Users, Wallet, type LucideIcon } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StepProgressBar } from "../../../components/StepProgressBar";
import type { RootStackParamList } from "../../../navigation/types";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import { tokens } from "../../../theme/tokens";
import { useTripDraft } from "../TripDraftContext";
import { TRANSPORT_OPTIONS } from "../tripRequest";
import { styles } from "./TripProfileSummaryScreen.styles";
import { lookupCatalogPoi } from "../data/poiCatalog";

type Props = NativeStackScreenProps<RootStackParamList, "TripProfileSummary">;
const paceLabels = { relaxed: "Thong thả", moderate: "Cân bằng", packed: "Nhanh · Check-in" };
const UNVERIFIED = "Chưa xác minh";
const interestLabels: Record<string, string> = { food: "Ẩm thực", nature: "Thiên nhiên", cafe: "Cà phê", history: "Văn hóa - Lịch sử", wellness: "Nghỉ dưỡng", family: "Gia đình" };

function formatDate(value: string | null | undefined): string {
  if (!value) return UNVERIFIED;
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year}`;
}

export function TripProfileSummaryScreen({ navigation }: Props) {
  const { draft, dirty, error } = useTripDraft();
  const trip = draft.trip;
  const profile = trip?.profile;
  const accommodationId = profile?.lodging?.accommodation_poi_id;
  const accommodationLabel = accommodationId
    ? lookupCatalogPoi(profile?.destination_id ?? "", accommodationId)?.name_vi ?? accommodationId
    : "Chỗ nghỉ đã chọn từ danh mục";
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
      <ScreenHeader onBack={() => navigation.goBack()} subtitle="Xem lại trước khi tạo lịch trình" title="Tổng quan hồ sơ" />
      <View style={styles.content}>
        <StepProgressBar currentStep={4} label="Bước 4/4 · Xem lại trước khi tạo" />
        <View style={styles.destinationBanner}>
          <View style={styles.bannerRow}><MapPin color={tokens.color.primary} size={18} /><Text style={styles.destinationName}>{draft.destination?.name_vi ?? profile?.requested_destination ?? "Chưa chọn điểm đến"}</Text></View>
          <View style={styles.bannerRow}><CalendarDays color={tokens.color.muted} size={16} /><Text style={styles.destinationDates}>{formatDate(profile?.start_date)} – {formatDate(profile?.end_date)}</Text></View>
        </View>
        <View style={styles.rows}>
          <ProfileRow Icon={Users} label="Người đi" value={travelers} />
          <ProfileRow Icon={Wallet} label="Ngân sách" value={budgetTotal == null ? UNVERIFIED : `${budgetTotal.toLocaleString("vi-VN")} VND`} />
          <ProfileRow Icon={Gauge} label="Nhịp độ" value={profile?.pace ? paceLabels[profile.pace] : UNVERIFIED} />
          <ProfileRow Icon={CarFront} label="Phương tiện" value={transport} />
          {profile?.lodging ? <ProfileRow Icon={MapPin} label="Chỗ nghỉ" value={profile.lodging.mode === "none" ? "Không cần lưu trú" : profile.lodging.mode === "auto" ? "Để AI gợi ý chỗ nghỉ phù hợp" : accommodationLabel} /> : null}
          <ProfileRow Icon={Heart} label="Sở thích" value={profile?.interests?.length ? profile.interests.map((item) => interestLabels[item] ?? item).join(", ") : "Chưa cung cấp"} />
          <ProfileRow Icon={ListChecks} label="Ràng buộc" value={profile?.hard_constraints?.length ? profile.hard_constraints.join(" · ") : "Chưa có ràng buộc"} />
        </View>
        <View style={ready ? styles.readyNotice : styles.pendingNotice}>{ready ? <CheckCircle2 color={tokens.color.success} size={20} /> : <CircleAlert color={tokens.color.warningText} size={20} />}<Text style={styles.noticeText}>{notice}</Text></View>
        <View style={styles.action}>
          {draft.itinerary ? <AppButton icon={CalendarDays} label="Xem lịch trình" onPress={() => navigation.navigate("ItineraryResult")} variant="soft" /> : null}
          <AppButton disabled={!ready || planning} icon={Sparkles} label={planning ? "Đang tạo lịch trình…" : "Tạo lịch trình với AI"} onPress={() => navigation.navigate("PlanGenerating")} />
          {trip?.status === "clarifying" ? <AppButton icon={MessageCircleQuestion} label="Trả lời câu hỏi của AI" onPress={() => navigation.navigate("TripSuggestions")} variant="soft" /> : null}
          <AppButton icon={Pencil} label="Chỉnh sửa thông tin" onPress={() => navigation.navigate("TripBasic")} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}
function ProfileRow({ Icon, label, value }: { Icon: LucideIcon; label: string; value: string }) {
  return <View style={styles.row}><Icon color={tokens.color.primary} size={18} /><View style={styles.rowCopy}><Text style={styles.rowLabel}>{label}</Text><Text style={[styles.rowValue, value === UNVERIFIED && styles.rowUnverified]}>{value}</Text></View></View>;
}
