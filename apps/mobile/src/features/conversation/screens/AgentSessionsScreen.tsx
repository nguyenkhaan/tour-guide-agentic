import { useCallback, useEffect, useRef, useState } from "react";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { CommonActions } from "@react-navigation/native";

import { asApiClientError, type ApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { AgentSession } from "../../../api/client/tourGuideApi";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { EmptyState, RetryState } from "../../../components/AsyncState";
import { DemoBanner } from "../../../components/DemoBanner";
import { AppButton } from "../../../components/AppButton";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SegmentedControl } from "../../../components/SegmentedControl";
import { StatusRow } from "../../../components/StatusRow";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { featureIcons, materialIcon, type MaterialIconName } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useUiLanguage } from "../../../config/uiLanguage";
import type { UiLanguage } from "../../../config/uiLanguage";
import { useAuth } from "../../auth/AuthContext";
import { actionErrorCopy, destinationLabel, isDemoFallbackKind, relativeDate } from "../conversationCopy";
import { demoSessions, isDemoId } from "../conversation.demo";
import { styles } from "./AgentSessionsScreen.styles";
import { SkeletonList } from "../../../components/Skeleton";

type Props = NativeStackScreenProps<RootStackParamList, "AgentSessions">;

function restoreErrorCopy(session: AgentSession, error: ApiClientError, action: "archive" | "restore", language: UiLanguage): string {
  // A trip keeps one active companion conversation; restoring a second one is refused (409).
  if (action === "restore" && session.kind === "trip_companion" && error.kind === "conflict") {
    return language === "en" ? "This trip already has an active companion conversation. Archive it before restoring this one." : "Chuyến đi này đang có một cuộc trò chuyện với trợ lý hành trình. Hãy lưu trữ cuộc đó trước khi khôi phục.";
  }
  return actionErrorCopy(error, action, language);
}
type Filter = "active" | "archived";
type ScreenState = "loading" | "ready" | "demo" | ApiErrorKind;

const filters: Array<{ id: Filter; label: string }> = [
  { id: "active", label: "Đang hoạt động" },
  { id: "archived", label: "Đã lưu trữ" }
];

const UNDO_VISIBLE_MS = 8000;
const InboxIcon = materialIcon("inbox");
const UnarchiveIcon = materialIcon("unarchive");
const SaveIcon = materialIcon("check");
const TITLE_MAX_LENGTH = 255;

// Backend maximum page size: fewer sequential requests for long session lists.
const SESSION_PAGE_LIMIT = 100;
const FOCUS_REFETCH_GAP_MS = 1000;

