import { useCallback, useEffect, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";
import { ChevronRight, LockKeyhole, UserRound } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../api/client/errors";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../components/BottomNavigator";
import { RetryState, ScreenLoader } from "../../components/AsyncState";
import { TextField } from "../../components/FormControls";
import type { RootStackParamList } from "../../navigation/types";
import { useAuth } from "../auth/AuthContext";
import { styles } from "./ProfileScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "Profile">;

export function ProfileScreen({ navigation }: Props) {
  const { api, identity, logout } = useAuth();
  const [state, setState] = useState<"loading" | "ready" | "unavailable" | "unauthorized">("loading");
  const [name, setName] = useState("");
  const [editing, setEditing] = useState(false);
  const [draftName, setDraftName] = useState("");
  const [saving, setSaving] = useState(false);
  const load = useCallback(async () => {
    setState("loading");
    try { const profile = await api.getProfile(); setName(profile.display_name ?? identity?.display_name ?? ""); setState("ready"); }
    catch (error) { setState(asApiClientError(error).kind === "unauthorized" ? "unauthorized" : "unavailable"); }
  }, [api, identity?.display_name]);
  useEffect(() => { void load(); }, [load]);
  const selectTab = (tab: FooterTab) => { if (tab === "explore") navigation.navigate("CreateTrip"); if (tab === "sessions") navigation.navigate("AgentSessions"); };
  const openEditor = () => { setDraftName(name); setEditing(true); };
  const save = async () => { setSaving(true); try { const profile = await api.updateProfile({ display_name: draftName.trim() || null }); setName(profile.display_name ?? ""); setEditing(false); } finally { setSaving(false); } };
  const displayName = name || identity?.display_name || "Khách du lịch";
  return <AppScreen footer={<BottomNavigator activeTab="profile" onSelect={selectTab} />}>
    <View style={styles.header}><Text style={styles.navTitle}>Tài khoản</Text></View>
    {state === "loading" ? <ScreenLoader label="Đang tải hồ sơ…" /> : null}
    {state === "unavailable" ? <RetryState title="Không thể tải hồ sơ" message="Dịch vụ tạm thời không khả dụng." onRetry={() => void load()} /> : null}
    {state === "unauthorized" ? <RetryState title="Cần đăng nhập" message="Phiên đăng nhập đã hết hạn." actionLabel="Đăng xuất" onRetry={() => void logout()} /> : null}
    {state === "ready" ? <View style={styles.content}>
      <Text style={styles.title}>Tài khoản</Text><View style={styles.card}><View style={styles.avatar}><Text style={styles.initial}>{displayName.slice(0, 1).toUpperCase()}</Text></View><Text style={styles.name}>{displayName}</Text><Text style={styles.email}>{identity?.email ?? "Email chưa khả dụng"}</Text><AppButton label="Chỉnh sửa hồ sơ" onPress={openEditor} variant="outline" /></View>
      <Text style={styles.section}>Cài đặt tài khoản</Text><Menu icon={<UserRound size={20} />} label="Thông tin cá nhân" onPress={openEditor} /><Menu icon={<LockKeyhole size={20} />} label="Quyền riêng tư & Quản lý dữ liệu" onPress={() => undefined} /><Pressable accessibilityRole="button" onPress={() => void logout()} style={styles.logout}><Text style={styles.logoutText}>Đăng xuất</Text><ChevronRight color="#B42318" size={20} /></Pressable>
    </View> : null}
    <Modal animationType="fade" transparent visible={editing} onRequestClose={() => setEditing(false)}>
      <View style={styles.modalBackdrop}><View style={styles.modalCard}><Text style={styles.modalTitle}>Chỉnh sửa hồ sơ</Text><View style={styles.avatar}><Text style={styles.initial}>{(draftName || displayName).slice(0, 1).toUpperCase()}</Text></View><AppButton disabled label="Đổi ảnh (chưa khả dụng)" onPress={() => undefined} variant="soft" /><Text style={styles.avatarHint}>Tải ảnh đại diện sẽ được bật khi media storage được phê duyệt.</Text><TextField label="Tên hiển thị" onChangeText={setDraftName} value={draftName} /><View style={styles.modalActions}><AppButton label="Hủy" onPress={() => setEditing(false)} variant="outline" /><AppButton label="Lưu thay đổi" loading={saving} onPress={() => void save()} /></View></View></View>
    </Modal>
  </AppScreen>;
}
function Menu({ icon, label, onPress }: { icon: React.ReactNode; label: string; onPress: () => void }) { return <Pressable accessibilityRole="button" onPress={onPress} style={styles.menu}><View style={styles.menuLeft}>{icon}<Text style={styles.menuText}>{label}</Text></View><ChevronRight color="#687087" size={20} /></Pressable>; }
