import { useCallback, useEffect, useRef, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";
import { Archive, ArchiveRestore, Clock, Inbox, MapPin, MessageCirclePlus, MessagesSquare, type LucideIcon } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { AgentSession } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { EmptyState, RetryState, ScreenLoader } from "../../../components/AsyncState";
import { DemoBanner } from "../../../components/DemoBanner";
import { IconBadge } from "../../../components/IconBadge";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { actionErrorCopy, destinationLabel, isDemoFallbackKind, relativeDate } from "../conversationCopy";
import { demoSessions, isDemoId } from "../conversation.demo";
import { styles } from "./AgentSessionsScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AgentSessions">;

function restoreErrorCopy(session: AgentSession, error: ApiClientError, action: "archive" | "restore"): string {
  // A trip keeps one active companion conversation; restoring a second one is refused (409).
  if (action === "restore" && session.kind === "trip_companion" && error.kind === "conflict") {
    return "Chuyến đi này đang có một cuộc trò chuyện với trợ lý hành trình. Hãy lưu trữ cuộc đó trước khi khôi phục.";
  }
  return actionErrorCopy(error, action);
}
type Filter = "active" | "archived";
type ScreenState = "loading" | "ready" | "demo" | ApiErrorKind;

const filters: Array<{ id: Filter; label: string; Icon: LucideIcon }> = [
  { id: "active", label: "Đang hoạt động", Icon: MessagesSquare },
  { id: "archived", label: "Đã lưu trữ", Icon: Archive }
];

export function AgentSessionsScreen({ navigation }: Props) {
  const { api, logout } = useAuth();
  const [filter, setFilter] = useState<Filter>("active");
  const [sessions, setSessions] = useState<AgentSession[]>([]);
  const [state, setState] = useState<ScreenState>("loading");
  const [actionError, setActionError] = useState<string | null>(null);
  const [undo, setUndo] = useState<AgentSession | null>(null);
  const request = useRef(0);
  const currentFilter = useRef(filter);

  const load = useCallback(async () => {
    const id = ++request.current;
    setState("loading");
    setActionError(null);
    try {
      const items: AgentSession[] = [];
      const seen = new Set<string>();
      let cursor: string | undefined;
      do {
        const page = await api.listAgentSessions({ status: filter, ...(cursor ? { cursor } : {}) });
        if (request.current !== id) return;
        items.push(...(page.items ?? []));
        cursor = page.has_more ? page.next_cursor ?? undefined : undefined;
        if (page.has_more && (!cursor || seen.has(cursor))) throw new Error("Invalid session pagination");
        if (cursor) seen.add(cursor);
      } while (cursor);
      setSessions(items);
      setState("ready");
    } catch (error) {
      if (request.current !== id) return;
      const kind = asApiClientError(error).kind;
      if (isDemoFallbackKind(kind)) {
        setSessions(demoSessions(filter));
        setState("demo");
      } else setState(kind);
    }
  }, [api, filter]);
  useEffect(() => {
    void load();
    const unsubscribe = navigation.addListener?.("focus", () => void load());
    return () => {
      request.current++;
      unsubscribe?.();
    };
  }, [load, navigation]);

  const openSession = (session: AgentSession) => {
    if (session.kind === "trip_companion" && session.status === "archived") {
      // The companion screen always shows the trip's active conversation.
      setActionError("Khôi phục hội thoại để mở lại.");
      return;
    }
    if (session.kind === "trip_companion" && session.trip_id && session.destination_id) {
      navigation.navigate("TripCompanion", { tripId: session.trip_id, destinationId: session.destination_id });
      return;
    }
    if (session.trip_id && session.destination_id && session.status === "active") {
      navigation.navigate("TripAssistant", { tripId: session.trip_id, destinationId: session.destination_id, agentSessionId: session.agent_session_id });
      return;
    }
    navigation.navigate("NarrationChat", { agentSessionId: session.agent_session_id, title: session.title ?? "Hỏi đáp địa điểm", ...(session.destination_id ? { destinationId: session.destination_id } : {}) });
  };

  const create = () => navigation.push("NarrationChat", {});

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
      setActionError(restoreErrorCopy(session, asApiClientError(error), status === "archived" ? "archive" : "restore"));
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
      setActionError(restoreErrorCopy(session, asApiClientError(error), "restore"));
    }
  };

  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "sessions");
  const showList = state === "ready" || state === "demo";

  return <AppScreen footer={<BottomNavigator activeTab="sessions" onSelect={selectTab} />}>
    <ScreenHeader subtitle="Hỏi đáp địa điểm và đồng hành cùng chuyến đi" title="Hội thoại" onBack={navigation.canGoBack?.() ? () => navigation.goBack() : undefined} />
    <View style={styles.content}>
      <ScrollView contentContainerStyle={styles.filters} horizontal showsHorizontalScrollIndicator={false}>
        {filters.map((item) => {
          const active = filter === item.id;
          return <Pressable accessibilityRole="button" accessibilityState={{ selected: active }} key={item.id} onPress={() => { if (active) return; request.current++; currentFilter.current = item.id; setUndo(null); setFilter(item.id); }} style={[styles.filter, active && styles.filterActive]}>
            <item.Icon color={active ? tokens.color.primary : tokens.color.muted} size={16} />
            <Text style={[styles.filterText, active && styles.filterTextActive]}>{item.label}</Text>
          </Pressable>;
        })}
      </ScrollView>

      {state === "demo" ? <DemoBanner actionLabel="Thử kết nối lại" onAction={() => void load()} /> : null}
      {actionError ? <StatusRow label={actionError} variant="danger" /> : null}
      {undo ? <View style={styles.undo}><Text style={styles.undoText}>Đã lưu trữ “{undo.title ?? "Cuộc trò chuyện"}”</Text><Pressable accessibilityRole="button" hitSlop={10} onPress={() => void undoArchive()}><Text style={styles.undoAction}>Hoàn tác</Text></Pressable></View> : null}

      {state === "loading" ? <ScreenLoader label="Đang tải hội thoại…" /> : null}
      {state === "unauthorized" ? <RetryState actionLabel="Đăng xuất" message="Phiên đăng nhập đã hết hạn." onRetry={() => void logout()} title="Cần đăng nhập" /> : null}
      {!showList && state !== "loading" && state !== "unauthorized" ? <RetryState message={state === "conflict" ? "Danh sách đã thay đổi, hãy tải lại." : "Không thể tải danh sách lúc này."} onRetry={() => void load()} title="Chưa tải được hội thoại" /> : null}

      {showList && !sessions.length ? <EmptyState Icon={filter === "active" ? featureIcons.conversations : Inbox} message={filter === "active" ? "Bắt đầu hỏi đáp về lịch sử, văn hóa và các địa điểm với nguồn tham khảo." : "Hội thoại đã lưu trữ sẽ xuất hiện ở đây."} title={filter === "active" ? "Chưa có hội thoại" : "Chưa có hội thoại lưu trữ"} /> : null}
      {showList ? <View style={styles.list}>{sessions.map((item) => <SessionCard key={item.agent_session_id} onOpen={() => openSession(item)} onToggleArchive={() => void setStatus(item, item.status === "active" ? "archived" : "active")} session={item} />)}</View> : null}

      {filter === "active" && showList ? <AppButton icon={MessageCirclePlus} label="Cuộc trò chuyện mới" onPress={create} testID="sessions-create" /> : null}
    </View>
  </AppScreen>;
}

