import { useCallback, useEffect, useState } from "react";
import { Modal, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import { LogOut, Mail, Plus, Settings, Tag, Trash2, UserRound, X } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../../api/client/errors";
import type { UserProfile } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { ChoiceChip, TextField } from "../../../components/FormControls";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { DemoSurfaceCatalog } from "../../demo/components/DemoSurfaceCatalog";
import { localeLabel, LOCALE_OPTIONS, preferenceGroupLabel, preferenceValueLabel } from "../profileCopy";
import { preferenceStyles, styles } from "./ProfileScreen.styles";
import { SettingsRow } from "../components/SettingsRow";

type Props = NativeStackScreenProps<RootStackParamList, "Profile">;

export function ProfileScreen({ navigation }: Props) {
  const { api, identity, logout } = useAuth();
  const [state, setState] = useState<"loading" | "ready" | "unavailable" | "unauthorized">("loading");
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [editing, setEditing] = useState(false);
  const [draftName, setDraftName] = useState("");
  const [draftPreferences, setDraftPreferences] = useState<Record<string, unknown>>({});
  const [newKey, setNewKey] = useState("");
  const [valueDrafts, setValueDrafts] = useState<Record<string, string>>({});
  const [addingGroup, setAddingGroup] = useState(false);
  const [addingValueFor, setAddingValueFor] = useState<string | null>(null);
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
  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "profile");
  const openEditor = () => {
    setDraftName(profile?.display_name ?? identity?.display_name ?? "");
    setDraftPreferences(profile?.preferences_json ?? {});
    setNewKey(""); setValueDrafts({}); setAddingGroup(false); setAddingValueFor(null);
    setDraftBudget(profile?.default_budget_vnd?.toString() ?? "");
    setDraftLocale(profile?.locale ?? "");
    setEditorError(null);
    setEditing(true);
  };
  const save = async () => {
    const pendingValue = addingValueFor ? (valueDrafts[addingValueFor] ?? "").trim() : "";
    const preferencesToSave = { ...draftPreferences };
    if (addingValueFor && pendingValue && Object.hasOwn(preferencesToSave, addingValueFor)) {
      const existing = preferencesToSave[addingValueFor];
      preferencesToSave[addingValueFor] = [...(Array.isArray(existing) ? existing : [existing]), pendingValue];
    }
    const preferences = Object.fromEntries(Object.entries(preferencesToSave).filter(([, value]) => !Array.isArray(value) || value.length > 0));
    const budget = parseBudget(draftBudget);
    if (!budget.ok) { setEditorError(budget.error); return; }

    setSaving(true);
    setEditorError(null);
    try {
      const nextProfile = await api.updateProfile({ display_name: draftName.trim() || null, preferences_json: preferences, default_budget_vnd: budget.value, locale: draftLocale.trim() || null });
      setProfile(nextProfile);
      setEditing(false);
    } catch {
      setEditorError("Không thể lưu thông tin cá nhân. Hãy thử lại.");
    } finally { setSaving(false); }
  };
  const commitValue = (key: string, text: string) => {
    const value = text.trim();
    if (value) setDraftPreferences((current) => {
      if (!(key in current)) return current;
      const existing = current[key];
      return { ...current, [key]: [...(Array.isArray(existing) ? existing : [existing]), value] };
    });
    setValueDrafts((current) => ({ ...current, [key]: "" }));
    setAddingValueFor(null);
  };
  const commitGroup = (text: string) => {
    const key = text.trim();
    if (key && Object.hasOwn(draftPreferences, key)) setEditorError("Nhóm sở thích này đã tồn tại.");
    else if (key) { setDraftPreferences((current) => ({ ...current, [key]: [] })); setEditorError(null); }
    setNewKey("");
    setAddingGroup(false);
  };
  const displayName = profile?.display_name || identity?.display_name || "Khách du lịch";
  const budget = profile?.default_budget_vnd;

  return <AppScreen footer={<BottomNavigator activeTab="profile" onSelect={selectTab} />} scroll={false}>
    <ScreenHeader title="Tài khoản" />
    <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
      {state === "loading" ? <ScreenLoader label="Đang tải hồ sơ…" /> : null}
      {state === "unavailable" ? <RetryState title="Không thể tải hồ sơ" message="Dịch vụ tạm thời không khả dụng." onRetry={() => void load()} /> : null}
      {state === "unauthorized" ? <RetryState title="Cần đăng nhập" message="Phiên đăng nhập đã hết hạn." actionLabel="Đăng xuất" onRetry={() => void logout()} /> : null}
      {state === "ready" ? <>
        <View style={styles.profileCard}>
          <View style={styles.identityRow}>
            <View style={styles.avatar}><Text style={styles.initial}>{initialOf(displayName)}</Text></View>
            <View style={styles.identityCopy}>
              <Text numberOfLines={1} style={styles.name}>{displayName}</Text>
              <View style={styles.factRow}><Mail color={tokens.color.muted} size={14} /><Text numberOfLines={1} style={styles.factText}>{identity?.email ?? "Email chưa khả dụng"}</Text></View>
            </View>
          </View>
          <View style={styles.facts}>
            <View style={styles.factChip}><featureIcons.language color={tokens.color.primary} size={14} /><Text numberOfLines={1} style={styles.factChipText}>{localeLabel(profile?.locale)}</Text></View>
            <View style={styles.factChip}><featureIcons.budget color={tokens.color.primary} size={14} /><Text numberOfLines={1} style={styles.factChipText}>{budget != null ? `${budget.toLocaleString("vi-VN")} ₫ / chuyến` : "Chưa đặt ngân sách"}</Text></View>
          </View>
          <AppButton label="Chỉnh sửa hồ sơ" onPress={openEditor} variant="outline" />
        </View>

        <View style={styles.section}>
          <SectionHeader Icon={Settings} title="Cài đặt tài khoản" />
          <View style={styles.group}>
            <SettingsRow Icon={UserRound} caption="Tên, ngôn ngữ, ngân sách và sở thích" label="Thông tin cá nhân" onPress={openEditor} />
            <View style={styles.divider} />
            <SettingsRow Icon={featureIcons.memory} caption="Những điều trợ lý ghi nhớ cho chuyến sau" label="Sở thích đã ghi nhớ" onPress={() => navigation.navigate("MemoryList")} tone="accent" />
            <View style={styles.divider} />
            <SettingsRow Icon={featureIcons.privacy} caption="Vị trí, đồng ý và xóa dữ liệu" label="Quyền riêng tư & dữ liệu" onPress={() => navigation.navigate("PrivacyCenter")} tone="success" />
          </View>
        </View>

        <View style={styles.section}>
          <SectionHeader Icon={featureIcons.review} title="Minh bạch hệ thống" />
          <View style={styles.group}>
            <SettingsRow Icon={featureIcons.trace} caption="Các bước trợ lý đã lập lịch, kiểm tra và cảnh báo" label="Tiến trình xử lý (trace)" onPress={() => navigation.navigate("TraceSummary")} tone="info" />
          </View>
          <DemoSurfaceCatalog onOpen={(surface) => {
            if (surface === "MemoryList" || surface === "PrivacyCenter" || surface === "TraceSummary") navigation.navigate(surface);
          }} />
        </View>

        <View style={styles.group}>
          <SettingsRow Icon={LogOut} danger label="Đăng xuất" onPress={() => void logout()} />
        </View>
      </> : null}
    </ScrollView>

    <Modal animationType="fade" transparent visible={editing} onRequestClose={() => setEditing(false)}>
      <View style={styles.modalBackdrop}>
        <ScrollView contentContainerStyle={styles.modalCard} keyboardShouldPersistTaps="handled" style={styles.modalScroll}>
          <View style={styles.modalHeader}>
            <Text accessibilityRole="header" style={styles.modalTitle}>Thông tin cá nhân</Text>
            <Pressable accessibilityLabel="Đóng" accessibilityRole="button" hitSlop={12} onPress={() => setEditing(false)} style={styles.closeButton}><X color={tokens.color.text} size={20} /></Pressable>
          </View>
          <View style={styles.avatar}><Text style={styles.initial}>{initialOf(draftName || displayName)}</Text></View>
          <TextField containerStyle={styles.fullWidth} label="Tên hiển thị" onChangeText={setDraftName} value={draftName} />
          <TextField containerStyle={styles.fullWidth} keyboardType="number-pad" label="Ngân sách mặc định (VND)" onChangeText={setDraftBudget} placeholder="Ví dụ: 5000000" value={draftBudget} />
          <View accessibilityLabel="Ngôn ngữ" style={styles.localeField}>
            <View style={styles.fieldLabelRow}><featureIcons.language color={tokens.color.primary} size={16} /><Text style={styles.fieldLabel}>Ngôn ngữ</Text></View>
            <View style={styles.localeOptions}>
              {LOCALE_OPTIONS.map((option) => <ChoiceChip key={option.value} label={option.label} onPress={() => setDraftLocale(option.value)} selected={draftLocale === option.value} />)}
            </View>
          </View>
          <View style={styles.fullWidth}>
            <View style={styles.fieldLabelRow}><Tag color={tokens.color.primary} size={16} /><Text style={styles.fieldLabel}>Sở thích</Text></View>
            {Object.entries(draftPreferences).map(([key, value]) => {
              const values = Array.isArray(value) ? value : [value];
              const group = preferenceGroupLabel(key);
              return <View key={key} style={preferenceStyles.group}>
                <View style={preferenceStyles.groupHeader}>
                  <Text numberOfLines={1} style={preferenceStyles.key}>{group}</Text>
                  <Pressable accessibilityLabel={`Xóa nhóm ${group}`} accessibilityRole="button" hitSlop={12} onPress={() => setDraftPreferences((current) => { const next = { ...current }; delete next[key]; return next; })} style={preferenceStyles.iconButton}>
                    <Trash2 color={tokens.color.danger} size={16} />
                  </Pressable>
                </View>
                <View style={preferenceStyles.badges}>
                  {values.map((item, index) => {
                    const text = preferenceValueLabel(item);
                    return <Pressable key={index} accessibilityLabel={`Xóa ${text} khỏi ${group}`} accessibilityRole="button" onPress={() => setDraftPreferences((current) => ({ ...current, [key]: values.filter((_, i) => i !== index) }))} style={preferenceStyles.badge}>
                      <Text numberOfLines={1} style={preferenceStyles.badgeText}>{text}</Text>
                      <X color={tokens.color.primary} size={14} />
                    </Pressable>;
                  })}
                  {addingValueFor === key
                    ? <TextInput accessibilityLabel={`Thêm giá trị cho ${group}`} autoFocus onChangeText={(text) => setValueDrafts((current) => ({ ...current, [key]: text }))} onEndEditing={(event) => commitValue(key, event.nativeEvent.text)} placeholder="Giá trị" placeholderTextColor={tokens.color.muted} returnKeyType="done" style={preferenceStyles.inlineInput} value={valueDrafts[key] ?? ""} />
                    : <Pressable accessibilityLabel={`Thêm giá trị cho ${group}`} accessibilityRole="button" onPress={() => setAddingValueFor(key)} style={preferenceStyles.addValue}><Plus color={tokens.color.primary} size={14} /><Text style={preferenceStyles.addValueText}>Thêm</Text></Pressable>}
                </View>
              </View>;
            })}
            {addingGroup
              ? <TextInput accessibilityLabel="Tên nhóm sở thích" autoFocus onChangeText={setNewKey} onEndEditing={(event) => commitGroup(event.nativeEvent.text)} placeholder="Tên nhóm sở thích" placeholderTextColor={tokens.color.muted} returnKeyType="done" style={preferenceStyles.groupInput} value={newKey} />
              : <Pressable accessibilityLabel="Thêm nhóm sở thích" accessibilityRole="button" onPress={() => setAddingGroup(true)} style={preferenceStyles.addGroup}><Plus color={tokens.color.primary} size={18} /><Text style={preferenceStyles.addValueText}>Thêm nhóm sở thích</Text></Pressable>}
          </View>
          {editorError ? <Text accessibilityRole="alert" style={styles.editorError}>{editorError}</Text> : null}
          <View style={styles.modalActions}>
            <AppButton fullWidth={false} label="Hủy" onPress={() => setEditing(false)} style={styles.modalAction} variant="outline" />
            <AppButton fullWidth={false} label="Lưu thay đổi" loading={saving} onPress={() => void save()} style={styles.modalAction} />
          </View>
        </ScrollView>
      </View>
    </Modal>
  </AppScreen>;
}

function initialOf(name: string): string {
  return name.trim().slice(0, 1).toUpperCase() || "K";
}

function parseBudget(value: string): { ok: true; value: number | null } | { ok: false; error: string } {
  const trimmed = value.trim();
  if (!trimmed) return { ok: true, value: null };
  const budget = Number(trimmed);
  if (!Number.isSafeInteger(budget) || budget < 0) return { ok: false, error: "Ngân sách cần là số nguyên không âm." };
  return { ok: true, value: budget };
}
