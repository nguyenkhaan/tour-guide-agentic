import { useCallback, useEffect, useRef, useState } from "react";
import { Modal, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { Plus, Tag, Trash2, X } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError } from "../../../api/client/errors";
import type { TourGuideApi, UserProfile } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState } from "../../../components/AsyncState";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { TextField } from "../../../components/FormControls";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { materialIcon } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useUiLanguage } from "../../../config/uiLanguage";
import { useAuth } from "../../auth/AuthContext";
import { DemoSurfaceCatalog } from "../../demo/components/DemoSurfaceCatalog";
import { SettingsBadge, SettingsGroup, SettingsRow } from "../components/SettingsRow";
import { localeLabel, preferenceGroupLabel, preferenceValueLabel } from "../profileCopy";
import { preferenceStyles, styles } from "./ProfileScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "Profile">;
const LogoutIcon = materialIcon("logout");

export function ProfileScreen({ navigation }: Props) {
  const { api, identity, logout, memoryApi } = useAuth();
  const { language, setLanguage } = useUiLanguage();
  const [state, setState] = useState<"loading" | "ready" | "unavailable" | "unauthorized">("loading");
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [editing, setEditing] = useState(false);
  const [languageError, setLanguageError] = useState<string | null>(null);
  const [savingLanguage, setSavingLanguage] = useState(false);
  const [draftName, setDraftName] = useState("");
  const [draftPreferences, setDraftPreferences] = useState<Record<string, unknown>>({});
  const [newKey, setNewKey] = useState("");
  const [valueDrafts, setValueDrafts] = useState<Record<string, string>>({});
  const [addingGroup, setAddingGroup] = useState(false);
  const [addingValueFor, setAddingValueFor] = useState<string | null>(null);
  const [draftBudget, setDraftBudget] = useState("");
  const [editorError, setEditorError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const loadVersion = useRef(0);
  const mounted = useRef(true);
  const load = useCallback(async () => {
    const version = ++loadVersion.current;
    setState("loading");
    try { const nextProfile = await api.getProfile(); if (mounted.current && version === loadVersion.current) { setProfile(nextProfile); setLanguage(nextProfile.locale === "en" ? "en" : "vi"); setState("ready"); } }
    catch (error) { if (mounted.current && version === loadVersion.current) setState(asApiClientError(error).kind === "unauthorized" ? "unauthorized" : "unavailable"); }
  }, [api, setLanguage]);
  useEffect(() => { mounted.current = true; void load(); return () => { mounted.current = false; loadVersion.current++; }; }, [load]);
  const stats = useProfileStats(state === "ready" ? api : null, memoryApi);
  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "profile");
  const openEditor = () => {
    setDraftName(profile?.display_name ?? identity?.display_name ?? "");
    setDraftPreferences(profile?.preferences_json ?? {});
    setNewKey(""); setValueDrafts({}); setAddingGroup(false); setAddingValueFor(null);
    setDraftBudget(profile?.default_budget_vnd?.toString() ?? "");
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
      const nextProfile = await api.updateProfile({ display_name: draftName.trim() || null, preferences_json: preferences, default_budget_vnd: budget.value });
      setProfile(nextProfile);
      setEditing(false);
    } catch {
      setEditorError(language === "en" ? "Could not save personal information. Please try again." : "Không thể lưu thông tin cá nhân. Hãy thử lại.");
    } finally { setSaving(false); }
  };
  /** Inline VI/EN segmented control: saves immediately, keeps the old value on failure. */
  const saveLanguage = async (locale: "vi" | "en") => {
    if (savingLanguage || profile?.locale === locale) return;
    setSavingLanguage(true); setLanguageError(null);
    try { const nextProfile = await api.updateProfile({ locale }); if (mounted.current) { setProfile(nextProfile); setLanguage(nextProfile.locale === "en" ? "en" : "vi"); } }
    catch { if (mounted.current) setLanguageError(language === "en" ? "Could not save the language. Please try again." : "Không thể lưu ngôn ngữ. Hãy thử lại."); }
    finally { if (mounted.current) setSavingLanguage(false); }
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
  const displayName = profile?.display_name || identity?.display_name || (language === "en" ? "Traveler" : "Khách du lịch");
  const budget = profile?.default_budget_vnd;

  const currentLocale = profile ? (profile.locale === "en" ? "en" : "vi") : language;
  const profileLoaded = state === "ready" && profile !== null;
  return <AppScreen footer={<BottomNavigator activeTab="profile" onSelect={selectTab} />}>
    <ScreenHeader
      right={state === "ready" ? <Pressable accessibilityLabel={language === "en" ? "Personal information" : "Thông tin cá nhân"} accessibilityRole="button" hitSlop={4} onPress={openEditor} style={styles.headerHit}>
        <View style={styles.iconButton}><MaterialIcons color={tokens.color.inkSoft} name="settings" size={22} /></View>
      </Pressable> : undefined}
      title={language === "en" ? "Profile" : "Hồ sơ"}
      variant="large"
    />
    {state === "unavailable" ? <RetryState title={language === "en" ? "Could not load profile" : "Không thể tải hồ sơ"} message={language === "en" ? "The service is temporarily unavailable." : "Dịch vụ tạm thời không khả dụng."} onRetry={() => void load()} /> : null}
    {state === "unauthorized" ? <RetryState title={language === "en" ? "Sign in required" : "Cần đăng nhập"} message={language === "en" ? "Your session has expired." : "Phiên đăng nhập đã hết hạn."} actionLabel={language === "en" ? "Sign out" : "Đăng xuất"} onRetry={() => void logout()} /> : null}
    {/* Static parts (identity from the session, menu rows, sign-out) render while the profile loads. */}
    {state === "ready" || state === "loading" ? <>
      {/* `.id-card`: blue gradient identity card with glass stats */}
      <View style={styles.profileCard}>
        <MaterialIcons color="rgba(255,255,255,0.08)" name="travel-explore" size={160} style={styles.deco} />
        <View style={styles.identityRow}>
          <View style={styles.avatar}><Text style={styles.initial}>{initialOf(displayName)}</Text></View>
          <View style={styles.identityCopy}>
            <Text numberOfLines={1} style={styles.name}>{displayName}</Text>
            <Text numberOfLines={1} style={styles.email}>{identity?.email ?? (language === "en" ? "Email unavailable" : "Email chưa khả dụng")}</Text>
          </View>
          <Pressable accessibilityLabel={language === "en" ? "Edit personal information" : "Sửa thông tin cá nhân"} accessibilityRole="button" accessibilityState={{ disabled: !profileLoaded }} disabled={!profileLoaded} hitSlop={4} onPress={openEditor} style={[styles.headerHit, !profileLoaded && styles.dimmed]}>
            <View style={styles.glassButton}><MaterialIcons color={tokens.color.white} name="edit" size={20} /></View>
          </Pressable>
        </View>
        <View style={styles.stats}>
          <ProfileStat label={language === "en" ? "trips" : "chuyến đi"} value={stats.trips} />
          <ProfileStat label={language === "en" ? "preferences" : "sở thích"} value={stats.memories} />
          <ProfileStat label={language === "en" ? "destinations" : "điểm đến"} value={stats.destinations} />
        </View>
      </View>

      <Text style={styles.groupTitle}>{(language === "en" ? "Personalization" : "Cá nhân hóa").toUpperCase()}</Text>
      <SettingsGroup>
        <SettingsRow badge={stats.memories != null ? <SettingsBadge label={String(stats.memories)} /> : undefined} caption={language === "en" ? "What your assistant remembers for future trips" : "Điều trợ lý ghi nhớ cho chuyến sau"} first icon="psychology" label={language === "en" ? "Saved preferences" : "Sở thích đã ghi nhớ"} onPress={() => navigation.navigate("MemoryList")} />
        <SettingsRow caption={!profileLoaded ? (language === "en" ? "Loading…" : "Đang tải…") : budget != null ? `${budget.toLocaleString(language === "en" ? "en-US" : "vi-VN")} ₫ / ${language === "en" ? "trip" : "chuyến"}` : language === "en" ? "No budget set" : "Chưa đặt ngân sách"} icon="account-balance-wallet" label={language === "en" ? "Default budget" : "Ngân sách mặc định"} onPress={profileLoaded ? openEditor : undefined} tone="ok" />
        <SettingsRow
          accessibilityLabel={`${language === "en" ? "Current language" : "Ngôn ngữ hiện tại"}: ${localeLabel(profile?.locale)}`}
          icon="translate"
          label={language === "en" ? "Language" : "Ngôn ngữ"}
          right={<View accessibilityRole="radiogroup" style={styles.seg}>
            {(["vi", "en"] as const).map((locale) => {
              const on = currentLocale === locale;
              return <Pressable accessibilityLabel={locale === "vi" ? "Tiếng Việt" : "English"} accessibilityRole="radio" accessibilityState={{ checked: on, disabled: savingLanguage || !profileLoaded }} disabled={savingLanguage || !profileLoaded} hitSlop={6} key={locale} onPress={() => void saveLanguage(locale)} style={[styles.segItem, on && styles.segItemOn]} testID={`profile-language-${locale}`}>
                <Text style={[styles.segText, on && styles.segTextOn]}>{locale.toUpperCase()}</Text>
              </Pressable>;
            })}
          </View>}
          tone="lagoon"
        />
      </SettingsGroup>
      {languageError ? <Text accessibilityRole="alert" style={styles.inlineError}>{languageError}</Text> : null}

      <Text style={styles.groupTitle}>{(language === "en" ? "Privacy & transparency" : "Bảo mật & minh bạch").toUpperCase()}</Text>
      <SettingsGroup>
        <SettingsRow caption={language === "en" ? "Location, consent and data" : "Vị trí, đồng ý và dữ liệu"} first icon="verified-user" label={language === "en" ? "Privacy" : "Quyền riêng tư"} onPress={() => navigation.navigate("PrivacyCenter")} />
        <SettingsRow caption={language === "en" ? "Steps taken by your assistant" : "Các bước trợ lý đã thực hiện"} icon="timeline" label={language === "en" ? "System transparency" : "Minh bạch hệ thống"} onPress={() => navigation.navigate("TraceSummary")} tone="mist" />
        <DemoSurfaceCatalog onOpen={(surface) => {
          if (surface === "MemoryList" || surface === "PrivacyCenter" || surface === "TraceSummary") navigation.navigate(surface);
        }} />
      </SettingsGroup>

      <AppButton icon={LogoutIcon} label={language === "en" ? "Sign out" : "Đăng xuất"} onPress={() => void logout()} style={styles.logout} variant="dangerOutline" />
    </> : null}

    <Modal animationType="fade" transparent visible={editing} onRequestClose={() => setEditing(false)}>
      <View style={styles.modalBackdrop}>
        <ScrollView contentContainerStyle={styles.modalCard} keyboardShouldPersistTaps="handled" style={styles.modalScroll}>
          <View style={styles.modalHeader}>
            <Text accessibilityRole="header" style={styles.modalTitle}>{language === "en" ? "Personal information" : "Thông tin cá nhân"}</Text>
            <Pressable accessibilityLabel={language === "en" ? "Close" : "Đóng"} accessibilityRole="button" hitSlop={12} onPress={() => setEditing(false)} style={styles.closeButton}><X color={tokens.color.text} size={20} /></Pressable>
          </View>
          <View style={[styles.avatar, styles.modalAvatar]}><Text style={styles.initial}>{initialOf(draftName || displayName)}</Text></View>
          <TextField containerStyle={styles.fullWidth} label={language === "en" ? "Display name" : "Tên hiển thị"} onChangeText={setDraftName} value={draftName} />
          <TextField containerStyle={styles.fullWidth} keyboardType="number-pad" label={language === "en" ? "Default budget (VND)" : "Ngân sách mặc định (VND)"} onChangeText={setDraftBudget} placeholder={language === "en" ? "Example: 5000000" : "Ví dụ: 5000000"} value={draftBudget} />
          <View style={styles.fullWidth}>
            <View style={styles.fieldLabelRow}><Tag color={tokens.color.primary} size={16} /><Text style={styles.fieldLabel}>{language === "en" ? "Preferences" : "Sở thích"}</Text></View>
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
            <AppButton fullWidth={false} label={language === "en" ? "Cancel" : "Hủy"} onPress={() => setEditing(false)} style={styles.modalAction} variant="outline" />
            <AppButton fullWidth={false} label={language === "en" ? "Save changes" : "Lưu thay đổi"} loading={saving} onPress={() => void save()} style={styles.modalAction} />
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

/** `undefined` while loading (skeleton), `null` when it could not be loaded ("—"), else the count. */
type CountState = number | null | undefined;

/** `.id-stats` cell; `—` when the count could not be loaded (never a guessed zero). */
function ProfileStat({ label, value }: { label: string; value: CountState }) {
  return <View style={styles.stat}>
    {value === undefined
      ? <View accessibilityLabel="Đang tải" style={styles.statSkeleton} />
      : <Text style={styles.statValue}>{value === null ? "—" : String(value)}</Text>}
    <Text style={styles.statLabel}>{label}</Text>
  </View>;
}

/** Counts for the profile card: trips, saved memories and distinct trip destinations. */
function useProfileStats(
  api: Pick<TourGuideApi, "listTrips"> | null,
  memoryApi: { listMemory?: (query?: { cursor?: string }) => Promise<{ items: unknown[]; has_more: boolean; next_cursor?: string | null }> } | null | undefined
) {
  const [stats, setStats] = useState<{ trips: CountState; memories: CountState; destinations: CountState }>({ trips: undefined, memories: undefined, destinations: undefined });
  useEffect(() => {
    if (!api) return undefined;
    let active = true;
    // A client without a counting endpoint shows "—" instead of an endless skeleton.
    if (typeof api.listTrips !== "function") setStats((current) => ({ ...current, trips: null, destinations: null }));
    if (typeof memoryApi?.listMemory !== "function") setStats((current) => ({ ...current, memories: null }));
    if (typeof api.listTrips === "function") void (async () => {
      try {
        const destinations = new Set<string>();
        let trips = 0;
        let cursor: string | undefined;
        const seen = new Set<string>();
        do {
          const page = await api.listTrips(cursor ? { cursor } : undefined);
          trips += page.items.length;
          page.items.forEach((trip) => { if (trip.destination_id) destinations.add(trip.destination_id); });
          cursor = page.next_cursor ?? undefined;
          if (cursor && seen.has(cursor)) break;
          if (cursor) seen.add(cursor);
        } while (cursor);
        if (active) setStats((current) => ({ ...current, trips, destinations: destinations.size }));
      } catch { if (active) setStats((current) => ({ ...current, trips: null, destinations: null })); }
    })();
    void (async () => {
      if (typeof memoryApi?.listMemory !== "function") return;
      try {
        let count = 0;
        let cursor: string | undefined;
        const seen = new Set<string>();
        do {
          const page = await memoryApi.listMemory(cursor ? { cursor } : {});
          count += page.items.length;
          cursor = page.has_more ? page.next_cursor ?? undefined : undefined;
          if (cursor && seen.has(cursor)) break;
          if (cursor) seen.add(cursor);
        } while (cursor);
        if (active) setStats((current) => ({ ...current, memories: count }));
      } catch { if (active) setStats((current) => ({ ...current, memories: null })); }
    })();
    return () => { active = false; };
  }, [api, memoryApi]);
  return stats;
}