export function AgentSessionsScreen({ navigation }: Props) {
  const { api, logout } = useAuth();
  const { language } = useUiLanguage();
  const [filter, setFilter] = useState<Filter>("active");
  const [sessions, setSessions] = useState<AgentSession[]>([]);
  const [state, setState] = useState<ScreenState>("loading");
  const [actionError, setActionError] = useState<string | null>(null);
  const [undo, setUndo] = useState<AgentSession | null>(null);
  const [restoreTarget, setRestoreTarget] = useState<AgentSession | null>(null);
  const [menuTarget, setMenuTarget] = useState<AgentSession | null>(null);
  const [renameTarget, setRenameTarget] = useState<AgentSession | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [renaming, setRenaming] = useState(false);
  const [renameError, setRenameError] = useState<string | null>(null);
  const request = useRef(0);
  const currentFilter = useRef(filter);
  const lastLoadAt = useRef(0);
  const showingData = useRef(false);

  /** `silent` refreshes on focus while keeping the visible list (and keeps it if the refresh fails). */
  const load = useCallback(async (silent = false) => {
    const id = ++request.current;
    lastLoadAt.current = Date.now();
    if (!silent) {
      showingData.current = false;
      setState("loading");
      setActionError(null);
    }
    try {
      const items: AgentSession[] = [];
      const seen = new Set<string>();
      let cursor: string | undefined;
      do {
        const page = await api.listAgentSessions({ status: filter, limit: SESSION_PAGE_LIMIT, ...(cursor ? { cursor } : {}) });
        if (request.current !== id) return;
        items.push(...(page.items ?? []));
        cursor = page.has_more ? page.next_cursor ?? undefined : undefined;
        if (page.has_more && (!cursor || seen.has(cursor))) throw new Error("Invalid session pagination");
        if (cursor) seen.add(cursor);
      } while (cursor);
      setSessions(items);
      setState("ready");
      showingData.current = true;
    } catch (error) {
      if (request.current !== id) return;
      const kind = asApiClientError(error).kind;
      if (silent && kind !== "unauthorized") return;
      if (kind === "unauthorized") showingData.current = false;
      if (isDemoFallbackKind(kind)) {
        setSessions(demoSessions(filter));
        setState("demo");
        showingData.current = true;
      } else setState(kind);
    }
  }, [api, filter]);
  useEffect(() => {
    void load();
    const unsubscribe = navigation.addListener?.("focus", () => {
      // The mount effect already loaded; a focus right after it is not refetched.
      if (Date.now() - lastLoadAt.current < FOCUS_REFETCH_GAP_MS) return;
      void load(showingData.current);
    });
    return () => {
      request.current++;
      unsubscribe?.();
    };
  }, [load, navigation]);

  const openChat = (params: NonNullable<RootStackParamList["NarrationChat"]>, fresh = false) => {
    const tabs = navigation.getParent?.();
    const state = tabs?.getState();
    if (tabs && state?.routeNames.includes("SessionsTab") && state.routes[state.index]?.name !== "SessionsTab") {
      tabs.dispatch(CommonActions.navigate({ name: "SessionsTab", params: { screen: "NarrationChat", params, initial: false } }));
      return;
    }
    if (fresh) navigation.push("NarrationChat", params);
    else navigation.navigate("NarrationChat", params);
  };

  const openAssistantChat = (params?: RootStackParamList["AssistantChat"], fresh = false) => {
    const tabs = navigation.getParent?.();
    const state = tabs?.getState();
    if (tabs && state?.routeNames.includes("SessionsTab") && state.routes[state.index]?.name !== "SessionsTab") {
      tabs.dispatch(CommonActions.navigate({ name: "SessionsTab", params: { screen: "AssistantChat", params, initial: false } }));
      return;
    }
    if (fresh) navigation.push("AssistantChat", params);
    else navigation.navigate("AssistantChat", params);
  };

  const openSession = (session: AgentSession) => {
    if (session.kind === "assistant_chat") {
      openAssistantChat({
        agentSessionId: session.agent_session_id,
        ...(session.title ? { title: session.title } : {})
      });
      return;
    }
    if (session.kind === "trip_companion" && session.status === "archived") {
      // The companion screen always shows the trip's active conversation.
      setActionError(language === "en" ? "Restore the conversation to reopen it." : "Khôi phục hội thoại để mở lại.");
      return;
    }
    if (session.kind === "trip_companion" && session.trip_id && session.destination_id) {
      navigation.navigate("TripCompanion", { tripId: session.trip_id, destinationId: session.destination_id });
      return;
    }
    if (session.legacy_general_chat) {
      openChat({
        chatIntent: "knowledge",
        legacyGeneralChat: true,
        agentSessionId: session.agent_session_id,
        title: session.title ?? "Trợ lý du lịch",
        ...(session.destination_id ? { destinationId: session.destination_id } : {})
      });
      return;
    }
    if (session.trip_id && session.destination_id && session.status === "active") {
      navigation.navigate("TripAssistant", { tripId: session.trip_id, destinationId: session.destination_id, agentSessionId: session.agent_session_id });
      return;
    }
    openChat({
      chatIntent: "knowledge",
      agentSessionId: session.agent_session_id,
      title: session.title ?? "Hỏi đáp địa điểm",
      ...(session.destination_id ? { destinationId: session.destination_id } : {})
    });
  };

  const create = () => openAssistantChat(undefined, true);

  const setStatus = async (session: AgentSession, status: Filter) => {
    setActionError(null);
    const removeFromView = status !== filter;
    if (state === "demo" || isDemoId(session.agent_session_id)) {
      setSessions((current) => current.filter((item) => item.agent_session_id !== session.agent_session_id));
      setUndo(status === "archived" ? session : null);
      return;
    }
    try {
      const item = await api.updateAgentSession(session.agent_session_id, { status });
      if (currentFilter.current !== filter) return;
      setSessions((current) => removeFromView ? current.filter((x) => x.agent_session_id !== item.agent_session_id) : current.map((x) => x.agent_session_id === item.agent_session_id ? item : x));
      setUndo(status === "archived" ? item : null);
    } catch (error) {
      if (currentFilter.current !== filter) return;
      setActionError(restoreErrorCopy(session, asApiClientError(error), status === "archived" ? "archive" : "restore", language));
    }
  };

  const undoArchive = async () => {
    const session = undo;
    setUndo(null);
    if (!session) return;
    if (state === "demo" || isDemoId(session.agent_session_id)) { setSessions((current) => [session, ...current]); return; }
    try {
      const item = await api.updateAgentSession(session.agent_session_id, { status: "active" });
      if (currentFilter.current === "active") setSessions((current) => [item, ...current.filter((x) => x.agent_session_id !== item.agent_session_id)]);
    } catch (error) {
      setActionError(restoreErrorCopy(session, asApiClientError(error), "restore", language));
    }
  };

  // The floating snackbar dismisses itself; undo stays available until then.
  useEffect(() => {
    if (!undo) return;
    const timer = setTimeout(() => setUndo(null), UNDO_VISIBLE_MS);
    return () => clearTimeout(timer);
  }, [undo]);

  const openRename = (session: AgentSession) => {
    setMenuTarget(null);
    setRenameError(null);
    // Prefill only a real user title, never the kind label used as a fallback.
    setRenameDraft(session.title && session.title !== sessionKindLabel(session, "vi") && session.title !== sessionKindLabel(session, "en") ? session.title : "");
    setRenameTarget(session);
  };

  const saveRename = async () => {
    const session = renameTarget;
    const title = renameDraft.trim();
    if (!session || !title || renaming) return;
    if (state === "demo" || isDemoId(session.agent_session_id)) {
      setSessions((current) => current.map((item) => item.agent_session_id === session.agent_session_id ? { ...item, title } : item));
      setRenameTarget(null);
      return;
    }
    setRenaming(true);
    setRenameError(null);
    try {
      const item = await api.updateAgentSession(session.agent_session_id, { title });
      setSessions((current) => current.map((x) => x.agent_session_id === item.agent_session_id ? item : x));
      setRenameTarget(null);
    } catch (error) {
      const kind = asApiClientError(error).kind;
      setRenameError(language === "en"
        ? (kind === "conflict" ? "This conversation changed. Refresh the list and try again." : "Could not rename the conversation. Please try again.")
        : (kind === "conflict" ? "Hội thoại đã thay đổi. Hãy tải lại danh sách rồi thử lại." : "Chưa đổi được tên hội thoại. Hãy thử lại."));
    } finally {
      setRenaming(false);
    }
  };

  const confirmRestore = () => {
    const session = restoreTarget;
    setRestoreTarget(null);
    if (session) void setStatus(session, "active");
  };

  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "sessions");
  const showList = state === "ready" || state === "demo";

  return <AppScreen footer={<BottomNavigator activeTab="sessions" onSelect={selectTab} />} scroll={false}>
    <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
      <ScreenHeader
        onBack={navigation.canGoBack?.() ? () => navigation.goBack() : undefined}
        subtitle={language === "en" ? "Place questions and trip assistance" : "Hỏi đáp địa điểm và đồng hành cùng chuyến đi"}
        title={language === "en" ? "Conversations" : "Hội thoại"}
        variant="large"
      />
      <View style={styles.content}>
        <SegmentedControl onChange={(next) => { request.current++; currentFilter.current = next; setUndo(null); setFilter(next); }} options={language === "en" ? [{ id: "active", label: "Active" }, { id: "archived", label: "Archived" }] : filters} value={filter} />

        {state === "demo" ? <DemoBanner actionLabel={language === "en" ? "Retry connection" : "Thử kết nối lại"} onAction={() => void load()} /> : null}
        {actionError ? <StatusRow label={actionError} variant="danger" /> : null}

        {state === "loading" ? <SkeletonList count={4} label={language === "en" ? "Loading conversations…" : "Đang tải hội thoại…"} /> : null}
        {state === "unauthorized" ? <RetryState actionLabel={language === "en" ? "Sign out" : "Đăng xuất"} message={language === "en" ? "Your session has expired." : "Phiên đăng nhập đã hết hạn."} onRetry={() => void logout()} title={language === "en" ? "Sign in required" : "Cần đăng nhập"} /> : null}
        {!showList && state !== "loading" && state !== "unauthorized" ? <RetryState message={language === "en" ? (state === "conflict" ? "The list changed. Please refresh." : "Could not load the list right now.") : (state === "conflict" ? "Danh sách đã thay đổi, hãy tải lại." : "Không thể tải danh sách lúc này.")} onRetry={() => void load()} title={language === "en" ? "Could not load conversations" : "Chưa tải được hội thoại"} /> : null}

        {showList && !sessions.length ? <EmptyState Icon={filter === "active" ? featureIcons.conversations : InboxIcon} message={language === "en" ? (filter === "active" ? "Ask about history, culture and places with sources." : "Archived conversations appear here.") : (filter === "active" ? "Bắt đầu hỏi đáp về lịch sử, văn hóa và các địa điểm với nguồn tham khảo." : "Hội thoại đã lưu trữ sẽ xuất hiện ở đây.")} title={language === "en" ? (filter === "active" ? "No conversations yet" : "No archived conversations") : (filter === "active" ? "Chưa có hội thoại" : "Chưa có hội thoại lưu trữ")} /> : null}
        {/* SES-02 `.banner.info` with touch_app; active list keeps the hint quiet */}
        {showList && sessions.length && filter === "archived" ? <View style={styles.banner}><MaterialIcons color={tokens.color.roamBlueDeep} name="touch-app" size={20} /><Text style={styles.bannerText}>{language === "en" ? "Press and hold a conversation to restore it." : "Nhấn giữ một hội thoại để khôi phục."}</Text></View> : null}
        {showList && sessions.length && filter === "active" ? <Text style={styles.hint}>{language === "en" ? "Press and hold a conversation to rename or archive it." : "Nhấn giữ một hội thoại để đổi tên hoặc lưu trữ."}</Text> : null}
        {showList ? <View style={styles.list}>{sessions.map((item) => <SessionCard key={item.agent_session_id} onOpen={() => openSession(item)} onArchive={() => void setStatus(item, "archived")} onLongPress={() => { if (item.status === "active") setMenuTarget(item); else setRestoreTarget(item); }} onRename={() => openRename(item)} session={item} />)}</View> : null}
      </View>
    </ScrollView>

    {/* `.snack` floating undo + `.fab-ext` "Hội thoại mới" */}
    <View pointerEvents="box-none" style={styles.overlay}>
      {undo ? <View accessibilityLiveRegion="polite" style={styles.snack}>
        <MaterialIcons color={tokens.color.white} name="archive" size={20} />
        <Text numberOfLines={2} style={styles.snackText}>{language === "en" ? "Conversation archived" : "Đã lưu trữ hội thoại"}</Text>
        <Pressable accessibilityRole="button" hitSlop={10} onPress={() => void undoArchive()}><Text style={styles.snackAction}>{language === "en" ? "Undo" : "Hoàn tác"}</Text></Pressable>
      </View> : null}
      <Pressable accessibilityLabel={language === "en" ? "New conversation" : "Cuộc trò chuyện mới"} accessibilityRole="button" onPress={create} style={({ pressed }) => [styles.fab, pressed && styles.pressed]} testID="sessions-create">
        <MaterialIcons color={tokens.color.white} name="add-comment" size={22} />
        <Text style={styles.fabText}>{language === "en" ? "New chat" : "Hội thoại mới"}</Text>
      </Pressable>
    </View>

    {/* Long-press actions for an active conversation */}
    <Modal animationType="slide" onRequestClose={() => setMenuTarget(null)} transparent visible={menuTarget !== null}>
      <View style={styles.sheetOverlay}>
        <Pressable accessibilityLabel={language === "en" ? "Close" : "Đóng"} accessibilityRole="button" onPress={() => setMenuTarget(null)} style={styles.sheetDismiss} />
        <View style={styles.sheet} testID="sessions-actions-sheet">
          <View style={styles.grab} />
          <Text accessibilityRole="header" numberOfLines={1} style={styles.sheetTitle}>{menuTarget ? sessionDisplayName(menuTarget, language) : ""}</Text>
          <View style={styles.menu}>
            <Pressable accessibilityRole="button" onPress={() => { if (menuTarget) openRename(menuTarget); }} style={({ pressed }) => [styles.menuRow, pressed && styles.pressed]} testID="sessions-action-rename">
              <View style={[styles.menuIcon, styles.iconBlue]}><MaterialIcons color={tokens.color.roamBlue} name="edit" size={20} /></View>
              <View style={styles.cardCopy}>
                <Text style={styles.menuTitle}>{language === "en" ? "Rename" : "Đổi tên"}</Text>
                <Text style={styles.menuCaption}>{language === "en" ? "Give it a name you will recognise" : "Đặt tên dễ nhớ cho hội thoại"}</Text>
              </View>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => { const session = menuTarget; setMenuTarget(null); if (session) void setStatus(session, "archived"); }} style={({ pressed }) => [styles.menuRow, pressed && styles.pressed]} testID="sessions-action-archive">
              <View style={[styles.menuIcon, styles.iconMist]}><MaterialIcons color={tokens.color.slate} name="archive" size={20} /></View>
              <View style={styles.cardCopy}>
                <Text style={styles.menuTitle}>{language === "en" ? "Archive" : "Lưu trữ"}</Text>
                <Text style={styles.menuCaption}>{language === "en" ? "Move it to Archived; you can restore it later" : "Chuyển sang mục Đã lưu trữ, có thể khôi phục sau"}</Text>
              </View>
            </Pressable>
          </View>
          <AppButton label={language === "en" ? "Cancel" : "Hủy"} onPress={() => setMenuTarget(null)} style={styles.menuCancel} variant="outline" />
        </View>
      </View>
    </Modal>

    {/* Rename bottom sheet */}
    <Modal animationType="slide" onRequestClose={() => setRenameTarget(null)} transparent visible={renameTarget !== null}>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.sheetOverlay}>
        <Pressable accessibilityLabel={language === "en" ? "Close" : "Đóng"} accessibilityRole="button" onPress={() => setRenameTarget(null)} style={styles.sheetDismiss} />
        <View style={styles.sheet} testID="sessions-rename-sheet">
          <View style={styles.grab} />
          <Text accessibilityRole="header" style={styles.sheetTitle}>{language === "en" ? "Rename conversation" : "Đổi tên hội thoại"}</Text>
          <TextInput
            accessibilityLabel={language === "en" ? "Conversation name" : "Tên hội thoại"}
            autoFocus
            maxLength={TITLE_MAX_LENGTH}
            onChangeText={(value) => { setRenameDraft(value); setRenameError(null); }}
            onSubmitEditing={() => void saveRename()}
            placeholder={language === "en" ? "For example: Da Lat in December" : "Ví dụ: Đà Lạt tháng 12"}
            placeholderTextColor={tokens.color.slateMuted}
            returnKeyType="done"
            style={styles.input}
            testID="sessions-rename-input"
            value={renameDraft}
          />
          {renameDraft.length > TITLE_MAX_LENGTH - 40 ? <Text style={styles.counter}>{`${renameDraft.length}/${TITLE_MAX_LENGTH}`}</Text> : null}
          {renameError ? <Text accessibilityRole="alert" style={styles.renameError}>{renameError}</Text> : null}
          <View style={styles.sheetActions}>
            <AppButton disabled={!renameDraft.trim()} icon={SaveIcon} label={language === "en" ? "Save name" : "Lưu tên"} loading={renaming} onPress={() => void saveRename()} testID="sessions-rename-save" />
            <AppButton disabled={renaming} label={language === "en" ? "Cancel" : "Hủy"} onPress={() => setRenameTarget(null)} variant="outline" />
          </View>
        </View>
      </KeyboardAvoidingView>
    </Modal>

    {/* SES-02 restore confirmation bottom sheet */}
    <Modal animationType="slide" onRequestClose={() => setRestoreTarget(null)} transparent visible={restoreTarget !== null}>
      <View style={styles.sheetOverlay}>
        <Pressable accessibilityLabel={language === "en" ? "Close" : "Đóng"} accessibilityRole="button" onPress={() => setRestoreTarget(null)} style={styles.sheetDismiss} />
        <View style={styles.sheet} testID="sessions-restore-sheet">
          <View style={styles.grab} />
          <Text accessibilityRole="header" style={styles.sheetTitle}>{language === "en" ? "Restore conversation?" : "Khôi phục hội thoại?"}</Text>
          <Text style={styles.sheetBody}>{language === "en" ? "It moves back to Active so you can open it again." : "Hội thoại sẽ quay về mục Đang hoạt động để bạn mở lại."}</Text>
          <View style={styles.sheetActions}>
            <AppButton icon={UnarchiveIcon} label={language === "en" ? "Restore conversation" : "Khôi phục hội thoại"} onPress={confirmRestore} testID="sessions-restore-confirm" />
            <AppButton label={language === "en" ? "Cancel" : "Hủy"} onPress={() => setRestoreTarget(null)} variant="outline" />
          </View>
        </View>
      </View>
    </Modal>
  </AppScreen>;
}

