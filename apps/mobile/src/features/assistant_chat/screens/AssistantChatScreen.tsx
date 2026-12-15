import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useCallback, useEffect, useRef, useState, type ComponentRef } from "react";
import {
  ActivityIndicator,
  FlatList,
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View
} from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { MemoryProposalResult } from "../../../api/client/memoryApi";
import type {
  AssistantCitation,
  AssistantRunResponse,
  AssistantStage,
  Message,
  TripChoice,
  TripChoicePage
} from "../../../api/client/tourGuideApi";
import { ChatContent } from "../../../components/conversation/ChatContent";
import { ItineraryProposalCard } from "../../../components/conversation/ItineraryProposalCard";
import { MemorySuggestionRow } from "../../../components/conversation/MemorySuggestionRow";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { ChoiceChip } from "../../../components/FormControls";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { VoiceInputButton } from "../../../components/VoiceInputButton";
import { useVoiceInput } from "../../../components/useVoiceInput";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { TypingBubble } from "../../conversation/components/ChatParts";
import { styles as bubbles } from "../../conversation/components/ChatParts.styles";
import { citedText, NarrationSourceButton, stripSourceMarkers } from "../../guide/components/NarrationSources";
import { destinationLabel } from "../../guide/guideCatalog";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { isPrivateInputPlaceholder, PRIVATE_INPUT_LABEL } from "../../profile/privateInput";
import { useAssistantChatRun, type AssistantChatRunError, type AssistantChatPhase } from "../useAssistantChatRun";
import { styles } from "./AssistantChatScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AssistantChat">;
type LoadState = "loading" | "ready" | ApiErrorKind;

const DEFAULT_TITLE = "Trợ lý du lịch";
const STALE_TRIP_LIST_COPY =
  "Danh sách này đã được dùng hoặc đã hết hạn. Hãy hỏi lại, ví dụ “Tìm chuyến đi của tôi”, để chọn chuyến khác.";
const LANGUAGE = "auto" as const;
const COMPOSER_MAX_LENGTH = 1000;
const COMPOSER_COUNTER_FROM = 900;
const QUICK_PROMPTS: Array<{ label: string; question: string }> = [
  { label: "Xin chào", question: "Xin chào" },
  { label: "Chuẩn bị hành lý", question: "Đi du lịch cuối tuần nên chuẩn bị hành lý gì?" },
  { label: "Khám phá Đà Lạt", question: "Đà Lạt có những địa điểm tham quan nổi bật nào?" }
];

const STAGE_LABEL: Record<AssistantStage, string> = {
  preparing_preview: "Đang chuẩn bị bản xem trước lịch trình…",
  queued: "Đang xếp hàng xử lý…",
  understanding: "Đang hiểu yêu cầu của bạn…",
  searching_places: "Đang tìm địa điểm phù hợp…",
  looking_up_place: "Đang kiểm tra thông tin địa điểm…",
  checking_weather: "Đang kiểm tra dự báo thời tiết…",
  checking_route: "Đang kiểm tra thời gian di chuyển…",
  retrieving_knowledge: "Đang tra cứu cẩm nang địa điểm…",
  checking_restrictions: "Đang kiểm tra cảnh báo khu vực…",
  writing: "Đang tổng hợp câu trả lời…"
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function upsert(current: Message[], incoming: Message[]): Message[] {
  const byId = new Map(current.map((item) => [item.message_id, item]));
  for (const item of incoming) byId.set(item.message_id, item);
  return [...byId.values()].sort(
    (a, b) => b.created_at.localeCompare(a.created_at) || b.message_id.localeCompare(a.message_id)
  );
}

function errorCopy(kind: AssistantChatRunError): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (kind === "conflict") return "Đang có lượt trả lời khác đang chạy trong cuộc trò chuyện này.";
  if (kind === "validation_error") return "Câu hỏi chưa hợp lệ. Hãy kiểm tra và thử lại.";
  if (kind === "interrupted") return "Lượt trả lời bị gián đoạn. Bạn có thể gửi lại thủ công.";
  return "Trợ lý đang tạm gián đoạn hoặc mất kết nối. Câu hỏi vẫn được giữ để bạn thử lại.";
}

