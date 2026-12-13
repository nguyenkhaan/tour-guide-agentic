import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../../api/client/errors";
import { listAllMemory } from "../../../api/client/memoryApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import { materialIcon, type MaterialIconName } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { useAuth } from "../../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { styles } from "./PrivacyCenterScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "PrivacyCenter">;
const DeleteSweepIcon = materialIcon("delete-sweep");
const DeleteForeverIcon = materialIcon("delete-forever");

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
    <ScreenHeader onBack={() => navigation.goBack()} subtitle="Vị trí · đồng ý · dữ liệu" title="Quyền riêng tư" variant="centered" />
    <View style={styles.content} testID="privacy-center-screen">
      {notice ? <StatusRow label={notice.label} variant={notice.variant} /> : null}

      <Section icon="my-location" title="Vị trí">
        <View style={styles.row}>
          <View style={styles.copy}>
            <Text style={styles.title}>Gợi ý theo vị trí</Text>
            <Text style={styles.caption}>Trợ lý hỏi trước khi dùng vị trí trong phiên.</Text>
          </View>
          <View accessibilityLabel="Hỏi trước khi dùng vị trí: đang bật" accessible style={styles.badgeOk}><Text style={styles.badgeOkText}>Hỏi trước: đang bật</Text></View>
        </View>
        <View style={styles.banner}>
          <MaterialIcons color={tokens.color.slate} name="location-off" size={18} />
          <Text style={styles.bannerText}>Tọa độ không bị lưu vào bộ nhớ hay nhật ký.</Text>
        </View>
      </Section>

      <Section icon="health-and-safety" title="Thông tin nhạy cảm">
        <Text style={styles.title}>Thông tin sức khỏe</Text>
        <Text style={styles.caption}>Cần đồng ý riêng cho mỗi lần lưu hoặc sửa.</Text>
      </Section>

      <Section icon="storage" title="Dữ liệu">
        <View style={styles.tiles}>
          <InfoTile label="Thời hạn lưu" value="90 ngày" />
          <InfoTile label="Nhạy cảm" value="30 ngày" />
        </View>
        <View style={styles.kv}><Text style={styles.kvKey}>Sở thích đã lưu</Text><Text style={styles.kvValue}>{savedCount == null ? "—" : String(savedCount).padStart(2, "0")}</Text></View>
        <AppButton disabled={deleting} icon={DeleteSweepIcon} label={deleting ? "Đang xóa sở thích…" : "Xóa toàn bộ sở thích"} onPress={() => setPending(true)} style={styles.delete} variant="dangerOutline" />
      </Section>
    </View>
    <ConfirmDialog Icon={DeleteForeverIcon} cancelLabel="Hủy" confirmLabel="Xóa sở thích" confirmVariant="danger" message="Xóa mọi sở thích đã ghi nhớ. Trợ lý sẽ không dùng chúng cho chuyến đi mới." onCancel={() => setPending(false)} onConfirm={() => void confirmDelete()} title="Xóa toàn bộ sở thích?" tone="danger" visible={pending} />
  </AppScreen>;
}

/** `.sec` card: overline header with a small icon. */
function Section({ icon, title, children }: { icon: MaterialIconName; title: string; children: React.ReactNode }) {
  return <View style={styles.section}>
    <View style={styles.sectionHead}>
      <MaterialIcons color={tokens.color.slateMuted} name={icon} size={15} />
      <Text style={styles.overline}>{title}</Text>
    </View>
    {children}
  </View>;
}

function InfoTile({ label, value }: { label: string; value: string }) {
  return <View style={styles.tile}>
    <Text style={styles.overline}>{label}</Text>
    <Text style={styles.tileValue}>{value}</Text>
  </View>;
}
