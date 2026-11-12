import { useCallback, useEffect, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import { ChevronRight, LockKeyhole, UserRound } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../api/client/errors";
import type { UserProfile } from "../../api/client/tourGuideApi";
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
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [editing, setEditing] = useState(false);
  const [draftName, setDraftName] = useState("");
  const [draftPreferences, setDraftPreferences] = useState("");
  const [draftBudget, setDraftBudget] = useState("");
  const [draftLocale, setDraftLocale] = useState("");
  const [editorError, setEditorError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const load = useCallback(async () => {
    setState("loading");
    try { const nextProfile = await api.getProfile(); setProfile(nextProfile); setState("ready"); }
    catch (error) { setState(asApiClientError(error).kind === "unauthorized" ? "unauthorized" : "unavailable"); }
  }, [api]);
  useEffect(() => { void load(); }, [load]);
  const selectTab = (tab: FooterTab) => { if (tab === "explore") navigation.navigate("CreateTrip"); if (tab === "sessions") navigation.navigate("AgentSessions"); };
  const openEditor = () => { setDraftName(profile?.display_name ?? identity?.display_name ?? ""); setDraftPreferences(JSON.stringify(profile?.preferences_json ?? {}, null, 2)); setDraftBudget(profile?.default_budget_vnd?.toString() ?? ""); setDraftLocale(profile?.locale ?? ""); setEditorError(null); setEditing(true); };
  const save = async () => {
    const preferences = parsePreferences(draftPreferences);
    if (!preferences.ok) { setEditorError(preferences.error); return; }
    const budget = parseBudget(draftBudget);
    if (!budget.ok) { setEditorError(budget.error); return; }

    setSaving(true);
    setEditorError(null);
    try {
      const nextProfile = await api.updateProfile({ display_name: draftName.trim() || null, preferences_json: preferences.value, default_budget_vnd: budget.value, locale: draftLocale.trim() || null });
      setProfile(nextProfile);
      setEditing(false);
    } catch {
      setEditorError("Không thể lưu thông tin cá nhân. Hãy thử lại.");
    } finally { setSaving(false); }
  };
  const displayName = profile?.display_name || identity?.display_name || "Khách du lịch";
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
      <View style={styles.modalBackdrop}><ScrollView contentContainerStyle={styles.modalCard} style={styles.modalScroll}><Text style={styles.modalTitle}>Thông tin cá nhân</Text><View style={styles.avatar}><Text style={styles.initial}>{(draftName || displayName).slice(0, 1).toUpperCase()}</Text></View><AppButton disabled label="Đổi ảnh (chưa khả dụng)" onPress={() => undefined} variant="soft" /><Text style={styles.avatarHint}>Tải ảnh đại diện sẽ được bật khi media storage được phê duyệt.</Text><TextField containerStyle={styles.fullWidth} label="Tên hiển thị" onChangeText={setDraftName} value={draftName} /><TextField containerStyle={styles.fullWidth} keyboardType="number-pad" label="Ngân sách mặc định (VND)" onChangeText={setDraftBudget} placeholder="Ví dụ: 5000000" value={draftBudget} /><TextField containerStyle={styles.fullWidth} label="Địa chỉ" onChangeText={setDraftLocale} placeholder="Ví dụ: vi hoặc en" value={draftLocale} /><TextField containerStyle={styles.fullWidth} label="Sở thích (JSON)" multiline onChangeText={setDraftPreferences} placeholder='Ví dụ: {"food": true}' value={draftPreferences} />{editorError ? <Text accessibilityRole="alert" style={styles.editorError}>{editorError}</Text> : null}<View style={styles.modalActions}><AppButton label="Hủy" onPress={() => setEditing(false)} variant="outline" /><AppButton label="Lưu thay đổi" loading={saving} onPress={() => void save()} /></View></ScrollView></View>
    </Modal>
  </AppScreen>;
}
function Menu({ icon, label, onPress }: { icon: React.ReactNode; label: string; onPress: () => void }) { return <Pressable accessibilityRole="button" onPress={onPress} style={styles.menu}><View style={styles.menuLeft}>{icon}<Text style={styles.menuText}>{label}</Text></View><ChevronRight color="#687087" size={20} /></Pressable>; }

function parsePreferences(value: string): { ok: true; value: Record<string, unknown> | null } | { ok: false; error: string } {
  const trimmed = value.trim();
  if (!trimmed) return { ok: true, value: null };
  try {
    const parsed: unknown = JSON.parse(trimmed);
    if (!parsed || Array.isArray(parsed) || typeof parsed !== "object") return { ok: false, error: "Sở thích phải là một JSON object, ví dụ {\"food\": true}." };
    return { ok: true, value: parsed as Record<string, unknown> };
  } catch { return { ok: false, error: "Sở thích chưa phải JSON hợp lệ." }; }
}

function parseBudget(value: string): { ok: true; value: number | null } | { ok: false; error: string } {
  const trimmed = value.trim();
  if (!trimmed) return { ok: true, value: null };
  const budget = Number(trimmed);
  if (!Number.isSafeInteger(budget) || budget < 0) return { ok: false, error: "Ngân sách cần là số nguyên không âm." };
  return { ok: true, value: budget };
}