function SessionCard({ session, onOpen, onToggleArchive }: { session: AgentSession; onOpen: () => void; onToggleArchive: () => void }) {
  const active = session.status === "active";
  const hasPlace = Boolean(session.trip_id || session.destination_id);
  return <View style={styles.card}>
    <Pressable accessibilityRole="button" onPress={onOpen} style={({ pressed }) => [styles.cardMain, pressed && styles.pressed]}>
      <IconBadge Icon={session.trip_id ? featureIcons.assistant : featureIcons.conversations} tone={session.trip_id ? "info" : "primary"} />
      <View style={styles.cardCopy}>
        <Text numberOfLines={1} style={styles.cardTitle}>{session.title ?? "Cuộc trò chuyện mới"}</Text>
        <Text numberOfLines={2} style={styles.summary}>{session.summary ?? (session.kind === "trip_companion" ? "Trò chuyện xuyên suốt chuyến đi." : "Chưa có tóm tắt.")}</Text>
        <View style={styles.metaRow}>
          {hasPlace ? <View style={styles.chip}><MapPin color={tokens.color.primary} size={13} /><Text numberOfLines={1} style={styles.chipText}>{session.trip_id ? `Chuyến đi · ${destinationLabel(session.destination_id)}` : destinationLabel(session.destination_id)}</Text></View> : null}
          <View style={styles.chip}><Text numberOfLines={1} style={styles.chipText}>{session.kind === "trip_companion" ? "Trợ lý hành trình" : session.trip_id ? "Hỏi đáp có nguồn" : "Hỏi đáp địa điểm"}</Text></View>
          <View style={styles.meta}><Clock color={tokens.color.muted} size={13} /><Text style={styles.metaText}>{relativeDate(session.updated_at)}</Text></View>
        </View>
      </View>
    </Pressable>
    <Pressable accessibilityLabel={active ? "Lưu trữ hội thoại" : "Khôi phục hội thoại"} accessibilityRole="button" hitSlop={8} onPress={onToggleArchive} style={styles.archive}>
      {active ? <Archive color={tokens.color.muted} size={18} /> : <ArchiveRestore color={tokens.color.primary} size={18} />}
    </Pressable>
  </View>;
}
