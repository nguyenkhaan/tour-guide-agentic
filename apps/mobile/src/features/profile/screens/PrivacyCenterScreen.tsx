import { Check, Heart, LocateFixed, Trash2 } from "lucide-react-native";
import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../../api/client/errors";
import { listAllMemory } from "../../../api/client/memoryApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { IconBadge } from "../../../components/IconBadge";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import { SurfaceCard } from "../../../components/SurfaceCard";
import { tokens } from "../../../theme/tokens";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { styles } from "./PrivacyCenterScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "PrivacyCenter">;

export function PrivacyCenterScreen({ navigation }: Props) {
  const { memoryApi } = useAuth();
  const [pending, setPending] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const inFlight = useRef(false);
  const [notice, setNotice] = useState<{ label: string; variant: "success" | "danger" } | null>(null);
  const [savedCount, setSavedCount] = useState<number | null>(null);
  useEffect(() => {
    let active = true;
    listAllMemory(memoryApi).then((items) => { if (active) setSavedCount(items.length); }).catch(() => undefined);
    return () => { active = false; };
  }, [memoryApi]);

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
      setSavedCount(remaining.length);
      setNotice(remaining.length ? { label: "Vẫn còn " + remaining.length + " sở thích. Kiểm tra lại danh sách.", variant: "danger" } : { label: "Không còn sở thích đã lưu.", variant: "success" });
    } catch {
      setNotice({ label: removed ? "Đã xử lý " + removed + " mục. Chưa xác nhận được toàn bộ dữ liệu đã xóa; hãy thử lại." : "Chưa xác nhận được việc xóa sở thích. Hãy thử lại.", variant: "danger" });
    } finally {
      inFlight.current = false; setDeleting(false);
    }
  };

  return <AppScreen footer={<BottomNavigator activeTab="profile" onSelect={(tab) => navigateFooterTab(navigation, tab, "profile")} />}>
    <ScreenHeader onBack={() => navigation.goBack()} subtitle="Vị trí · đồng ý · dữ liệu" title="Quyền riêng tư" />
    <View testID="privacy-center-screen">
      {notice ? <View style={styles.notice}><StatusRow label={notice.label} variant={notice.variant} /></View> : null}
      <MonoLabel>Vị trí</MonoLabel>
      <SurfaceCard style={styles.card}>
        <View style={styles.row}>
          <IconBadge Icon={LocateFixed} tone="green" />
          <View style={styles.copy}>
            <Text style={styles.title}>Gợi ý theo vị trí</Text>
            <Text style={styles.caption}>Trợ lý hỏi trước khi dùng vị trí trong phiên.</Text>
          </View>
          <View accessibilityLabel="Hỏi trước khi dùng vị trí: đang bật" accessible style={styles.toggle}><View style={styles.knob} /></View>
        </View>
        <View style={styles.divider} />
        <View style={styles.note}><Check color={tokens.color.green} size={16} strokeWidth={1.9} /><Text style={styles.noteText}>Tọa độ không bị lưu vào bộ nhớ hay nhật ký</Text></View>
      </SurfaceCard>

      <MonoLabel style={styles.group}>Thông tin nhạy cảm</MonoLabel>
      <SurfaceCard style={styles.card}>
        <View style={styles.row}>
          <IconBadge Icon={Heart} tone="red" />
          <View style={styles.copy}>
            <Text style={styles.title}>Thông tin sức khỏe</Text>
            <Text style={styles.caption}>Cần đồng ý riêng cho mỗi lần lưu hoặc sửa.</Text>
          </View>
        </View>
      </SurfaceCard>

      <MonoLabel style={styles.group}>Dữ liệu</MonoLabel>
      <SurfaceCard style={[styles.card, styles.kvCard]}>
        <View style={[styles.kv, styles.kvBorder]}><Text style={styles.kvKey}>Thời hạn lưu</Text><Text style={styles.kvValue}>90 ngày · nhạy cảm 30</Text></View>
        <View style={styles.kv}><Text style={styles.kvKey}>Sở thích đã lưu</Text><Text style={[styles.kvValue, styles.kvMono]}>{savedCount == null ? "—" : String(savedCount).padStart(2, "0")}</Text></View>
      </SurfaceCard>

      <AppButton disabled={deleting} icon={Trash2} label={deleting ? "Đang xóa sở thích…" : "Xóa toàn bộ sở thích"} onPress={() => setPending(true)} style={styles.delete} variant="danger" />
    </View>
    <ConfirmDialog Icon={Trash2} cancelLabel="Hủy" confirmLabel="Xóa sở thích" confirmVariant="danger" message="Xóa mọi sở thích đã ghi nhớ. Trợ lý sẽ không dùng chúng cho chuyến đi mới." onCancel={() => setPending(false)} onConfirm={() => void confirmDelete()} title="Xóa toàn bộ sở thích?" tone="danger" visible={pending} />
  </AppScreen>;
}
