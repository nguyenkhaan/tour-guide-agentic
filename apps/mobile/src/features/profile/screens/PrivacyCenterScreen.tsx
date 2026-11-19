import { Brain, CalendarClock, Database, EyeOff, HeartPulse, LocateFixed, MapPinOff, ShieldCheck, Trash2 } from "lucide-react-native";
import { useState } from "react";
import { Switch, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppScreen } from "../../../components/AppScreen";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import type { RootStackParamList } from "../../../navigation/types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { MEMORY_RETENTION_DAYS } from "../memory.demo";
import { SettingsRow } from "../components/SettingsRow";
import { styles } from "./PrivacyCenterScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "PrivacyCenter">;
type PendingAction = "location" | "memory" | "trips" | null;

export function PrivacyCenterScreen({ navigation }: Props) {
  const [location, setLocation] = useState(false);
  const [sensitive, setSensitive] = useState(false);
  const [pending, setPending] = useState<PendingAction>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const dialog = pending === "location"
    ? { Icon: LocateFixed, title: "Dùng vị trí trong phiên này?", message: "Vị trí chỉ dùng để gợi ý địa điểm gần bạn trong phiên hiện tại. Tọa độ chính xác không được lưu vào bộ nhớ hay nhật ký.", confirm: "Cho phép trong phiên", tone: "info" as const, variant: "primary" as const }
    : pending === "memory"
      ? { Icon: Brain, title: "Xóa toàn bộ sở thích?", message: "Trợ lý sẽ không dùng các sở thích đã ghi nhớ cho chuyến đi mới.", confirm: "Xóa sở thích", tone: "danger" as const, variant: "danger" as const }
      : { Icon: Trash2, title: "Xóa dữ liệu chuyến đi?", message: "Bạn có thể xóa từng chuyến trong tab Kế hoạch. Ở bản demo này, chưa có dữ liệu nào bị xóa.", confirm: "Đã hiểu", tone: "danger" as const, variant: "danger" as const };

  const confirm = () => {
    if (pending === "location") setLocation(true);
    if (pending === "memory") setNotice("Đã xóa sở thích (minh hoạ, chưa gửi lên máy chủ).");
    if (pending === "trips") setNotice("Vào Kế hoạch để xóa từng chuyến đi.");
    setPending(null);
  };

  return <AppScreen>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle="Vị trí, đồng ý và dữ liệu của bạn" title="Quyền riêng tư" />
    <View style={styles.container} testID="privacy-center-screen">
      <DemoBanner />
      {notice ? <StatusRow label={notice} variant="info" /> : null}

      <SectionHeader Icon={LocateFixed} title="Vị trí" />
      <View style={styles.group}>
        <SettingsRow Icon={location ? LocateFixed : MapPinOff} caption={location ? "Đang bật cho phiên này" : "Tắt · bạn vẫn có thể chọn địa điểm thủ công"} label="Gợi ý theo vị trí" right={<Switch accessibilityLabel="Gợi ý theo vị trí" onValueChange={(value) => value ? setPending("location") : setLocation(false)} value={location} />} tone="info" />
        <SettingsRow Icon={EyeOff} caption="Không lưu tọa độ chính xác vào bộ nhớ hay nhật ký" label="Tọa độ không bị lưu" tone="success" />
      </View>

      <SectionHeader Icon={ShieldCheck} title="Đồng ý" />
      <View style={styles.group}>
        <SettingsRow Icon={HeartPulse} caption={`Dị ứng, hạn chế vận động… · tự xóa sau ${MEMORY_RETENTION_DAYS.sensitive} ngày`} label="Cho phép lưu thông tin sức khỏe" right={<Switch accessibilityLabel="Cho phép lưu thông tin sức khỏe" onValueChange={setSensitive} value={sensitive} />} tone="warning" />
        <SettingsRow Icon={Brain} caption="Xem, sửa hoặc xóa từng sở thích" label="Sở thích đã ghi nhớ" onPress={() => navigation.navigate("MemoryList")} tone="accent" />
      </View>

      <SectionHeader Icon={Database} title="Dữ liệu" />
      <View style={styles.group}>
        <SettingsRow Icon={CalendarClock} caption={`Sở thích thường ${MEMORY_RETENTION_DAYS.normal} ngày · nhạy cảm ${MEMORY_RETENTION_DAYS.sensitive} ngày`} label="Thời hạn lưu trữ" tone="neutral" />
        <SettingsRow Icon={Brain} danger label="Xóa toàn bộ sở thích" onPress={() => setPending("memory")} />
        <SettingsRow Icon={Trash2} danger label="Xóa dữ liệu chuyến đi" onPress={() => setPending("trips")} />
      </View>
    </View>
    <ConfirmDialog Icon={dialog.Icon} cancelLabel="Hủy" confirmLabel={dialog.confirm} confirmVariant={dialog.variant} message={dialog.message} onCancel={() => setPending(null)} onConfirm={confirm} title={dialog.title} tone={dialog.tone} visible={pending !== null} />
  </AppScreen>;
}
