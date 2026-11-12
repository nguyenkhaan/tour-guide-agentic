import { WalletCards } from "lucide-react-native";
import { useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { BackButton, ChoiceChip, TextField } from "../../components/FormControls";
import { StepProgressBar } from "../../components/StepProgressBar";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { tokens } from "../../theme/tokens";
import { useTripDraft, type TripDraft } from "./TripDraftContext";
import { styles } from "./TripPreferencesScreen.styles";
import { TripRequestState } from "../../components/trip/TripRequestState";

type Props = NativeStackScreenProps<RootStackParamList, "TripPreferences">;
const paceOptions: Array<{ value: NonNullable<TripDraft["pace"]>; label: string }> = [{ value: "relaxed", label: "Thong thả" }, { value: "moderate", label: "Cân bằng" }, { value: "packed", label: "Nhanh · Check-in" }];
const interestOptions: Array<{ value: NonNullable<TripDraft["interests"]>[number]; label: string }> = [{ value: "food", label: "Ẩm thực bản địa" }, { value: "nature", label: "Thiên nhiên & Check-in" }, { value: "cafe", label: "Cà phê view đẹp" }, { value: "history", label: "Văn hóa - Lịch sử" }, { value: "wellness", label: "Nghỉ dưỡng Spa" }, { value: "family", label: "Dành cho gia đình" }];

export function TripPreferencesScreen({ navigation }: Props) {
  const { draft, updateDraft, submitDraft, busy } = useTripDraft();
  const [newInterest, setNewInterest] = useState("");
  const toggleInterest = (interest: NonNullable<TripDraft["interests"]>[number]) => updateDraft({ interests: draft.interests.includes(interest) ? draft.interests.filter((item) => item !== interest) : [...draft.interests, interest] });
  const addInterest = () => {
    const value = newInterest.trim();
    if (!value || draft.customInterests.includes(value)) return;
    updateDraft({ customInterests: [...draft.customInterests, value] });
    setNewInterest("");
  };

  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" onSelect={(tab) => navigateFooterTab(navigation, tab, "plan")} />}>
      <View style={styles.header}><BackButton onPress={() => navigation.goBack()} /><Text style={styles.navTitle}>Sở thích</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Sở thích chuyến đi</Text>
        <StepProgressBar currentStep={2} label="Bước 2/4 · Cá nhân hóa hành trình" />
        <Text style={styles.saved}>Nháp trong phiên</Text>
        <View style={styles.budgetHeader}><WalletCards color={tokens.color.muted} size={21} /><Text style={styles.sectionTitle}>Ngân sách dự kiến</Text></View>
        <TextField hint="Ví dụ: 8 triệu cho 2 người, ưu tiên khách sạn tiết kiệm." label="Mô tả ngân sách" multiline onChangeText={(budgetDescription) => updateDraft({ budgetDescription })} placeholder="Nhập số tiền hoặc mô tả ngân sách của bạn…" value={draft.budgetDescription} />
        <Text style={styles.sectionTitle}>Nhịp độ chuyến đi</Text>
        <View style={styles.chips}>{paceOptions.map((option) => <ChoiceChip key={option.value} label={option.label} onPress={() => updateDraft({ pace: draft.pace === option.value ? null : option.value })} selected={draft.pace === option.value} />)}</View>
        <Text style={styles.sectionTitle}>Chủ đề yêu thích</Text>
        <View style={styles.chips}>{interestOptions.map((option) => <ChoiceChip key={option.value} label={option.label} onPress={() => toggleInterest(option.value)} selected={draft.interests.includes(option.value)} />)}</View>
        {draft.customInterests.length ? <View style={styles.chips}>{draft.customInterests.map((interest) => <ChoiceChip key={interest} label={interest} onPress={() => updateDraft({ customInterests: draft.customInterests.filter((item) => item !== interest) })} selected />)}</View> : null}
        <View style={styles.addInterest}><View style={styles.addInterestField}><TextField label="Thêm chủ đề riêng" onChangeText={setNewInterest} placeholder="Ví dụ: chụp ảnh film" value={newInterest} /></View><AppButton fullWidth={false} label="Thêm" onPress={addInterest} style={styles.addButton} variant="soft" /></View>
        <TextField hint="Ví dụ: ăn chay, ưu tiên ít đi bộ, cần chỗ cho xe đẩy." label="Ghi chú đặc biệt · Tùy chọn" multiline onChangeText={(specialNotes) => updateDraft({ specialNotes })} placeholder="Nhập yêu cầu của bạn…" value={draft.specialNotes} />
        <TripRequestState onSuccess={() => navigation.navigate("TripSuggestions")} />
        <View style={styles.action}><AppButton loading={busy} label="Tiếp tục: AI hỗ trợ" onPress={() => { void submitDraft().then((ok) => { if (ok) navigation.navigate("TripSuggestions"); }); }} /><AppButton disabled={busy} label="Quay lại" onPress={() => navigation.goBack()} variant="outline" /></View>
      </View>
    </AppScreen>
  );
}