function sessionKindLabel(session: AgentSession, language: UiLanguage = "vi"): string {
  if (session.kind === "assistant_chat") return language === "en" ? "Travel assistant" : "Trợ lý du lịch";
  if (session.kind === "trip_companion") return language === "en" ? "Trip assistant" : "Trợ lý hành trình";
  if (session.legacy_general_chat) return language === "en" ? "Assistant (legacy)" : "Trợ lý (phiên cũ)";
  return session.trip_id ? (language === "en" ? "Questions with sources" : "Hỏi đáp có nguồn") : (language === "en" ? "Place questions" : "Hỏi đáp địa điểm");
}

/** User-given title when there is one, otherwise the kind label. */
function sessionDisplayName(session: AgentSession, language: UiLanguage): string {
  const kindLabel = sessionKindLabel(session, language);
  return session.title && session.title !== sessionKindLabel(session) && session.title !== kindLabel ? session.title : kindLabel;
}

/** Kind → `.itile` icon and tone: blue for assistants, lagoon for sourced place Q&A. */
function sessionIcon(session: AgentSession): MaterialIconName {
  if (session.kind === "trip_companion") return "smart-toy";
  if (session.kind === "assistant_chat") return "forum";
  return session.trip_id || session.destination_id ? "menu-book" : "forum";
}

