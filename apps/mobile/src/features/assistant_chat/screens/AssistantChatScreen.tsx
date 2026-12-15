import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  FlatList,
  KeyboardAvoidingView,
  Linking,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  Text,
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
import { ItineraryProposalCard } from "../../../components/conversation/ItineraryProposalCard";
import { MemorySuggestionRow } from "../../../components/conversation/MemorySuggestionRow";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { ScreenHeader } from "../../../components/ScreenHeader";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { destinationLabel } from "../../guide/guideCatalog";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { isPrivateInputPlaceholder, PRIVATE_INPUT_LABEL } from "../../profile/privateInput";
import { CompanionComposer } from "../../trip_companion/components/CompanionComposer";
import { useAssistantChatRun, type AssistantChatRunError } from "../useAssistantChatRun";
import { styles } from "./AssistantChatScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AssistantChat">;
type LoadState = "loading" | "ready" | ApiErrorKind;

const DEFAULT_TITLE = "Trợ lý du lịch";
const LANGUAGE = "auto" as const;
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

function safeUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const parsed = new URL(value);
    return ["http:", "https:"].includes(parsed.protocol) && !parsed.username && !parsed.password
      ? value
      : null;
  } catch {
    return null;
  }
}

function sanitizeSourceLabel(label: string | null | undefined, url: string | null): string | null {
  const cleaned = label?.trim();
  if (cleaned && !["backend", "unknown", "api"].includes(cleaned.toLowerCase())) {
    return cleaned;
  }
  if (!url) return null;
  try {
    return new URL(url).hostname;
  } catch {
    return null;
  }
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

function AssistantSources({ citations }: { citations: AssistantCitation[] }) {
  const [open, setOpen] = useState(false);
  if (!citations.length) return null;
  const names = [
    ...new Set(
      citations.map((item) => sanitizeSourceLabel(item.source_label, safeUrl(item.source_url)) ?? item.section)
    )
  ];
  const label = `Nguồn: ${names.join(" · ")}`;
  return (
    <>
      <Pressable
        accessibilityLabel={label}
        accessibilityRole="button"
        hitSlop={8}
        onPress={() => setOpen(true)}
        style={styles.sourceButton}
        testID="assistant-sources-button"
      >
        <Text numberOfLines={1} style={styles.link}>
          {label} ›
        </Text>
      </Pressable>
      <Modal animationType="slide" onRequestClose={() => setOpen(false)} transparent visible={open}>
        <View style={styles.overlay}>
          <View style={styles.sheet}>
            <Text style={styles.sheetTitle}>Nguồn cho câu trả lời</Text>
            <ScrollView contentContainerStyle={styles.sourceList}>
              {citations.map((citation, index) => {
                const url = safeUrl(citation.source_url);
                const labelText = sanitizeSourceLabel(citation.source_label, url);
                return (
                  <View key={`${citation.evidence_id}-${index}`} style={styles.sourceItem}>
                    <Text style={styles.sourceTitle}>{citation.section}</Text>
                    {labelText ? (
                      <Text style={styles.sourceMeta}>
                        {labelText}
                        {citation.verified_at ? ` · Xác minh ${citation.verified_at}` : ""}
                      </Text>
                    ) : null}
                    <Text selectable style={styles.quote}>
                      {citation.quote}
                    </Text>
                    {url ? (
                      <Pressable
                        accessibilityRole="link"
                        onPress={() => void Linking.openURL(url).catch(() => undefined)}
                      >
                        <Text style={styles.link}>{url}</Text>
                      </Pressable>
                    ) : null}
                  </View>
                );
              })}
            </ScrollView>
            <Pressable
              accessibilityRole="button"
              onPress={() => setOpen(false)}
              style={styles.closeButton}
            >
              <Text style={styles.link}>Đóng</Text>
            </Pressable>
          </View>
        </View>
      </Modal>
    </>
  );
}

function TripChoiceSelector({
  page,
  selectedTripId,
  selecting,
  loadingMore,
  onSelect,
  onLoadMore
}: {
  page: TripChoicePage;
  selectedTripId: string | null;
  selecting: boolean;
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
            accessibilityState={{ disabled: selecting, selected: isSelected }}
            disabled={selecting}
            key={choice.trip_id}
            onPress={() => onSelect(page.selection_turn_id, choice)}
            style={({ pressed }) => [
              styles.choiceCard,
              isSelected && styles.choiceCardSelected,
              pressed && styles.chipPressed
            ]}
            testID={`assistant-trip-choice-${choice.trip_id}`}
          >
            <Text style={styles.choiceTitle}>{heading}</Text>
            <Text style={styles.choiceMeta}>{subtitle}</Text>
          </Pressable>
        );
      })}
      {page.cursor && onLoadMore ? (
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
  loadingMoreChoices,
  onSelectTrip,
  onLoadMoreChoices
}: {
  message: Message;
  pending?: boolean;
  tripChoicesOverride?: TripChoicePage | null;
  selectedTripId: string | null;
  selectingTrip: boolean;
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
      <View style={styles.userWrap}>
        {isPrivateInputPlaceholder(message.content) ? (
          <View
            accessibilityLabel={PRIVATE_INPUT_LABEL}
            style={[styles.userBubble, styles.privateBubble]}
            testID="assistant-private-bubble"
          >
            <MaterialIcons color={tokens.color.slate} name="lock" size={16} />
            <Text style={styles.privateText}>{PRIVATE_INPUT_LABEL}</Text>
          </View>
        ) : (
          <View style={[styles.userBubble, pending && styles.pendingBubble]}>
            <Text selectable style={styles.userText}>
              {message.content}
            </Text>
          </View>
        )}
        {statusNote ? (
          <View style={styles.metaRow}>
            <Text style={styles.metaText}>{statusNote}</Text>
          </View>
        ) : null}
      </View>
    );
  }
  const citations = readCitations(message.citations_json);
  const rawChoices = readTripChoices(metadata.trip_choices);
  const choices =
    tripChoicesOverride && rawChoices && tripChoicesOverride.selection_turn_id === rawChoices.selection_turn_id
      ? tripChoicesOverride
      : rawChoices;

  return (
    <View style={styles.assistantWrap}>
      <View style={styles.assistantHead}>
        <View style={styles.avatar}>
          <MaterialIcons color={tokens.color.white} name="smart-toy" size={14} />
        </View>
        <Text style={styles.assistantLabel}>Trợ lý du lịch</Text>
      </View>
      <View style={styles.assistantBubble}>
        <Text selectable style={styles.answerText}>
          {message.content}
        </Text>
        {choices ? (
          <TripChoiceSelector
            loadingMore={loadingMoreChoices}
            onLoadMore={onLoadMoreChoices}
            onSelect={onSelectTrip}
            page={choices}
            selectedTripId={selectedTripId}
            selecting={selectingTrip}
          />
        ) : null}
        <AssistantSources citations={citations} />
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
  const [loadState, setLoadState] = useState<LoadState>(initialSessionId ? "loading" : "ready");
  const [attempt, setAttempt] = useState(0);
  const [messages, setMessages] = useState<Message[]>([]);
  const [pending, setPending] = useState<Message | null>(null);
  const [draft, setDraft] = useState(route.params?.initialQuestion ?? "");
  const [notice, setNotice] = useState<{ text: string; login?: boolean } | null>(null);
  const [selectedTrip, setSelectedTrip] = useState<TripChoice | null>(null);
  const [choicePages, setChoicePages] = useState<Record<string, TripChoicePage>>({});
  const [selectingTrip, setSelectingTrip] = useState(false);
  const [loadingMoreChoices, setLoadingMoreChoices] = useState(false);
  const [memorySuggestions, setMemorySuggestions] = useState<Record<string, MemoryProposalResult>>({});
  const seenSuggestionRuns = useRef<Set<string>>(new Set());
  const sending = useRef<{ text: string; fromDraft: boolean } | null>(null);

  const reloadMessages = useCallback(
    async (targetSessionId: string) => {
      const page = await api.listSessionMessages(targetSessionId, { limit: 30 });
      setMessages(upsert([], page.items ?? []));
    },
    [api]
  );

  const onSettled = useCallback((settled: AssistantRunResponse) => {
    setPending(null);
    const incoming: Message[] = [
      settled.user_message,
      ...(settled.assistant_message ? [settled.assistant_message] : [])
    ];
    setMessages((current) => upsert(current, incoming));
    if (settled.trip_choices) {
      const page = settled.trip_choices;
      setChoicePages((current) => ({ ...current, [page.selection_turn_id]: page }));
    }
    if (settled.selected_trip) {
      setSelectedTrip(settled.selected_trip);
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
  }, []);

  const handleError = useCallback(
    (kind: AssistantChatRunError) => {
      const turn = sending.current;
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

  const { phase, run, start, cancel } = useAssistantChatRun({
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
        await reloadMessages(initialSessionId);
        if (alive) setLoadState("ready");
      } catch (error) {
        if (alive) setLoadState(asApiClientError(error).kind);
      }
    })();
    return () => {
      alive = false;
    };
  }, [initialSessionId, reloadMessages, attempt]);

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
      } catch (error) {
        const failure = asApiClientError(error);
        if (failure.kind === "conflict") {
          setNotice({
            text: "Danh sách chuyến đã hết hạn hoặc thay đổi. Hãy yêu cầu tìm lại chuyến."
          });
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
    if (!text || phase !== "idle" || sending.current !== null) return;
    setNotice(null);
    sending.current = { text, fromDraft };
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

  if (loadState !== "ready") {
    return (
      <AppScreen style={styles.screen}>
        <ScreenHeader
          onBack={navigation.canGoBack() ? () => navigation.goBack() : undefined}
          title={title}
        />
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

  const displayedMessages = pending ? [pending, ...messages] : messages;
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

  return (
    <AppScreen style={styles.screen}>
      {focused ? dialog : null}
      <ScreenHeader
        onBack={navigation.canGoBack() ? () => navigation.goBack() : undefined}
        title={title}
      />
      {selectedTrip ? (
        <View style={styles.selectedTripBanner} testID="assistant-selected-trip-banner">
          <MaterialIcons color={tokens.color.roamBlueDeep} name="luggage" size={16} />
          <Text numberOfLines={1} style={styles.selectedTripText}>
            Đang xem: {selectedTrip.title?.trim() || destinationLabel(selectedTrip.destination_id)} ·{" "}
            {tripChoiceSubtitle(selectedTrip)}
          </Text>
        </View>
      ) : null}
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={styles.body}
      >
        {displayedMessages.length === 0 ? (
          <View style={styles.emptyWrap} testID="assistant-chat-empty">
            <Text style={styles.emptyTitle}>Trợ lý du lịch tự nhiên</Text>
            <Text style={styles.emptySubtitle}>
              Hỏi bất cứ điều gì về chuẩn bị hành lý, kinh nghiệm du lịch chung hoặc thông tin địa
              điểm tại Đà Lạt và Nha Trang.
            </Text>
            <View style={styles.chipsRow}>
              {QUICK_PROMPTS.map((chip) => (
                <Pressable
                  accessibilityRole="button"
                  key={chip.label}
                  onPress={() => void send(chip.question)}
                  style={({ pressed }) => [styles.chip, pressed && styles.chipPressed]}
                  testID={`assistant-chip-${chip.label}`}
                >
                  <Text style={styles.chipText}>{chip.label}</Text>
                </Pressable>
              ))}
            </View>
          </View>
        ) : (
          <FlatList
            contentContainerStyle={styles.listContent}
            data={displayedMessages}
            inverted
            keyExtractor={(item) => item.message_id}
            renderItem={({ item }) => {
              const meta = isRecord(item.metadata_json) ? item.metadata_json : {};
              const turnId =
                isRecord(meta.trip_choices) && typeof meta.trip_choices.selection_turn_id === "string"
                  ? meta.trip_choices.selection_turn_id
                  : null;
              return (
                <View>
                <AssistantMessageRow
                  loadingMoreChoices={loadingMoreChoices}
                  message={item}
                  onLoadMoreChoices={(tid, cur) => void handleLoadMoreChoices(tid, cur)}
                  onSelectTrip={(tid, choice) => void handleSelectTrip(tid, choice)}
                  pending={pending?.message_id === item.message_id}
                  selectedTripId={selectedTrip?.trip_id ?? null}
                  selectingTrip={selectingTrip}
                  tripChoicesOverride={turnId ? choicePages[turnId] ?? null : null}
                />
                {item.itinerary_proposal ? <ItineraryProposalCard proposal={item.itinerary_proposal} api={api} onOpen={(tripId) => navigation.navigate("ItineraryResult", { tripId, returnToChat: true })} /> : null}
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
            testID="assistant-chat-list"
          />
        )}

        {phase !== "idle" && stageText ? (
          <View
            accessibilityLiveRegion="polite"
            style={styles.stageBanner}
            testID="assistant-stage-banner"
          >
            <Text style={styles.stageText}>{stageText}</Text>
          </View>
        ) : null}

        {notice ? (
          <View accessibilityRole="alert" style={styles.notice} testID="assistant-chat-notice">
            <Text style={styles.noticeText}>{notice.text}</Text>
            {notice.login ? (
              <AppButton
                fullWidth={false}
                label="Đăng nhập lại"
                onPress={() => void logout()}
                variant="soft"
              />
            ) : null}
          </View>
        ) : null}

        <CompanionComposer
          bottomInset={insets.bottom}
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