function failureCopy(code: string | undefined): string {
  if (code === "generation_failed") return "Chưa tạo được câu trả lời hợp lệ. Bạn có thể gửi lại.";
  if (code === "interrupted") return "Lượt trả lời bị gián đoạn. Bạn có thể gửi lại thủ công.";
  return "Trợ lý tạm thời không khả dụng. Bạn có thể thử lại sau.";
}

function readCitations(value: unknown): AssistantCitation[] {
  if (!Array.isArray(value)) return [];
  return value.filter(
    (item): item is AssistantCitation =>
      isRecord(item) &&
      typeof item.evidence_id === "string" &&
      typeof item.section === "string" &&
      typeof item.quote === "string" &&
      typeof item.source_type === "string"
  );
}

function readTripChoice(value: unknown): TripChoice | null {
  if (!isRecord(value)) return null;
  if (typeof value.trip_id !== "string" || typeof value.destination_id !== "string") return null;
  return {
    trip_id: value.trip_id,
    title: typeof value.title === "string" ? value.title : null,
    destination_id: value.destination_id,
    start_date: typeof value.start_date === "string" ? value.start_date : null,
    end_date: typeof value.end_date === "string" ? value.end_date : null
  };
}

function readTripChoices(value: unknown): TripChoicePage | null {
  if (!isRecord(value) || typeof value.selection_turn_id !== "string") return null;
  if (!Array.isArray(value.items)) return null;
  const items = value.items.map(readTripChoice).filter((item): item is TripChoice => item !== null);
  if (!items.length) return null;
  return {
    selection_turn_id: value.selection_turn_id,
    cursor: typeof value.cursor === "string" ? value.cursor : null,
    items
  };
}

function formatTripDates(start: string | null | undefined, end: string | null | undefined): string | null {
  if (start && end) return `${start} → ${end}`;
  return start || end || null;
}

function tripChoiceSubtitle(choice: TripChoice): string {
  const city = destinationLabel(choice.destination_id);
  const dates = formatTripDates(choice.start_date, choice.end_date);
  return dates ? `${city} · ${dates}` : city;
}

function TripChoiceSelector({
  page,
  selectedTripId,
  selecting,
  consumed,
  loadingMore,
  onSelect,
  onLoadMore
}: {
  page: TripChoicePage;
  selectedTripId: string | null;
  selecting: boolean;
  /** A selection turn is single-use on the server; once used the list becomes read-only. */
  consumed: boolean;
  loadingMore: boolean;
  onSelect: (selectionTurnId: string, choice: TripChoice) => void;
  onLoadMore?: (selectionTurnId: string, cursor: string) => void;
}) {
  return (
    <View style={styles.choiceList} testID="assistant-trip-choices">
      {(page.items ?? []).map((choice) => {
        const isSelected = selectedTripId === choice.trip_id;
        const heading = choice.title?.trim() || destinationLabel(choice.destination_id);
        const subtitle = tripChoiceSubtitle(choice);
        return (
          <Pressable
            accessibilityLabel={`Chọn chuyến ${heading}, ${subtitle}`}
            accessibilityRole="button"
            accessibilityState={{ disabled: selecting || consumed, selected: isSelected }}
            disabled={selecting || consumed}
            key={choice.trip_id}
            onPress={() => onSelect(page.selection_turn_id, choice)}
            style={({ pressed }) => [
              styles.choiceCard,
              isSelected && styles.choiceCardSelected,
              consumed && !isSelected && styles.choiceCardDone,
              pressed && styles.pressed
            ]}
            testID={`assistant-trip-choice-${choice.trip_id}`}
          >
            <View style={styles.choiceHead}>
              <Text style={styles.choiceTitle}>{heading}</Text>
              {isSelected ? <Text style={styles.choiceBadge}>Đã chọn</Text> : null}
            </View>
            <Text style={styles.choiceMeta}>{subtitle}</Text>
          </Pressable>
        );
      })}
      {page.cursor && onLoadMore && !consumed ? (
        <Pressable
          accessibilityLabel="Xem thêm chuyến đi"
          accessibilityRole="button"
          accessibilityState={{ disabled: loadingMore || selecting }}
          disabled={loadingMore || selecting}
          onPress={() => onLoadMore(page.selection_turn_id, page.cursor!)}
          style={styles.loadMoreButton}
          testID="assistant-trip-choices-more"
        >
          <Text style={styles.link}>
            {loadingMore ? "Đang tải thêm chuyến…" : "Xem thêm chuyến ›"}
          </Text>
        </Pressable>
      ) : null}
    </View>
  );
}