function SessionCard({ session, onOpen, onLongPress, onRename, onArchive }: { session: AgentSession; onOpen: () => void; onLongPress: () => void; onRename: () => void; onArchive: () => void }) {
  const { language } = useUiLanguage();
  const active = session.status === "active";
  const kindLabel = sessionKindLabel(session, language);
  const companion = session.kind === "trip_companion";
  const generalAssistant = session.kind === "assistant_chat";
  const hasPlace = Boolean(session.trip_id || session.destination_id);
  const title = session.title && session.title !== sessionKindLabel(session) && session.title !== kindLabel ? session.title : null;
  const preview = title ?? session.summary ?? (language === "en"
    ? (companion ? "A conversation for your trip." : generalAssistant ? "General travel chat and planning." : "No summary yet.")
    : (companion ? "Trò chuyện xuyên suốt chuyến đi." : generalAssistant ? "Hỏi đáp du lịch và lên lịch trình." : "Chưa có tóm tắt."));
  const iconColor = !active ? tokens.color.slate : (companion || generalAssistant) ? tokens.color.roamBlue : tokens.color.lagoonInk;
  return <Pressable
    accessibilityActions={active
      ? [{ name: "rename", label: language === "en" ? "Rename conversation" : "Đổi tên hội thoại" }, { name: "archive", label: language === "en" ? "Archive conversation" : "Lưu trữ hội thoại" }]
      : [{ name: "longpress", label: language === "en" ? "Restore conversation" : "Khôi phục hội thoại" }]}
    accessibilityHint={language === "en" ? (active ? "Press and hold to rename or archive" : "Press and hold to restore") : (active ? "Nhấn giữ để đổi tên hoặc lưu trữ" : "Nhấn giữ để khôi phục")}
    accessibilityRole="button"
    onAccessibilityAction={(event) => {
      const action = event.nativeEvent.actionName;
      if (action === "rename") onRename();
      else if (action === "archive") onArchive();
      else if (action === "longpress") onLongPress();
    }}
    onLongPress={onLongPress}
    onPress={onOpen}
    style={({ pressed }) => [styles.card, !active && styles.cardArchived, pressed && styles.pressed]}
  >
    <View style={[styles.icon, !active ? styles.iconMist : (companion || generalAssistant) ? styles.iconBlue : styles.iconLagoon]}>
      <MaterialIcons color={iconColor} name={sessionIcon(session)} size={22} />
    </View>
    <View style={styles.cardCopy}>
      <View style={styles.titleRow}>
        <Text numberOfLines={1} style={styles.cardTitle}>{kindLabel}</Text>
        <Text style={styles.time}>{relativeDate(session.updated_at, new Date(), language)}</Text>
      </View>
      <Text numberOfLines={1} style={styles.summary}>{preview}</Text>
      {hasPlace ? <View style={styles.place}>
        <MaterialIcons color={tokens.color.slate} name="location-on" size={13} />
        <Text numberOfLines={1} style={styles.placeText}>{destinationLabel(session.destination_id, language)}</Text>
      </View> : null}
    </View>
  </Pressable>;
}
