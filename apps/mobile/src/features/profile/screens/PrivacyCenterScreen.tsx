import { Brain, CalendarClock, Database, EyeOff, HeartPulse, LocateFixed, ShieldCheck, Trash2 } from "lucide-react-native";
import { useRef, useState } from "react";
import { View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../../api/client/errors";
import { listAllMemory } from "../../../api/client/memoryApi";
import { AppScreen } from "../../../components/AppScreen";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { SettingsRow } from "../components/SettingsRow";
import { styles } from "./PrivacyCenterScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "PrivacyCenter">;

export function PrivacyCenterScreen({ navigation }: Props) {
  const { memoryApi } = useAuth();
  const [pending, setPending] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const inFlight = useRef(false);
  const [notice, setNotice] = useState<{ label: string; variant: "success" | "danger" } | null>(null);

  const confirmDelete = async () => {
    if (inFlight.current) return;
    inFlight.current = true; setDeleting(true); setPending(false); setNotice(null);
    let removed = 0;
    try {
      const items = await listAllMemory(memoryApi);
      for (const item of items) {
        try { await memoryApi.deleteMemory(item.memory_id); }
        catch (caught) { if (asApiClientError(caught).status !== 404) throw caught; }
        removed++;
      }
      const remaining = await listAllMemory(memoryApi);
      setNotice(remaining.length ? { label: "Vẫn còn " + remaining.length + " sở thích. Kiểm tra lại danh sách.", variant: "danger" } : { label: "Không còn sở thích đã lưu.", variant: "success" });
    } catch {
      setNotice({ label: removed ? "Đã xử lý " + removed + " mục. Chưa xác nhận được toàn bộ dữ liệu đã xóa; hãy thử lại." : "Chưa xác nhận được việc xóa sở thích. Hãy thử lại.", variant: "danger" });
    } finally {
      inFlight.current = false; setDeleting(false);
    }
  };

  return <AppScreen>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle="Vị trí, đồng ý và dữ liệu của bạn" title="Quyền riêng tư" />
    <View style={styles.container} testID="privacy-center-screen">
      {notice ? <StatusRow label={notice.label} variant={notice.variant} /> : null}
      <SectionHeader Icon={LocateFixed} title="Vị trí" />
      <View style={styles.group}>
        <SettingsRow Icon={LocateFixed} caption="Trợ lý sẽ hỏi trước khi dùng vị trí trong phiên. Bạn luôn có thể chọn địa điểm thủ công." label="Gợi ý theo vị trí" tone="info" />
        <SettingsRow Icon={EyeOff} caption="Không lưu tọa độ chính xác vào bộ nhớ hay nhật ký" label="Tọa độ không bị lưu" tone="success" />
      </View>
      <SectionHeader Icon={ShieldCheck} title="Đồng ý" />
      <View style={styles.group}>
        <SettingsRow Icon={HeartPulse} caption="Cần đồng ý riêng cho mỗi lần lưu hoặc sửa thông tin nhạy cảm." label="Thông tin sức khỏe" tone="warning" />
        <SettingsRow Icon={Brain} caption="Xem, sửa hoặc xóa từng sở thích" label="Sở thích đã ghi nhớ" onPress={() => navigation.navigate("MemoryList")} tone="accent" />
      </View>
      <SectionHeader Icon={Database} title="Dữ liệu" />
      <View style={styles.group}>
        <SettingsRow Icon={CalendarClock} caption="Sở thích thường 90 ngày · nhạy cảm 30 ngày" label="Thời hạn lưu trữ" tone="neutral" />
        <SettingsRow Icon={Brain} danger label={deleting ? "Đang xóa sở thích…" : "Xóa toàn bộ sở thích"} onPress={deleting ? undefined : () => setPending(true)} />
        <SettingsRow Icon={Trash2} danger caption="Chọn chuyến đi cần xóa trong Kế hoạch" label="Xóa dữ liệu chuyến đi" onPress={() => navigateFooterTab(navigation, "plan", "profile")} />
      </View>
    </View>
    <ConfirmDialog Icon={Brain} cancelLabel="Hủy" confirmLabel="Xóa sở thích" confirmVariant="danger" message="Xóa mọi sở thích đã ghi nhớ. Trợ lý sẽ không dùng chúng cho chuyến đi mới." onCancel={() => setPending(false)} onConfirm={() => void confirmDelete()} title="Xóa toàn bộ sở thích?" tone="danger" visible={pending} />
  </AppScreen>;
}