function AssistantMessageRow({
  message,
  pending = false,
  tripChoicesOverride,
  selectedTripId,
  selectingTrip,
  consumedTurns,
  loadingMoreChoices,
  onSelectTrip,
  onLoadMoreChoices
}: {
  message: Message;
  pending?: boolean;
  tripChoicesOverride?: TripChoicePage | null;
  selectedTripId: string | null;
  selectingTrip: boolean;
  consumedTurns: ReadonlySet<string>;
  loadingMoreChoices: boolean;
  onSelectTrip: (selectionTurnId: string, choice: TripChoice) => void;
  onLoadMoreChoices: (selectionTurnId: string, cursor: string) => void;
}) {
  const metadata = isRecord(message.metadata_json) ? message.metadata_json : {};
  if (message.role === "user") {
    const runStatus = metadata.run_status;
    const statusNote =
      runStatus === "cancelled" ? "Đã dừng" : runStatus === "failed" ? "Chưa trả lời được" : null;
    return (
      <>
        {isPrivateInputPlaceholder(message.content) ? (
          <View
            accessibilityLabel={PRIVATE_INPUT_LABEL}
            style={[bubbles.bubble, bubbles.userBubble, styles.privateBubble]}
            testID="assistant-private-bubble"
          >
            <MaterialIcons color={tokens.color.slate} name="lock" size={16} />
            <Text style={styles.privateText}>{PRIVATE_INPUT_LABEL}</Text>
          </View>
        ) : (
          <View style={[bubbles.bubble, bubbles.userBubble, pending && styles.pendingBubble]}>
            <Text selectable style={bubbles.userText}>
              {message.content}
            </Text>
          </View>
        )}
        {statusNote ? <Text style={styles.metaText}>{statusNote}</Text> : null}
      </>
    );
  }
  const citations = readCitations(message.citations_json);
  const rawChoices = readTripChoices(metadata.trip_choices);
  const choices =
    tripChoicesOverride && rawChoices && tripChoicesOverride.selection_turn_id === rawChoices.selection_turn_id
      ? tripChoicesOverride
      : rawChoices;

  return (
    <>
      <View style={styles.aiHead}>
        <View style={styles.avatar}>
          <MaterialIcons color={tokens.color.white} name="smart-toy" size={14} />
        </View>
        <Text style={styles.aiHeadText}>Trợ lý</Text>
      </View>
      <View style={[bubbles.bubble, bubbles.assistantBubble]}>
        <ChatContent
          content={stripSourceMarkers(message.content)}
          renderText={citedText}
          style={bubbles.assistantText}
        />
        {choices ? (
          <TripChoiceSelector
            consumed={
              consumedTurns.has(choices.selection_turn_id) ||
              (choices.items ?? []).some((item) => item.trip_id === selectedTripId)
            }
            loadingMore={loadingMoreChoices}
            onLoadMore={onLoadMoreChoices}
            onSelect={onSelectTrip}
            page={choices}
            selectedTripId={selectedTripId}
            selecting={selectingTrip}
          />
        ) : null}
        <NarrationSourceButton citations={citations} testID="assistant-source" />
      </View>
    </>
  );
}

function AssistantComposer({
  value,
  onChangeText,
  onSend,
  onStop,
  phase,
  bottomInset,
  keyboardOpen,
  disabled = false
}: {
  value: string;
  onChangeText: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  phase: AssistantChatPhase;
  bottomInset: number;
  keyboardOpen: boolean;
  disabled?: boolean;
}) {
  const busy = phase !== "idle";
  const voice = useVoiceInput({ value, onChange: onChangeText, maxLength: COMPOSER_MAX_LENGTH, disabled: busy || disabled });
  const canSend = !disabled && !voice.active && !busy && value.trim().length > 0;
  const button =
    phase === "stopping" ? (
      <Pressable
        accessibilityLabel="Đang dừng"
        accessibilityRole="button"
        accessibilityState={{ disabled: true }}
        disabled
        style={[styles.send, styles.stop]}
        testID="companion-stop"
      >
        <ActivityIndicator color={tokens.color.white} size="small" />
      </Pressable>
    ) : busy ? (
      <Pressable
        accessibilityLabel="Dừng trả lời"
        accessibilityRole="button"
        onPress={onStop}
        style={({ pressed }) => [styles.send, styles.stop, pressed && styles.pressed]}
        testID="companion-stop"
      >
        <MaterialIcons color={tokens.color.white} name="stop" size={20} />
      </Pressable>
    ) : (
      <Pressable
        accessibilityLabel="Gửi"
        accessibilityRole="button"
        accessibilityState={{ disabled: !canSend }}
        disabled={!canSend}
        onPress={onSend}
        style={[styles.send, !canSend && styles.sendDisabled]}
        testID="companion-send"
      >
        <MaterialIcons color={tokens.color.white} name="arrow-upward" size={20} />
      </Pressable>
    );
  return (
    <View
      style={[styles.composerWrap, { paddingBottom: keyboardOpen ? 8 : Math.max(bottomInset, 14) }]}
      testID="companion-composer"
    >
      {voice.active ? (
        <Text accessibilityLiveRegion="polite" style={styles.caption}>
          Đang nghe… Bấm micro để dừng rồi kiểm tra nội dung trước khi gửi.
        </Text>
      ) : null}
      {voice.error ? (
        <Text accessibilityRole="alert" style={styles.error}>
          {voice.error}
        </Text>
      ) : null}
      {value.length > COMPOSER_COUNTER_FROM ? (
        <Text style={styles.caption}>
          {value.length}/{COMPOSER_MAX_LENGTH}
        </Text>
      ) : null}
      <View style={styles.composer}>
        <TextInput
          accessibilityLabel="Hỏi trợ lý du lịch"
          editable={!voice.active && !disabled}
          maxLength={COMPOSER_MAX_LENGTH}
          multiline
          onChangeText={onChangeText}
          placeholder="Nhập tin nhắn của bạn…"
          placeholderTextColor={tokens.color.slateMuted}
          style={styles.composerInput}
          testID="companion-input"
          value={value}
        />
        <VoiceInputButton active={voice.active} disabled={busy || disabled} onPress={() => void voice.toggle()} />
        {button}
      </View>
    </View>
  );
}

export function AssistantChatScreen({ route, navigation }: Props) {
  const initialSessionId = route.params?.agentSessionId ?? null;
  const title = route.params?.title?.trim() || DEFAULT_TITLE;
  const { api, memoryApi, logout } = useAuth();
  const { offer, dialog, reset: resetSuggestion } = useMemorySuggestion();
  const insets = useSafeAreaInsets();

  const [sessionId, setSessionId] = useState<string | null>(initialSessionId);
  const [focused, setFocused] = useState(true);
  const [archived, setArchived] = useState(false);
  const [loadState, setLoadState] = useState<LoadState>(initialSessionId ? "loading" : "ready");
  const [attempt, setAttempt] = useState(0);
  const [messages, setMessages] = useState<Message[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [olderFailed, setOlderFailed] = useState(false);
  const [showLatest, setShowLatest] = useState(false);
  const lastSent = useRef<{ text: string; fromDraft: boolean } | null>(null);
  const userScrolling = useRef(false);
  const forceScroll = useRef(false);
  const olderInFlight = useRef(false);
  const [pending, setPending] = useState<Message | null>(null);
  const [draft, setDraft] = useState(route.params?.initialQuestion ?? "");
  const [notice, setNotice] = useState<{ text: string; login?: boolean } | null>(null);
  const [selectedTrip, setSelectedTrip] = useState<TripChoice | null>(null);
  const [choicePages, setChoicePages] = useState<Record<string, TripChoicePage>>({});
  const [selectingTrip, setSelectingTrip] = useState(false);
  const [consumedTurns, setConsumedTurns] = useState<ReadonlySet<string>>(new Set());
  const [loadingMoreChoices, setLoadingMoreChoices] = useState(false);
  const [memorySuggestions, setMemorySuggestions] = useState<Record<string, MemoryProposalResult>>({});
  const seenSuggestionRuns = useRef<Set<string>>(new Set());
  const sending = useRef<{ text: string; fromDraft: boolean } | null>(null);
  const transcript = useRef<ComponentRef<typeof FlatList<Message>>>(null);
  const followBottom = useRef(true);
  const contentHeight = useRef(0);
  const [keyboardOpen, setKeyboardOpen] = useState(false);

  useEffect(() => {
    const showEvent = Platform.OS === "ios" ? "keyboardWillShow" : "keyboardDidShow";
    const hideEvent = Platform.OS === "ios" ? "keyboardWillHide" : "keyboardDidHide";
    const show = Keyboard.addListener(showEvent, () => {
      setKeyboardOpen(true);
      if (followBottom.current) transcript.current?.scrollToEnd({ animated: true });
    });
    const hide = Keyboard.addListener(hideEvent, () => setKeyboardOpen(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);

  const reloadMessages = useCallback(
    async (targetSessionId: string) => {
      const page = await api.listSessionMessages(targetSessionId, { limit: 30 });
      setMessages(upsert([], page.items ?? []));
      setNextCursor(page.has_more ? page.next_cursor ?? null : null);
    },
    [api]
  );

  const onSettled = useCallback((settled: AssistantRunResponse) => {
    setPending(null);
    if (settled.status === "failed" && lastSent.current?.fromDraft) {
      const text = lastSent.current.text;
      setDraft((current) => current || text);
    }
    lastSent.current = null;
    const incoming: Message[] = [
      settled.user_message,
      ...(settled.assistant_message ? [settled.assistant_message] : [])
    ];
    setMessages((current) => upsert(current, incoming));
    if (settled.trip_choices) {
      const page = settled.trip_choices;
      setChoicePages((current) => ({ ...current, [page.selection_turn_id]: page }));
    }
    if (settled.selected_trip) setSelectedTrip(settled.selected_trip);
    if (api.getAssistantChatSession) {
      void api.getAssistantChatSession(settled.agent_session_id)
        .then((state) => setSelectedTrip(state.selected_trip ?? null))
        .catch(() => undefined);
    }
    if (
      settled.status === "completed" &&
      settled.assistant_message &&
      settled.memory_suggestion &&
      !seenSuggestionRuns.current.has(settled.run_id)
    ) {
      seenSuggestionRuns.current.add(settled.run_id);
      const messageId = settled.assistant_message.message_id;
      const suggestion = settled.memory_suggestion;
      setMemorySuggestions((current) => ({ ...current, [messageId]: suggestion }));
    }
    if (settled.status === "failed") {
      setNotice({ text: failureCopy(settled.error?.code) });
    }
  }, [api]);

  const handleError = useCallback(
    (kind: AssistantChatRunError) => {
      const turn = lastSent.current;
      if (turn !== null) {
        setPending(null);
        if (turn.fromDraft) {
          setDraft((current) => current || turn.text);
        }
      }
      if ((kind === "conflict" || kind === "interrupted") && sessionId) {
        void reloadMessages(sessionId).catch(() => undefined);
      }
      setNotice({ text: errorCopy(kind), login: kind === "unauthorized" });
    },
    [reloadMessages, sessionId]
  );

  const { phase, run, start, resume, cancel } = useAssistantChatRun({
    api,
    focused,
    onSettled,
    onError: handleError
  });

  useEffect(() => {
    if (!initialSessionId) {
      setLoadState("ready");
      return;
    }
    let alive = true;
    setLoadState("loading");
    void (async () => {
      try {
        const session = await api.getAgentSession?.(initialSessionId);
        const isArchived = session?.status === "archived";
        if (!alive) return;
        setArchived(isArchived);
        const recovered = isArchived ? undefined : await api.getAssistantChatSession?.(initialSessionId);
        await reloadMessages(initialSessionId);
        if (!alive) return;
        if (recovered) {
          setSelectedTrip(recovered.selected_trip ?? null);
          if (recovered.active_run) resume(initialSessionId, recovered.active_run);
        }
        setLoadState("ready");
      } catch (error) {
        if (alive) setLoadState(asApiClientError(error).kind);
      }
    })();
    return () => {
      alive = false;
    };
  }, [initialSessionId, reloadMessages, attempt, api, resume]);

  useEffect(() => {
    seenSuggestionRuns.current.clear();
    setMemorySuggestions({});
    resetSuggestion();
  }, [initialSessionId, resetSuggestion]);

  useEffect(() => {
    const unsubscribeFocus = navigation.addListener?.("focus", () => setFocused(true));
    const unsubscribeBlur = navigation.addListener?.("blur", () => setFocused(false));
    return () => {
      unsubscribeFocus?.();
      unsubscribeBlur?.();
    };
  }, [navigation]);

  const handleSelectTrip = useCallback(
    async (selectionTurnId: string, choice: TripChoice) => {
      if (!sessionId || !api.selectAssistantChatTrip || selectingTrip) return;
      setNotice(null);
      setSelectingTrip(true);
      try {
        await api.selectAssistantChatTrip(sessionId, {
          selection_turn_id: selectionTurnId,
          trip_id: choice.trip_id
        });
        setSelectedTrip(choice);
        setConsumedTurns((current) => new Set([...current, selectionTurnId]));
      } catch (error) {
        const failure = asApiClientError(error);
        if (failure.kind === "conflict") {
          setConsumedTurns((current) => new Set([...current, selectionTurnId]));
          setNotice({ text: STALE_TRIP_LIST_COPY });
        } else {
          setNotice({ text: errorCopy(failure.kind), login: failure.kind === "unauthorized" });
        }
      } finally {
        setSelectingTrip(false);
      }
    },
    [api, selectingTrip, sessionId]
  );

  const handleLoadMoreChoices = useCallback(
    async (selectionTurnId: string, cursor: string) => {
      if (!sessionId || !api.listAssistantChatTripChoices || loadingMoreChoices) return;
      setNotice(null);
      setLoadingMoreChoices(true);
      try {
        const nextPage = await api.listAssistantChatTripChoices(sessionId, { cursor });
        setChoicePages((current) => {
          const existing = current[selectionTurnId];
          const seen = new Set((existing?.items ?? []).map((item) => item.trip_id));
          const merged = [
            ...(existing?.items ?? []),
            ...(nextPage.items ?? []).filter((item) => !seen.has(item.trip_id))
          ];
          return {
            ...current,
            [selectionTurnId]: {
              selection_turn_id: nextPage.selection_turn_id,
              cursor: nextPage.cursor ?? null,
              items: merged
            }
          };
        });
      } catch (error) {
        const failure = asApiClientError(error);
        setNotice({ text: errorCopy(failure.kind), login: failure.kind === "unauthorized" });
      } finally {
        setLoadingMoreChoices(false);
      }
    },
    [api, loadingMoreChoices, sessionId]
  );

  const send = async (explicit?: string) => {
    const fromDraft = explicit === undefined;
    const text = (explicit ?? draft).trim();
    if (archived || !text || phase !== "idle" || sending.current !== null) return;
    setNotice(null);
    sending.current = { text, fromDraft };
    lastSent.current = { text, fromDraft };
    followBottom.current = true;
    forceScroll.current = true;
    setShowLatest(false);
    transcript.current?.scrollToEnd({ animated: true });
    if (fromDraft) setDraft("");

    let activeSessionId = sessionId;
    try {
      if (!activeSessionId) {
        if (!api.createAssistantChatSession) {
          throw new Error("Assistant chat API unavailable");
        }
        const created = await api.createAssistantChatSession({ title });
        activeSessionId = created.agent_session_id;
        setSessionId(activeSessionId);
      }
      const now = new Date().toISOString();
      setPending({
        message_id: `pending-${now}`,
        agent_session_id: activeSessionId,
        role: "user",
        content: text,
        citations_json: [],
        metadata_json: {},
        created_at: now
      });
      await start(activeSessionId, text, LANGUAGE);
    } catch (error) {
      handleError(asApiClientError(error).kind);
    } finally {
      sending.current = null;
    }
  };

  const loadOlder = async () => {
    if (!sessionId || !nextCursor || olderInFlight.current) return;
    olderInFlight.current = true;
    setLoadingOlder(true);
    setOlderFailed(false);
    followBottom.current = false;
    try {
      const page = await api.listSessionMessages(sessionId, { limit: 30, cursor: nextCursor });
      setMessages((current) => upsert(current, page.items ?? []));
      setNextCursor(page.has_more ? page.next_cursor ?? null : null);
    } catch {
      setOlderFailed(true);
    } finally {
      olderInFlight.current = false;
      setLoadingOlder(false);
    }
  };

  const header = (
    <ScreenHeader
      onBack={navigation.canGoBack() ? () => navigation.goBack() : undefined}
      subtitle="Hỏi đáp · Lên kế hoạch"
      title={title}
      variant="centered"
    />
  );

  if (loadState !== "ready") {
    return (
      <AppScreen edges={["top"]} scroll={false}>
        {header}
        {loadState === "loading" ? (
          <ScreenLoader label="Đang tải cuộc trò chuyện…" />
        ) : (
          <RetryState
            actionLabel={loadState === "unauthorized" ? "Đăng nhập lại" : "Thử lại"}
            message={errorCopy(loadState)}
            onRetry={
              loadState === "unauthorized"
                ? () => void logout()
                : () => setAttempt((value) => value + 1)
            }
            title="Không thể tải cuộc trò chuyện"
          />
        )}
      </AppScreen>
    );
  }

  // Messages are kept newest-first; the transcript reads top-down like the other chat screens.
  const displayedMessages = [...messages].reverse().concat(pending ? [pending] : []);
  const activeStage = run?.steps?.[run.steps.length - 1];
  const stageText =
    phase === "reconnecting"
      ? "Đang kết nối lại…"
      : phase === "stopping"
        ? "Đang dừng câu trả lời…"
        : activeStage
          ? activeStage.label
            ? `${STAGE_LABEL[activeStage.stage]} (${activeStage.label})`
            : STAGE_LABEL[activeStage.stage]
          : null;
  const busy = phase !== "idle";

  const listFooter = busy ? (
    <View accessibilityLiveRegion="polite" style={styles.transcriptSection} testID="assistant-stage-banner">
      <TypingBubble label={stageText ?? "Đang gửi câu hỏi…"} />
    </View>
  ) : undefined;

  return (
    <AppScreen edges={["top"]} scroll={false}>
      {focused ? dialog : null}
      <KeyboardAvoidingView
        behavior="padding"
        keyboardVerticalOffset={insets.top}
        style={styles.chatLayout}
      >
        {header}
        {selectedTrip ? (
          <View style={styles.context} testID="assistant-selected-trip-banner">
            <View style={styles.contextPhoto}>
              <MaterialIcons color={tokens.color.roamBlue} name="luggage" size={22} />
            </View>
            <View style={styles.contextCopy}>
              <Text style={styles.contextEyebrow}>CHUYẾN ĐI ĐANG XEM</Text>
              <Text numberOfLines={1} style={styles.contextText}>
                Đang xem: {selectedTrip.title?.trim() || destinationLabel(selectedTrip.destination_id)} ·{" "}
                {tripChoiceSubtitle(selectedTrip)}
              </Text>
            </View>
            <Pressable
              accessibilityLabel="Xem lịch trình chuyến đang xem"
              accessibilityRole="button"
              hitSlop={6}
              onPress={() =>
                navigation.navigate("ItineraryResult", { tripId: selectedTrip.trip_id, returnToChat: true })
              }
              style={({ pressed }) => [styles.contextAction, pressed && styles.pressed]}
              testID="assistant-open-selected-trip"
            >
              <Text style={styles.contextActionText}>Xem lịch trình</Text>
            </Pressable>
          </View>
        ) : null}
        {displayedMessages.length === 0 ? (
          <ScrollView
            contentContainerStyle={styles.transcript}
            keyboardShouldPersistTaps="handled"
            style={styles.fill}
          >
            <View style={styles.welcome} testID="assistant-chat-empty">
              <View style={styles.welcomeIcon}>
                <MaterialIcons color={tokens.color.roamBlue} name="travel-explore" size={26} />
              </View>
              <Text style={styles.welcomeTitle}>Bạn muốn khám phá điều gì?</Text>
              <Text style={styles.welcomeText}>
                Hỏi bất cứ điều gì về chuẩn bị hành lý, kinh nghiệm du lịch chung hoặc thông tin địa
                điểm tại Đà Lạt và Nha Trang.
              </Text>
              <View style={[styles.row, styles.rowCenter]}>
                {QUICK_PROMPTS.map((chip) => (
                  <ChoiceChip
                    disabled={archived}
                    key={chip.label}
                    label={chip.label}
                    onPress={() => void send(chip.question)}
                    selected={false}
                    testID={`assistant-chip-${chip.label}`}
                  />
                ))}
              </View>
            </View>
          </ScrollView>
        ) : (
          <FlatList
            ListFooterComponent={listFooter}
            ListHeaderComponent={nextCursor ? <View>
              {olderFailed ? <Text accessibilityRole="alert" style={styles.error}>Không tải được tin nhắn cũ.</Text> : null}
              <AppButton label={loadingOlder ? "Đang tải…" : "Tải tin nhắn cũ"} disabled={loadingOlder} onPress={() => void loadOlder()} variant="outline" />
            </View> : undefined}
            maintainVisibleContentPosition={{ minIndexForVisible: 0 }}
            onScrollBeginDrag={() => { userScrolling.current = true; forceScroll.current = false; }}
            onScrollEndDrag={() => { userScrolling.current = false; }}
            onMomentumScrollBegin={() => { userScrolling.current = true; }}
            onMomentumScrollEnd={() => { userScrolling.current = false; }}
            onLayout={() => { if (followBottom.current) transcript.current?.scrollToEnd({ animated: false }); }}
            contentContainerStyle={styles.transcript}
            data={displayedMessages}
            keyExtractor={(item) => item.message_id}
            keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "on-drag"}
            keyboardShouldPersistTaps="handled"
            onContentSizeChange={(_, height) => {
              // Follow only real growth so relayouts do not make the transcript jump.
              const grew = height > contentHeight.current + 1;
              contentHeight.current = height;
              if ((grew && followBottom.current) || forceScroll.current) {
                forceScroll.current = false;
                transcript.current?.scrollToEnd({ animated: true });
              }
            }}
            onScroll={(event) => {
              const n = event.nativeEvent;
              const atBottom = n.contentOffset.y + n.layoutMeasurement.height >= n.contentSize.height - 90;
              if (userScrolling.current) followBottom.current = atBottom;
              setShowLatest(!atBottom);
            }}
            ref={transcript}
            renderItem={({ item }) => {
              const meta = isRecord(item.metadata_json) ? item.metadata_json : {};
              const turnId =
                isRecord(meta.trip_choices) && typeof meta.trip_choices.selection_turn_id === "string"
                  ? meta.trip_choices.selection_turn_id
                  : null;
              return (
                <View style={styles.turn}>
                  <AssistantMessageRow
                    loadingMoreChoices={loadingMoreChoices}
                    message={item}
                    onLoadMoreChoices={(tid, cur) => void handleLoadMoreChoices(tid, cur)}
                    onSelectTrip={(tid, choice) => void handleSelectTrip(tid, choice)}
                    pending={pending?.message_id === item.message_id}
                    selectedTripId={selectedTrip?.trip_id ?? null}
                    selectingTrip={selectingTrip}
                    consumedTurns={consumedTurns}
                    tripChoicesOverride={turnId ? choicePages[turnId] ?? null : null}
                  />
                  {item.itinerary_proposal ? (
                    <ItineraryProposalCard
                      api={api}
                      onOpen={(tripId) => navigation.navigate("ItineraryResult", { tripId, returnToChat: true })}
                      proposal={item.itinerary_proposal}
                    />
                  ) : null}
                  {item.role === "assistant" && memorySuggestions[item.message_id] ? (
                    <MemorySuggestionRow
                      memoryApi={memoryApi}
                      onNeedsDialog={(proposal, onOutcome) =>
                        offer(
                          {
                            status: "proposed",
                            message: memorySuggestions[item.message_id]?.message ?? "",
                            proposals: [proposal]
                          },
                          undefined,
                          (_proposalId, text) => onOutcome(text)
                        )
                      }
                      suggestion={memorySuggestions[item.message_id]!}
                    />
                  ) : null}
                </View>
              );
            }}
            scrollEventThrottle={100}
            style={styles.fill}
            testID="assistant-chat-list"
          />
        )}

        {showLatest ? <AppButton fullWidth={false} label="Xuống tin nhắn mới nhất" variant="outline" onPress={() => {
          followBottom.current = true;
          userScrolling.current = false;
          setShowLatest(false);
          transcript.current?.scrollToEnd({ animated: true });
        }} /> : null}
        {archived ? <Text style={styles.caption}>Cuộc trò chuyện đã lưu trữ. Khôi phục trong danh sách hội thoại để tiếp tục.</Text> : null}
        {notice ? (
          <View accessibilityRole="alert" style={styles.panel} testID="assistant-chat-notice">
            <Text style={styles.error}>{notice.text}</Text>
            {notice.login ? (
              <AppButton
                fullWidth={false}
                label="Đăng nhập lại"
                onPress={() => void logout()}
                variant="outline"
              />
            ) : null}
          </View>
        ) : null}

        <AssistantComposer
          bottomInset={insets.bottom}
          keyboardOpen={keyboardOpen}
          disabled={archived}
          onChangeText={setDraft}
          onSend={() => void send()}
          onStop={() => void cancel()}
          phase={phase}
          value={draft}
        />
      </KeyboardAvoidingView>
    </AppScreen>
  );
}
