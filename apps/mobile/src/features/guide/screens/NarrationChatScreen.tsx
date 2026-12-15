import { ChatContent } from "../../../components/conversation/ChatContent";
import { useCallback, useContext, useEffect, useMemo, useRef, useState, type ComponentRef, type ReactNode } from "react";
import { ActivityIndicator, FlatList, Keyboard, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";
import { fetchPoiCatalog } from "../../../api/client/poiCatalogCache";

import { asApiClientError } from "../../../api/client/errors";
import type { MemoryProposal } from "../../../api/client/memoryApi";
import type { AgentSession, ChatPlanJob, DestinationCatalog, DestinationPoiSummary, Message, NarrationRequest, NarrationResponse, NarrationRunResponse, SessionPlanState } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { ChoiceChip } from "../../../components/FormControls";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { VoiceInputButton } from "../../../components/VoiceInputButton";
import { useVoiceInput } from "../../../components/useVoiceInput";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator } from "../../../components/BottomNavigator";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { useDestinationCovers } from "../../../components/trip/useDestinationCovers";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { materialIcon } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useMemoryDecisionMessages } from "../../profile/components/useMemoryDecisionMessages";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { isPrivateInputPlaceholder, PRIVATE_INPUT_LABEL } from "../../profile/privateInput";
import { TypingBubble } from "../../conversation/components/ChatParts";
import { styles as bubbles } from "../../conversation/components/ChatParts.styles";
import { PlanBoardCard } from "../../trip/components/PlanBoardCard";
import { ChatPlanInterruption, ChatPlanProgressBanner } from "../components/ChatPlanProgressBanner";
import { PlanMemoryRow } from "../components/PlanMemoryRow";
import { citedText, formatNarrationCitations, NarrationSourceButton, narrationCitations } from "../components/NarrationSources";
import { useChatPlanJobs } from "../hooks/useChatPlanJobs";
import { FAR_FROM_DESTINATION_METERS, formatNearbyDistance, nearbyPois, type NearbyPoiSuggestion } from "../narrationLocation";
import { styles } from "./NarrationChatScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "NarrationChat">;
const LocateIcon = materialIcon("my-location");
const SearchIcon = materialIcon("search");
const HistoryIcon = materialIcon("history");
const NewChatIcon = materialIcon("edit-square");
const RestoreIcon = materialIcon("restore");
const NearMeIcon = materialIcon("near-me");
export type NarrationOptions = NonNullable<RootStackParamList["NarrationChat"]>;
type Stage = NonNullable<NarrationRunResponse["current_stage"]>;
type PlanAction = NonNullable<NarrationRequest["action"]>;
type PlanningFields = Pick<NarrationResponse, "plan_proposal" | "created_plans">;
const stageLabels: Record<Stage, string> = {
  resolving: "Đang xác định ngữ cảnh…", retrieving: "Đang tìm tài liệu…", generating: "Đang soạn câu trả lời…",
  checking_citation: "Đang kiểm tra nguồn…", responding: "Đang hoàn tất câu trả lời…",
  retrieving_preferences: "Đang tải sở thích đã lưu…", clarifying: "Đang kiểm tra thông tin chuyến đi…",
  proposing_plan: "Đang chuẩn bị đề xuất…", planning_itinerary: "Đang lập lịch trình…", reviewing_itinerary: "Đang rà soát lịch trình…"
};

function errorCopy(error: unknown): string {
  const value = asApiClientError(error);
  if (value.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (value.kind === "conflict") return "Hội thoại đang có một lượt xử lý hoặc không còn phù hợp. Hãy kiểm tra lịch sử trước khi gửi lại.";
  if (value.kind === "validation_error") return "Câu hỏi hoặc địa điểm chưa hợp lệ. Hãy kiểm tra và thử lại.";
  if (value.status === 404) return "Phiên hoặc lượt xử lý không còn tồn tại. Hãy kiểm tra lịch sử hoặc mở hội thoại mới.";
  return "Chưa kết nối được dịch vụ trả lời. Câu hỏi vẫn được giữ; thử lại sẽ kiểm tra tiếp lượt đang xử lý.";
}

function hasPersistedTurn(items: Message[], response: NarrationResponse, priorMessageIds?: ReadonlySet<string>) {
  return items.some((item) => item.role === "assistant" && (
    item.run_id === response.run_id || (item.content === response.answer && !priorMessageIds?.has(item.message_id))
  ));
}

function hasJobDelivery(items: Message[], job: ChatPlanJob) {
  return items.some((message) => message.role === "assistant" && (
    message.message_id === job.result_message_id ||
    (message.metadata_json?.background_plan_delivery === true && message.metadata_json?.plan_job_id === job.job_id)
  ));
}

function awaitingProposalIds(items: Message[]) {
  return new Set(items.flatMap(({ plan_proposal: proposal }) =>
    proposal?.status === "awaiting_approval" ? [proposal.proposal_id] : []));
}

function mergeMessages(existing: Message[], incoming: Message[]): Message[] {
  const byId = new Map(existing.map((item) => [item.message_id, item]));
  for (const item of incoming) {
    if (item.role === "user" || item.role === "assistant") {
      byId.set(item.message_id, item);
    }
  }
  return [...byId.values()];
}

function applySessionPlanState(items: Message[], planState: SessionPlanState): Message[] {
  const proposalsByMessage = new Map(
    (planState.proposals ?? []).map((entry) => [entry.message_id, entry.plan_proposal])
  );
  const plansByMessage = new Map(
    (planState.created_plans ?? []).map((entry) => [entry.message_id, entry.created_plans])
  );
  if (!proposalsByMessage.size && !plansByMessage.size) return items;
  return items.map((item) => {
    const nextProposal = proposalsByMessage.get(item.message_id);
    const nextPlans = plansByMessage.get(item.message_id);
    if (nextProposal === undefined && nextPlans === undefined) return item;
    return {
      ...item,
      ...(nextProposal !== undefined ? { plan_proposal: nextProposal } : {}),
      ...(nextPlans !== undefined ? { created_plans: nextPlans } : {})
    };
  });
}

export function NarrationChatScreen({ route, navigation }: Props) {
  const root = !navigation.canGoBack?.();
  const [focused, setFocused] = useState(() => navigation.isFocused?.() ?? true);
  useEffect(() => {
    const focus = navigation.addListener?.("focus", () => setFocused(true));
    const blur = navigation.addListener?.("blur", () => setFocused(false));
    return () => { focus?.(); blur?.(); };
  }, [navigation]);
  return <NarrationConversation key={route.key} options={route.params ?? {}}
    focused={focused}
    onBack={root ? undefined : () => navigation.goBack()}
    onHistory={() => navigation.navigate("AgentSessions")}
    onNew={(destinationId, initialQuestion) => navigation.push("NarrationChat", { destinationId, initialQuestion, chatIntent: "knowledge" })}
    onOpenAssistant={() => navigation.push("AssistantChat")}
    onOpenPlan={(tripId) => navigation.navigate("ItineraryResult", { tripId, returnToChat: true })}
    footer={root ? <BottomNavigator activeTab="sessions" onSelect={(tab) => navigateFooterTab(navigation, tab, "sessions")} /> : undefined} />;
}

export function TripNarrationScreen({ route, navigation }: NativeStackScreenProps<RootStackParamList, "TripAssistant">) {
  return <NarrationConversation key={route.key} options={{ ...route.params, title: "Hỏi đáp địa điểm có nguồn" }} onBack={() => navigation.goBack()}
    onHistory={() => navigation.navigate("AgentSessions")}
    onNew={(destinationId, initialQuestion) => navigation.push("NarrationChat", { destinationId, initialQuestion })} />;
}

export function NarrationConversation({ options, onBack, onHistory, onNew, onOpenAssistant, onOpenPlan, footer, focused = true }: {
  options: NarrationOptions; onBack?: () => void; onHistory?: () => void;
  onNew?: (destinationId?: string, initialQuestion?: string) => void; onOpenAssistant?: () => void; onOpenPlan?: (tripId: string) => void; footer?: ReactNode; focused?: boolean;
}) {
  const [historyKnowledgeOnly, setHistoryKnowledgeOnly] = useState(false);
  const chatIntent = options.poiId || options.tripId || historyKnowledgeOnly ? "knowledge" : (options.chatIntent ?? "knowledge");
  const { api, memoryApi } = useAuth();
  const insets = useContext(SafeAreaInsetsContext) ?? { top: 0, right: 0, bottom: 0, left: 0 };
  const [keyboardOpen, setKeyboardOpen] = useState(false);
  const { offer, dialog } = useMemorySuggestion();
  const [planMemory, setPlanMemory] = useState<Readonly<Record<string, MemoryProposal[]>>>({});
  const { messages: decisions, record } = useMemoryDecisionMessages();
  const [destinations, setDestinations] = useState<DestinationCatalog["items"]>([]);
  const [destination, setDestination] = useState(options.destinationId ?? "");
  const [session, setSession] = useState<AgentSession | null>(null);
  const [tripId, setTripId] = useState(options.tripId);
  const [pois, setPois] = useState<DestinationPoiSummary[]>([]);
  const [poiIds, setPoiIds] = useState<string[]>(options.poiId ? [options.poiId] : []);
  const [language, setLanguage] = useState<"auto" | "vi" | "en">("auto");
  const [mode, setMode] = useState<"short" | "detailed">("short");
  const [question, setQuestion] = useState(options.initialQuestion ?? "");
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(true);
  const [initializationFailed, setInitializationFailed] = useState(false);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState(false);
  const [historyRetrying, setHistoryRetrying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState<Stage | null>(null);
  const [planProgress, setPlanProgress] = useState<NarrationRunResponse["plan_progress"]>(null);
  const [resolvedProposalIds, setResolvedProposalIds] = useState<ReadonlySet<string>>(() => new Set());
  const [staleProposalIds, setStaleProposalIds] = useState<ReadonlySet<string>>(() => new Set());
  const [dismissedApprovalJobs, setDismissedApprovalJobs] = useState<ReadonlySet<string>>(() => new Set());
  const [lastTurn, setLastTurn] = useState<{ question: string; result: NarrationResponse } | null>(null);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [sheet, setSheet] = useState<{ open: boolean; kind: "scope" | "location" | "settings" }>({ open: false, kind: "scope" });
  const [filter, setFilter] = useState("");
  const [switchDestination, setSwitchDestination] = useState<string | null>(null);
  const [locationStep, setLocationStep] = useState<"consent" | "locating" | "results">("consent");
  const [locationGranted, setLocationGranted] = useState(false);
  const [locationBusy, setLocationBusy] = useState(false);
  const [nearby, setNearby] = useState<NearbyPoiSuggestion[]>([]);
  const [locationNote, setLocationNote] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [restoring, setRestoring] = useState(false);
  const [catalogAttempt, setCatalogAttempt] = useState(0);
  const alive = useRef(true);
  const sending = useRef(false);
  const historyEpoch = useRef(0);
  const historyRetryEpoch = useRef<number | null>(null);
  const messagesRef = useRef<Message[]>([]);
  const lastCursorRef = useRef<{ sessionId: string; cursor: string } | null>(null);
  const pendingPlanningClarification = useRef<{ response: NarrationResponse; priorMessageIds: ReadonlySet<string> } | null>(null);
  const locationEpoch = useRef(0);
  const activeRun = useRef<{ id: string; destination: string } | null>(null);
  const offeredRun = useRef<string | null>(null);
  const pendingRequest = useRef<NarrationRequest | null>(null);
  const transcript = useRef<ComponentRef<typeof FlatList<Message>>>(null);
  const followBottom = useRef(true);
  const userScrolling = useRef(false);
  const contentHeight = useRef(0);
  const preferredLanguage = useRef<"vi" | "en">(options.language ?? "vi");
  const jobSessionId = chatIntent === "auto" && !tripId ? session?.agent_session_id : undefined;
  const background = useChatPlanJobs(api, jobSessionId, focused);
  const pendingDelivery = background.jobs.find((job) => job.agent_session_id === jobSessionId && job.status !== "running" &&
    (job.status !== "cancelled" || job.completed_count > 0) && !hasJobDelivery(messages, job));
  const interruptedApproval = background.jobs.find((job) => job.agent_session_id === jobSessionId &&
    job.status === "cancelled" && job.completed_count === 0 && Boolean(job.summary_answer) && !dismissedApprovalJobs.has(job.job_id));
  const displayedJob = background.active ?? pendingDelivery ?? interruptedApproval;
  useEffect(() => { alive.current = true; return () => { alive.current = false; historyEpoch.current++; locationEpoch.current++; }; }, []);
  useEffect(() => {
    const showEvent = Platform.OS === "ios" ? "keyboardWillShow" : "keyboardDidShow";
    const hideEvent = Platform.OS === "ios" ? "keyboardWillHide" : "keyboardDidHide";
    const show = Keyboard.addListener(showEvent, () => {
      setKeyboardOpen(true);
      if (followBottom.current) transcript.current?.scrollToEnd({ animated: true });
    });
    const hide = Keyboard.addListener(hideEvent, () => setKeyboardOpen(false));
    return () => { show.remove(); hide.remove(); };
  }, []);

  const beginHistoryScope = useCallback(() => {
    if (historyRetryEpoch.current !== null) {
      historyRetryEpoch.current = null;
      setHistoryRetrying(false);
    }
    return ++historyEpoch.current;
  }, []);
  const isCurrentHistory = useCallback((epoch: number) => alive.current && historyEpoch.current === epoch, []);

  const history = useCallback(async (id: string, epoch: number, incremental = false) => {
    const canIncremental = incremental && lastCursorRef.current?.sessionId === id && Boolean(lastCursorRef.current.cursor);
    const fetched: Message[] = [];
    const seen = new Set<string>();
    let cursor: string | undefined = canIncremental ? lastCursorRef.current!.cursor : undefined;
    let tailCursor: string | null = canIncremental ? lastCursorRef.current!.cursor : null;
    do {
      if (!isCurrentHistory(epoch)) return null;
      const page = await api.listSessionMessages(id, { limit: 100, ...(cursor ? { cursor } : {}) });
      if (!isCurrentHistory(epoch)) return null;
      fetched.push(...(page.items ?? []));
      if (page.last_cursor) tailCursor = page.last_cursor;
      cursor = page.has_more && page.next_cursor ? page.next_cursor : undefined;
      if (cursor && seen.has(cursor)) throw new Error("Repeated history cursor");
      if (cursor) seen.add(cursor);
    } while (cursor);
    if (tailCursor) {
      lastCursorRef.current = { sessionId: id, cursor: tailCursor };
    } else if (!canIncremental) {
      lastCursorRef.current = null;
    }
    let items = canIncremental
      ? mergeMessages(messagesRef.current, fetched)
      : fetched.filter((item) => item.role === "user" || item.role === "assistant");
    if (
      canIncremental &&
      api.getSessionPlanState &&
      items.some((item) => Boolean(item.plan_proposal) || Boolean(item.created_plans?.length))
    ) {
      const planState = await api.getSessionPlanState(id);
      if (!isCurrentHistory(epoch)) return null;
      items = applySessionPlanState(items, planState);
    }
    const pending = pendingPlanningClarification.current;
    const stale = pending !== null && !hasPersistedTurn(items, pending.response, pending.priorMessageIds);
    if (!stale) pendingPlanningClarification.current = null;
    messagesRef.current = items;
    setMessages(items);
    setStaleProposalIds(stale ? awaitingProposalIds(items) : new Set());
    setHistoryError(stale);
    return items;
  }, [api, isCurrentHistory]);

  useEffect(() => {
    if (!focused || loading || busy || historyRetrying || !pendingDelivery || !jobSessionId) return;
    const epoch = historyEpoch.current;
    let current = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function refresh(id: string, job: ChatPlanJob, attempt: number) {
      if (!current || !isCurrentHistory(epoch)) return;
      try {
        const items = await history(id, epoch, true);
        if (!items || hasJobDelivery(items, job)) return;
      } catch {
        if (!current || !isCurrentHistory(epoch)) return;
      }
      if (!current || !isCurrentHistory(epoch)) return;
      if (attempt < 2) {
        timer = setTimeout(() => void refresh(id, job, attempt + 1), 500 * 2 ** attempt);
      } else if (job.result_message_id) {
        setHistoryError(true);
      }
    }
    void refresh(jobSessionId, pendingDelivery, 0);
    return () => { current = false; clearTimeout(timer); };
  }, [busy, focused, history, historyRetrying, isCurrentHistory, jobSessionId, loading, pendingDelivery]);

  useEffect(() => {
    let active = true;
    const epoch = beginHistoryScope();
    setLoading(true); setError(null); setInitializationFailed(false);
    void (async () => {
      try {
        const catalog = await api.getDestinations();
        let existing = options.agentSessionId ? await api.getAgentSession(options.agentSessionId) : null;
        if (!existing && options.tripId && api.listTripAssistantSessions) {
          const page = await api.listTripAssistantSessions(options.tripId);
          existing = (page.items ?? []).filter((item) => item.status === "active" && item.trip_id === options.tripId && item.destination_id === options.destinationId).sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0] ?? null;
        }
        if (!active) return;
        if (existing && options.tripId && existing.trip_id !== options.tripId) throw new Error("Invalid trip context");
        setDestinations(catalog.items); setSession(existing);
        setTripId(existing?.trip_id ?? options.tripId);
        setDestination(existing?.destination_id ?? options.destinationId ?? catalog.items[0]?.destination_id ?? "");
        if (existing) {
          const items = await history(existing.agent_session_id, epoch);
          if (!active || !items || !isCurrentHistory(epoch)) return;
          setHistoryKnowledgeOnly(
            Boolean(options.agentSessionId) &&
            !items.some((item) => item.metadata_json?.request_intent === "auto" ||
              item.metadata_json?.intent === "trip" || item.plan_proposal || item.created_plans?.length),
          );
          const prior = [...items]
            .reverse()
            .find(
              (item) =>
                item.role === "user" &&
                item.metadata_json?.outcome !== "out_of_scope" &&
                item.metadata_json?.intent !== "out_of_scope"
            );
          if (!options.poiId && Array.isArray(prior?.metadata_json?.poi_ids)) setPoiIds(prior.metadata_json.poi_ids.filter((value): value is string => typeof value === "string"));
        } else {
          setHistoryKnowledgeOnly(false);
        }
      } catch (caught) { if (active) { setInitializationFailed(true); setError(errorCopy(caught)); } }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [api, attempt, beginHistoryScope, history, isCurrentHistory, options.agentSessionId, options.destinationId, options.poiId, options.tripId]);

  useEffect(() => {
    let active = true;
    locationEpoch.current++; setNearby([]); setLocationNote(""); setLocationGranted(false); setLocationStep("consent"); setPois([]); setCatalogError(false);
    if (!destination) return;
    setCatalogLoading(true);
    void fetchPoiCatalog(api, destination).then((catalog) => { if (active) { setPois(catalog.items); setCatalogLoading(false); } })
      .catch(() => { if (active) { setCatalogError(true); setCatalogLoading(false); } });
    return () => { active = false; };
  }, [api, destination, catalogAttempt]);

  const finish = async (response: NarrationResponse, text: string, current: AgentSession, epoch: number) => {
    preferredLanguage.current = response.language;
    // Keep the pending user bubble until the persisted turn replaces it (cleared with `busy` in send's finally);
    // clearing it here made the transcript shrink, then grow again after the history round trip.
    activeRun.current = null; pendingRequest.current = null;
    if (response.plan_job) {
      background.track(response.plan_job);
      setBusy(false);
      sending.current = false;
    }
    if (response.status === "generation_failed" && !response.plan_proposal && !response.created_plans?.length) { setQuestion((draft) => draft || text); setError("Chưa tạo được câu trả lời hợp lệ. Đây là lỗi xử lý, không phải kết luận kho thiếu thông tin. Bạn có thể thử lại."); return; }
    if (response.status === "provider_unavailable" && !response.created_plans?.length) { setQuestion((draft) => draft || text); setError(response.error_code === "timeout" ? "Tạo câu trả lời quá thời gian chờ. Bạn có thể thử lại." : "Dịch vụ trả lời tạm thời gián đoạn hoặc đang giới hạn lượt gọi. Bạn có thể thử lại."); return; }
    const transientClarification = response.status === "needs_clarification" && response.persisted === false;
    const planningClarification = response.status === "needs_clarification" && chatIntent === "auto" &&
      !transientClarification && (response.persisted === true || Boolean(response.progress?.some((step) => step.stage === "clarifying")));
    if (response.status === "needs_clarification" && !planningClarification) {
      if (transientClarification) {
        setQuestion("");
        setSession({ ...current, destination_id: destination });
      }
      setLastTurn({ question: text, result: response }); return;
    }
    if (planningClarification) {
      pendingPlanningClarification.current = {
        response, priorMessageIds: new Set(messagesRef.current.map((item) => item.message_id)),
      };
    }
    setQuestion("");
    if (response.outcome !== "out_of_scope") {
      setPoiIds(planningClarification ? [] : (response.poi_ids ?? []));
    }
    setSession({ ...current, destination_id: destination });
    try {
      const items = await history(current.agent_session_id, epoch, true);
      if (!items || !isCurrentHistory(epoch)) return;
      const persisted = planningClarification ? !pendingPlanningClarification.current : hasPersistedTurn(items, response);
      setLastTurn(persisted || !response.answer ? null : { question: text, result: response });
    } catch {
      if (isCurrentHistory(epoch)) {
        if (planningClarification) setStaleProposalIds(awaitingProposalIds(messagesRef.current));
        setLastTurn({ question: text, result: response }); setHistoryError(true);
      }
    }
  };

  const send = async (text = pendingRequest.current?.question ?? question.trim(), scope = poiIds, nextMode = mode, planAction?: { action: PlanAction; proposal_id: string }) => {
    if (loading || initializationFailed || sending.current || !text || text.length > 500 || !destination || session?.status === "archived") return;
    if (!planAction) setQuestion("");
    const epoch = beginHistoryScope();
    sending.current = true; setBusy(true); setError(null); setStage(null); setPlanProgress(null); followBottom.current = true; userScrolling.current = false;
    let current = session;
    try {
      if (!current) {
        const title = chatIntent === "auto" ? "Trò chuyện với trợ lý" : `Hỏi đáp · ${pois.find((item) => scope.includes(item.poi_id))?.name_vi ?? destinations.find((item) => item.destination_id === destination)?.name_vi ?? "Du lịch"}`;
        current = tripId && api.createTripAssistantSession
          ? await api.createTripAssistantSession(tripId, { destination_id: destination, title })
          : await api.createAgentSession({ destination_id: destination, title });
        if (!isCurrentHistory(epoch)) return;
        setSession(current);
      }
      if (!pendingRequest.current) pendingRequest.current = { destination_id: destination, question: text, language, preferred_language: preferredLanguage.current, mode: nextMode, agent_session_id: current.agent_session_id, poi_ids: scope, intent: chatIntent, client_turn_id: `turn-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`, ...planAction };
      const submitted = pendingRequest.current;
      setPendingQuestion(submitted.question); setLastTurn(null);
      let run = activeRun.current ? await api.getNarrationRun(activeRun.current.id, activeRun.current.destination) : await api.startNarrationRun(submitted);
      if (!isCurrentHistory(epoch)) return;
      activeRun.current = { id: run.run_id, destination: submitted.destination_id };
      const deadline = Date.now() + 195_000;
      while (isCurrentHistory(epoch)) {
        if (
          run.memory_suggestion &&
          offeredRun.current !== run.run_id &&
          run.result?.outcome !== "out_of_scope" &&
          (chatIntent !== "auto" || run.status !== "running")
        ) {
          offeredRun.current = run.run_id;
          const suggestion = run.memory_suggestion;
          const proposalId = run.result?.plan_proposal?.status === "awaiting_approval" ? run.result.plan_proposal.proposal_id : null;
          // Planning chat: ordinary preferences wait for the proposal and appear inline under it.
          if (chatIntent === "auto" && proposalId && suggestion.status === "proposed") {
            const current = suggestion.proposals.filter((item) => Date.parse(item.confirmation_expires_at) > Date.now());
            if (current.length) setPlanMemory((previous) => ({ ...previous, [proposalId]: current }));
          } else {
            offer(suggestion, undefined, record(current.agent_session_id));
          }
        }
        setStage(run.current_stage ?? null);
        // Same progress → same state object, so a poll without news does not re-render the transcript.
        const nextProgress = run.plan_progress ?? null;
        setPlanProgress((previous) => previous?.plan_index === nextProgress?.plan_index && previous?.plan_count === nextProgress?.plan_count ? previous : nextProgress);
        if (run.status !== "running") break;
        if (Date.now() > deadline) throw new Error("Polling deadline exceeded");
        await new Promise((resolve) => setTimeout(resolve, 650));
        if (!isCurrentHistory(epoch)) return;
        run = await api.getNarrationRun(run.run_id, submitted.destination_id);
      }
      if (!isCurrentHistory(epoch)) return;
      if (!run.result) { activeRun.current = null; pendingRequest.current = null; throw new Error("Run failed or expired"); }
      const resolvedId = submitted.proposal_id ?? (run.result.plan_proposal?.status !== "awaiting_approval" ? run.result.plan_proposal?.proposal_id : undefined);
      if (resolvedId) setResolvedProposalIds((previous) => new Set([...previous, resolvedId]));
      await finish(run.plan_job && !run.result.plan_job ? { ...run.result, plan_job: run.plan_job } : run.result, submitted.question, current, epoch);
    } catch (caught) {
      if (isCurrentHistory(epoch)) {
        if (!planAction) setQuestion((draft) => draft || text);
        if ([404, 409].includes(asApiClientError(caught).status ?? 0)) { activeRun.current = null; pendingRequest.current = null; setPendingQuestion(""); }
        setError(errorCopy(caught));
      }
    } finally { if (isCurrentHistory(epoch)) { sending.current = false; setBusy(false); setPendingQuestion(""); } }
  };

  const retryHistory = async () => {
    if (!session || loading || sending.current || historyRetryEpoch.current !== null) return;
    const epoch = ++historyEpoch.current;
    historyRetryEpoch.current = epoch;
    setHistoryRetrying(true);
    try {
      const items = await history(session.agent_session_id, epoch, true);
      if (items && isCurrentHistory(epoch)) {
        setLastTurn((turn) => turn && turn.result.persisted !== false && items.some((item) =>
          item.role === "assistant" && item.run_id === turn.result.run_id &&
          item.metadata_json?.background_plan_delivery !== true) ? null : turn);
      }
    } catch {
      if (isCurrentHistory(epoch)) setHistoryError(true);
    } finally {
      if (isCurrentHistory(epoch)) {
        historyRetryEpoch.current = null;
        setHistoryRetrying(false);
      }
    }
  };

  const openSheet = (kind: "scope" | "location" | "settings") => setSheet({ open: true, kind });
  const closeSheet = () => {
    locationEpoch.current++;
    setLocationBusy(false);
    setSheet((current) => ({ ...current, open: false }));
  };
  const locate = async () => {
    setLocationStep("locating"); setLocationBusy(true); setLocationNote("");
    const epoch = ++locationEpoch.current;
    try {
      const suggestions = await nearbyPois(pois);
      if (alive.current && epoch === locationEpoch.current) {
        setLocationGranted(true);
        setNearby(suggestions);
        setLocationStep("results");
      }
    } catch {
      if (alive.current && epoch === locationEpoch.current) {
        setLocationGranted(false);
        setLocationNote("Không lấy được vị trí hoặc bạn đã từ chối. Bạn vẫn có thể tìm và chọn địa điểm thủ công.");
        openSheet("scope");
      }
    } finally {
      if (alive.current && epoch === locationEpoch.current) setLocationBusy(false);
    }
  };
  const openLocationFlow = () => {
    if (!pois.length || busy) return;
    setLocationNote("");
    openSheet("location");
    if (locationGranted) {
      void locate();
    } else {
      setLocationStep("consent");
    }
  };
  const switchToManualScope = () => {
    locationEpoch.current++;
    setLocationBusy(false);
    openSheet("scope");
  };
  const restore = async () => {
    if (!session || restoring) return;
    setRestoring(true); setError(null);
    try { const updated = await api.updateAgentSession(session.agent_session_id, { status: "active" }); if (alive.current) setSession(updated); }
    catch (caught) { if (alive.current) setError(asApiClientError(caught).kind === "conflict" ? "Không thể khôi phục vì trạng thái đã thay đổi. Hãy tải lại danh sách hội thoại." : errorCopy(caught)); }
    finally { if (alive.current) setRestoring(false); }
  };
  const choosePoi = (id: string) => { setPoiIds([id]); closeSheet(); setFilter(""); };
  const choice = (label: string, selected: boolean, action: () => void, disabled = false) => <Pressable key={label} accessibilityRole="button" accessibilityState={{ selected, disabled }} disabled={disabled} onPress={action} style={[styles.option, selected && styles.selected]}><Text style={styles.optionText}>{label}</Text></Pressable>;
  const selected = poiIds.map((id) => pois.find((item) => item.poi_id === id)).filter((item): item is DestinationPoiSummary => Boolean(item));
  const destinationName = destinations.find((item) => item.destination_id === destination)?.name_vi ?? "Chọn điểm đến";
  const contextLabel = selected.length ? `${selected.map((item) => item.name_vi).join(" và ")} · ${destinationName}` : `Khám phá · ${destinationName}`;
  const archived = session?.status === "archived";
  const isLegacyGeneral = Boolean(options.legacyGeneralChat || session?.legacy_general_chat);
  const locked = busy || Boolean(pendingRequest.current);
  const voice = useVoiceInput({ value: question, onChange: setQuestion, maxLength: 500, disabled: locked || loading || initializationFailed || archived || isLegacyGeneral, language: language === "en" ? "en-US" : language === "vi" ? "vi-VN" : preferredLanguage.current === "en" ? "en-US" : "vi-VN" });
  const coverIds = (chatIntent === "auto" || isLegacyGeneral) ? [...messages.flatMap((message) => message.created_plans ?? []), ...(lastTurn?.result.created_plans ?? [])]
    .filter((card) => !card.is_deleted && card.destination_id !== destination).map((card) => card.destination_id) : [];
  const covers = useDestinationCovers(api, coverIds);
  const currentCover = pois.find((poi) => Boolean(poi.primary_image?.image_url));
  const renderProposal = (proposal: PlanningFields["plan_proposal"]) => {
    if (isLegacyGeneral || chatIntent !== "auto" || proposal?.status !== "awaiting_approval") return null;
    const disabled = locked || archived || resolvedProposalIds.has(proposal.proposal_id) || staleProposalIds.has(proposal.proposal_id);
    return (
      <View style={styles.proposalActions}>
        <AppButton
          label="Đồng ý tạo kế hoạch"
          accessibilityLabel="Đồng ý tạo kế hoạch"
          size="compact"
          fullWidth={false}
          disabled={disabled}
          testID={`chat-plan-approve-${proposal.proposal_id}`}
          onPress={() => void send("Đồng ý tạo kế hoạch", [], mode, { action: "approve_plan", proposal_id: proposal.proposal_id })}
        />
        <AppButton
          label="Huỷ"
          accessibilityLabel="Huỷ"
          size="compact"
          variant="outline"
          fullWidth={false}
          disabled={disabled}
          testID={`chat-plan-cancel-${proposal.proposal_id}`}
          onPress={() => void send("Huỷ", [], mode, { action: "cancel_plan", proposal_id: proposal.proposal_id })}
        />
      </View>
    );
  };
  const renderCreatedPlans = (cards: PlanningFields["created_plans"]) => (chatIntent === "auto" || isLegacyGeneral)
    ? cards?.map((card) => <PlanBoardCard key={card.trip_id} trip={card}
        destinationName={destinations.find((item) => item.destination_id === card.destination_id)?.name_vi}
        cover={card.destination_id === destination && currentCover?.primary_image
          ? { image: currentCover.primary_image, category: currentCover.category ?? null }
          : covers[card.destination_id]}
        onOpen={() => onOpenPlan?.(card.trip_id)} />) : null;
  const renderPlanMemory = (proposal: PlanningFields["plan_proposal"]) => {
    const proposals = chatIntent === "auto" && proposal ? planMemory[proposal.proposal_id] : undefined;
    if (!proposals?.length || !session) return null;
    const sessionId = session.agent_session_id;
    return <PlanMemoryRow proposals={proposals} disabled={archived}
      onSave={async (item) => { await memoryApi.confirmMemoryProposal(item.proposal_id); }}
      onDiscard={async (item) => { await memoryApi.declineMemoryProposal(item.proposal_id); }}
      onNeedsDialog={(item) => offer({ status: "proposed", message: "Đề xuất sở thích", proposals: [item] }, undefined, record(sessionId))} />;
  };
  const renderAssistantTurn = (
    content: string,
    citations: ReturnType<typeof narrationCitations>,
    planning: PlanningFields,
    key?: string,
    outOfScope = false
  ) => (
    <View key={key} style={styles.assistantTurn}>
      <View style={styles.aiHead}><View style={styles.avatar}><MaterialIcons color={tokens.color.white} name="smart-toy" size={14} /></View><Text style={styles.aiHeadText}>Trợ lý</Text></View>
      <View style={[bubbles.bubble, bubbles.assistantBubble]}>
        {outOfScope ? (
          <View style={styles.scopeNoticeTag} testID="place-qa-scope-notice">
            <MaterialIcons color={tokens.color.slate} name="info-outline" size={13} />
            <Text style={styles.scopeNoticeTagText}>Phạm vi hỏi đáp địa điểm</Text>
          </View>
        ) : null}
        <ChatContent content={outOfScope ? content : formatNarrationCitations(content, citations)} renderText={citedText} style={bubbles.assistantText} />
        {outOfScope ? null : <NarrationSourceButton citations={citations} />}
        {outOfScope ? null : renderProposal(planning.plan_proposal)}
        {outOfScope ? null : renderPlanMemory(planning.plan_proposal)}
      </View>
      {outOfScope ? null : renderCreatedPlans(planning.created_plans)}
    </View>
  );
  const renderMessage = (message: Message) => message.role === "user"
    ? isPrivateInputPlaceholder(message.content)
      ? <View key={message.message_id} accessibilityLabel={PRIVATE_INPUT_LABEL} style={[bubbles.bubble, bubbles.userBubble, styles.privateBubble]}><MaterialIcons color={tokens.color.slate} name="lock" size={16} /><Text style={styles.privateText}>{PRIVATE_INPUT_LABEL}</Text></View>
      : <View key={message.message_id} style={[bubbles.bubble, bubbles.userBubble]}><Text selectable style={bubbles.userText}>{message.content}</Text></View>
    : renderAssistantTurn(
        message.content,
        narrationCitations(message.citations_json),
        message,
        message.message_id,
        message.metadata_json?.outcome === "out_of_scope" || message.metadata_json?.intent === "out_of_scope"
      );
  const contextPhoto = selected[0]?.primary_image ?? null;
  const clarification = lastTurn?.result.status === "needs_clarification" ? lastTurn.result : null;
  const suggestedDestination = onNew ? clarification?.suggested_destination_id : null;
  const sendDisabled = voice.active || locked || loading || initializationFailed || !question.trim() || !destination || !destinations.length;
  const transcriptItems = useMemo(
    () =>
      [...messages, ...decisions.filter((item) => item.agent_session_id === session?.agent_session_id)].sort(
        (a, b) => Date.parse(a.created_at) - Date.parse(b.created_at)
      ),
    [decisions, messages, session?.agent_session_id]
  );
  const showWelcome = !loading && !initializationFailed && !messages.length && !lastTurn;
  const showQuickPoiChips = !archived && !isLegacyGeneral && Boolean(selected.length) && !locked;
  const hasListHeader = loading || archived || isLegacyGeneral || showWelcome;
  const listHeader = hasListHeader ? (
    <View style={styles.transcriptSection}>
      {loading ? <ActivityIndicator accessibilityLabel="Đang tải hội thoại" color={tokens.color.roamBlue} /> : null}
      {archived ? <View style={styles.archived}><MaterialIcons color={tokens.color.cautionAmber} name="archive" size={20} /><View style={styles.archivedCopy}><Text style={styles.archivedTitle}>Hội thoại đã lưu trữ</Text><Text style={styles.archivedText}>Khôi phục hội thoại để mở lại.</Text></View></View> : null}
      {isLegacyGeneral ? <View style={styles.archived} testID="legacy-general-chat-banner"><MaterialIcons color={tokens.color.roamBlue} name="history" size={20} /><View style={styles.archivedCopy}><Text style={styles.archivedTitle}>Phiên trợ lý cũ (chỉ đọc)</Text><Text style={styles.archivedText}>Lịch sử cũ vẫn được giữ nguyên. Để hỏi tiếp hoặc lập/sửa lịch trình có xem trước, hãy mở Trợ lý du lịch mới.</Text></View></View> : null}
      {showWelcome ? <View style={styles.welcome}><View style={styles.welcomeIcon}><MaterialIcons color={tokens.color.roamBlue} name="travel-explore" size={26} /></View><Text style={styles.welcomeTitle}>{selected.length ? `Bạn muốn biết gì về ${selected.map((item) => item.name_vi).join(" và ")}?` : "Bạn muốn khám phá điều gì?"}</Text><Text style={styles.welcomeText}>{chatIntent === "auto"
        ? "Hỏi về điểm đến hoặc cho tôi biết bạn muốn đi đâu để cùng lên kế hoạch."
        : "Hỏi về lịch sử, văn hóa, kiến trúc hoặc so sánh các địa điểm. Không cần tạo chuyến đi để hỏi."}</Text><View style={[styles.row, styles.rowCenter]}><ChoiceChip Icon={LocateIcon} label="Tôi đang ở đây" onPress={openLocationFlow} selected={false} /><ChoiceChip Icon={SearchIcon} label="Tìm địa điểm" onPress={() => openSheet("scope")} selected={false} /></View></View> : null}
    </View>
  ) : undefined;
  const showDetailChip = !locked && !archived && messages.some((message) => message.role === "assistant" && narrationCitations(message.citations_json).length);
  const showPendingUser = Boolean(pendingQuestion && busy);
  const askQuick = (label: string) => {
    const titles = selected.map((item) => item.name_vi).join(" và ");
    const text = label === "Giới thiệu nhanh" ? `Giới thiệu ${titles}` : `${label} của ${titles} có gì nổi bật?`;
    setQuestion(text); void send(text, poiIds, label === "Giới thiệu nhanh" ? "short" : mode);
  };
  const askDetail = () => { setMode("detailed"); setQuestion("Chi tiết hơn"); void send("Chi tiết hơn", poiIds, "detailed"); };
  const quickChips: Array<{ label: string; onPress: () => void }> = [
    ...(showQuickPoiChips ? ["Giới thiệu nhanh", "Lịch sử", "Kiến trúc"].map((label) => ({ label, onPress: () => askQuick(label) })) : []),
    ...(showDetailChip ? [{ label: "Chi tiết hơn", onPress: askDetail }] : [])
  ];
  const showLastTurn = Boolean(lastTurn?.result.answer);
  const showClarificationRow = Boolean(lastTurn && (clarification?.clarification_options?.length || suggestedDestination));
  const hasListFooter = showPendingUser || showLastTurn || showClarificationRow || busy || historyError || Boolean(error);
  const listFooter = hasListFooter ? (
    <View style={styles.transcriptSection}>
      {showPendingUser ? <View style={[bubbles.bubble, bubbles.userBubble]}><Text style={bubbles.userText}>{pendingQuestion}</Text></View> : null}
      {showLastTurn && lastTurn?.result.answer ? <><View style={[bubbles.bubble, bubbles.userBubble]}><Text style={bubbles.userText}>{lastTurn.question}</Text></View>{renderAssistantTurn(lastTurn.result.answer, narrationCitations(lastTurn.result.citations), lastTurn.result, undefined, lastTurn.result.outcome === "out_of_scope")}</> : null}
      {showClarificationRow ? <View style={styles.row}>{clarification?.clarification_options?.map((item) => <ChoiceChip key={item.poi_id} label={item.title} selected={false} onPress={() => { if (busy) return; choosePoi(item.poi_id); void send(lastTurn!.question, [item.poi_id], mode); }} />)}{suggestedDestination && onNew ? <AppButton label="Mở hội thoại ở điểm đến đó" onPress={() => onNew(suggestedDestination, lastTurn!.question)} /> : null}</View> : null}
      {busy ? <View accessibilityLiveRegion="polite"><TypingBubble label={stage ? stageLabels[stage] : "Đang gửi câu hỏi…"} />{planProgress ? <Text style={styles.caption}>Đang tạo kế hoạch {planProgress.plan_index}/{planProgress.plan_count}…</Text> : null}</View> : null}
      {historyError ? <View style={styles.panel}><Text style={styles.error}>Chưa tải lại được lịch sử. Không cần gửi lại câu hỏi đã trả lời.</Text><AppButton label="Tải lại lịch sử" variant="outline" disabled={locked || loading || historyRetrying} onPress={() => void retryHistory()} /></View> : null}
      {error ? <View accessibilityRole="alert" style={styles.panel}><Text style={styles.error}>{error}</Text><AppButton label={initializationFailed ? "Thử kết nối lại" : activeRun.current ? "Kiểm tra lượt đang xử lý" : "Thử lại câu hỏi"} disabled={busy} variant="outline" onPress={() => initializationFailed ? setAttempt((value) => value + 1) : void send()} /></View> : null}
    </View>
  ) : undefined;
  return <AppScreen edges={footer ? ["top", "bottom"] : ["top"]} scroll={false} footer={footer}>{dialog}<KeyboardAvoidingView behavior="padding" keyboardVerticalOffset={insets.top} style={styles.chatLayout}>
    <ScreenHeader title={chatIntent === "auto" ? "Trợ lý du lịch" : "Hỏi đáp địa điểm"} subtitle={chatIntent === "auto" ? "Hỏi đáp · Lên kế hoạch" : destinations.length ? destinationName : undefined} onBack={onBack} variant="centered" right={<Pressable accessibilityRole="button" accessibilityLabel="Tùy chọn" hitSlop={4} testID="narration-more" onPress={() => openSheet("settings")} style={styles.headerHit}><View style={styles.headerAction}><MaterialIcons color={tokens.color.inkSoft} name="more-horiz" size={22} /></View></Pressable>} />
    <Pressable accessibilityRole="button" accessibilityLabel={`Đổi ngữ cảnh: ${contextLabel}`} disabled={locked} onPress={() => openSheet("scope")} style={styles.context}>
      <View style={styles.contextPhoto}>{contextPhoto ? <VerifiedImage category={selected[0]?.category} compact fallbackLabel={selected[0]?.name_vi ?? destinationName} fill image={contextPhoto} /> : <MaterialIcons color={tokens.color.roamBlue} name="location-on" size={22} />}</View>
      <View style={styles.contextCopy}><Text style={styles.contextEyebrow}>BẠN MUỐN HỎI VỀ ĐÂU?</Text><Text numberOfLines={1} style={styles.contextText}>{selected.length ? selected.map((item) => item.name_vi).join(" và ") : `Toàn điểm đến · ${destinationName}`}</Text></View>
      <View style={styles.contextChange}><Text style={styles.contextChangeText}>Đổi</Text></View>
    </Pressable>
    <FlatList
      ref={transcript}
      data={transcriptItems}
      keyExtractor={(item) => item.message_id}
      renderItem={({ item }) => renderMessage(item)}
      ListHeaderComponent={listHeader}
      ListFooterComponent={listFooter}
      style={styles.fill}
      contentContainerStyle={styles.transcript}
      initialNumToRender={20}
      maxToRenderPerBatch={15}
      windowSize={11}
      keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "on-drag"}
      keyboardShouldPersistTaps="handled"
      onScrollBeginDrag={() => { userScrolling.current = true; }}
      onScrollEndDrag={() => { userScrolling.current = false; }}
            onMomentumScrollBegin={() => { userScrolling.current = true; }}
            onMomentumScrollEnd={() => { userScrolling.current = false; }}
      onLayout={() => { if (followBottom.current) transcript.current?.scrollToEnd({ animated: false }); }}
      onScroll={(event) => { if (!userScrolling.current) return; const n = event.nativeEvent; followBottom.current = n.contentOffset.y + n.layoutMeasurement.height >= n.contentSize.height - 90; }}
      scrollEventThrottle={100}
      onContentSizeChange={(_, height) => {
        // Follow only real growth: re-scrolling on every relayout (or when content shrinks) caused visible jumps.
        const grew = height > contentHeight.current + 1;
        contentHeight.current = height;
        if (grew && followBottom.current) transcript.current?.scrollToEnd({ animated: true });
      }}
      testID="narration-transcript"
    />
    {isLegacyGeneral ? (
      <View style={[styles.composerWrap, !footer && { paddingBottom: Math.max(insets.bottom, 14) }]} testID="legacy-general-chat-cta">
        <AppButton
          accessibilityLabel="Mở Trợ lý du lịch mới"
          label="Mở Trợ lý du lịch mới"
          onPress={() => onOpenAssistant?.()}
          testID="open-new-assistant-chat"
        />
      </View>
    ) : archived ? <AppButton icon={RestoreIcon} label="Khôi phục hội thoại" loading={restoring} onPress={() => void restore()} style={[styles.restore, !footer && { marginBottom: Math.max(insets.bottom, 14) }]} /> : <View style={[styles.composerWrap, !footer && { paddingBottom: keyboardOpen ? 8 : Math.max(insets.bottom, 14) }]} testID="narration-composer">
      {background.interrupted && <ChatPlanInterruption onDismiss={background.dismissInterruption} />}
      {displayedJob && <ChatPlanProgressBanner
        job={displayedJob} cancelling={background.cancelling} cancelFailed={background.cancelFailed}
        onCancel={() => void background.cancel()} onOpen={onOpenPlan}
        onDismiss={displayedJob === interruptedApproval ? () => setDismissedApprovalJobs((previous) => new Set([...previous, displayedJob.job_id])) : undefined}
      />}
      {voice.active ? <Text accessibilityLiveRegion="polite" style={styles.caption}>Đang nghe… Bấm micro để dừng rồi kiểm tra nội dung trước khi gửi.</Text> : null}
      {voice.error ? <Text accessibilityRole="alert" style={styles.error}>{voice.error}</Text> : null}
      {question.length > 400 ? <Text style={styles.caption}>{question.length}/500</Text> : null}
      {quickChips.length ? <ScrollView contentContainerStyle={styles.quickChips} horizontal keyboardShouldPersistTaps="handled" showsHorizontalScrollIndicator={false}>
        {quickChips.map((chip) => <Pressable accessibilityRole="button" key={chip.label} onPress={chip.onPress} style={styles.quickChip}><Text style={styles.quickChipText}>{chip.label}</Text></Pressable>)}
      </ScrollView> : null}
      <View style={styles.composer}><TextInput accessibilityLabel="Câu hỏi về địa điểm" placeholder={poiIds.length ? "Hỏi tiếp về nơi này…" : chatIntent === "auto" ? "Nhập tin nhắn của bạn…" : "Bạn muốn khám phá điều gì?"} placeholderTextColor={tokens.color.slateMuted} multiline maxLength={500} style={styles.composerInput} value={question} onChangeText={setQuestion} editable={!locked && !voice.active} /><VoiceInputButton active={voice.active} disabled={locked || loading || initializationFailed} onPress={() => void voice.toggle()} /><Pressable accessibilityRole="button" accessibilityLabel="Gửi" accessibilityState={{ disabled: sendDisabled, busy }} disabled={sendDisabled} onPress={() => void send()} style={[styles.send, sendDisabled && styles.sendDisabled]} testID="narration-send">{busy ? <ActivityIndicator color={tokens.color.white} size="small" /> : <MaterialIcons color={tokens.color.white} name="arrow-upward" size={20} />}</Pressable></View>
    </View>}
    <Modal visible={sheet.open} transparent animationType="slide" onRequestClose={closeSheet}><View style={styles.overlay}><View style={styles.sheet}><View style={styles.grab} /><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.sheetBody}>
      <View style={styles.composerOptions}><Text style={styles.sheetTitle}>{sheet.kind === "location" ? (locationStep === "consent" ? "Xác định nơi bạn đang đứng" : locationStep === "locating" ? "Đang định vị…" : "Bạn đang ở đây phải không?") : sheet.kind === "scope" ? "Bạn muốn hỏi về đâu?" : "Tùy chọn trả lời"}</Text><Pressable accessibilityRole="button" accessibilityLabel="Đóng" onPress={closeSheet} style={styles.sheetClose}><MaterialIcons color={tokens.color.inkSoft} name="close" size={20} /></Pressable></View>
      {sheet.kind === "location" ? (
        locationStep === "consent" ? (
          <View style={styles.locationCenter}>
            <View style={styles.locationIconWrap}><MaterialIcons color={tokens.color.roamBlue} name="my-location" size={26} /></View>
            <Text style={styles.locationCopy}>Cho phép dùng vị trí trong phiên để gợi ý nơi gần bạn? Tọa độ chỉ xử lý trên thiết bị, không gửi vào câu hỏi hoặc lưu hội thoại.</Text>
            <View style={styles.locationActions}>
              <AppButton icon={NearMeIcon} label="Đồng ý dùng vị trí" onPress={() => void locate()} />
              <AppButton label="Không, chọn thủ công" variant="outline" onPress={switchToManualScope} />
            </View>
          </View>
        ) : locationStep === "locating" ? (
          <View style={styles.locationCenter}>
            <ActivityIndicator accessibilityLabel="Đang định vị địa điểm gần bạn" color={tokens.color.roamBlue} size="large" />
            <Text style={styles.locationCopy}>Đang tìm địa điểm gần bạn tại {destinationName}…</Text>
            <View style={styles.locationActions}>
              <AppButton label="Chọn địa điểm thủ công" variant="outline" onPress={switchToManualScope} />
            </View>
          </View>
        ) : (
          <>
            {nearby.length > 0 && nearby[0].distance_meters > FAR_FROM_DESTINATION_METERS ? (
              <View style={styles.farNotice}><Text style={styles.farNoticeText}>Có vẻ bạn đang ở xa {destinationName}. Dưới đây là các địa điểm gần hướng của bạn nhất:</Text></View>
            ) : (
              <Text style={styles.caption}>Chọn địa điểm bạn đang đứng để bắt đầu hỏi đáp. Vị trí chỉ dùng trong phiên này.</Text>
            )}
            <View style={styles.nearbyList}>
              {nearby
                .map((entry) => {
                  const item = pois.find((poi) => poi.poi_id === entry.poi_id);
                  return item ? { item, distance_meters: entry.distance_meters } : null;
                })
                .filter((entry): entry is { item: DestinationPoiSummary; distance_meters: number } => Boolean(entry))
                .map(({ item, distance_meters }) => {
                  const isSelected = poiIds.includes(item.poi_id);
                  return (
                    <Pressable
                      key={item.poi_id}
                      accessibilityRole="button"
                      accessibilityLabel={`Có phải ${item.name_vi}?`}
                      accessibilityState={{ selected: isSelected }}
                      onPress={() => choosePoi(item.poi_id)}
                      style={[styles.nearbyItem, isSelected && styles.selected]}
                    >
                      <View style={styles.nearbyItemLeft}>
                        <MaterialIcons color={tokens.color.roamBlue} name="location-on" size={18} />
                        <Text numberOfLines={1} style={styles.nearbyItemName}>{item.name_vi}</Text>
                      </View>
                      <Text style={styles.nearbyDistance}>{formatNearbyDistance(distance_meters)}</Text>
                    </Pressable>
                  );
                })}
            </View>
            <View style={styles.locationActions}>
              <AppButton label="Không thấy nơi bạn đứng? Chọn thủ công" variant="outline" onPress={switchToManualScope} />
              <AppButton label="Định vị lại" variant="soft" disabled={locationBusy} onPress={() => void locate()} />
            </View>
          </>
        )
      ) : sheet.kind === "scope" ? <>
        <Text style={styles.caption}>Điểm đến</Text><View style={styles.row}>{destinations.map((item) => choice(item.name_vi, destination === item.destination_id, () => { if (item.destination_id === destination) return; if (session || tripId) setSwitchDestination(item.destination_id); else { setDestination(item.destination_id); setPoiIds([]); } }, busy))}</View>
        {switchDestination ? <View style={styles.panel}><Text style={styles.answer}>Mở hội thoại mới cho điểm đến này? Hội thoại hiện tại vẫn được giữ trong lịch sử.</Text><AppButton label="Mở hội thoại mới" onPress={() => onNew?.(switchDestination)} /><AppButton label="Giữ hội thoại hiện tại" variant="outline" onPress={() => setSwitchDestination(null)} /></View> : null}
        {choice("Toàn điểm đến", !poiIds.length, () => { setPoiIds([]); closeSheet(); }, busy)}
        <TextInput accessibilityLabel="Tìm POI để hỏi" placeholder="Tìm địa điểm thủ công…" style={styles.input} value={filter} onChangeText={setFilter} />
        <AppButton icon={LocateIcon} label="Gợi ý địa điểm gần tôi" variant="outline" disabled={!pois.length || locationBusy} loading={locationBusy} onPress={openLocationFlow} />
        {locationNote ? <Text accessibilityLiveRegion="polite" style={styles.caption}>{locationNote}</Text> : null}
        {catalogLoading ? <ActivityIndicator accessibilityLabel="Đang tải địa điểm" /> : null}
        {catalogError ? <><Text style={styles.error}>Chưa tải được địa điểm. Bạn vẫn có thể hỏi toàn điểm đến.</Text><AppButton label="Tải lại địa điểm" variant="outline" onPress={() => setCatalogAttempt((value) => value + 1)} /></> : null}
        <View style={styles.row}>{pois.filter((item) => `${item.name_vi} ${item.name_en}`.toLocaleLowerCase().includes(filter.toLocaleLowerCase())).map((item) => choice(item.name_vi, poiIds.includes(item.poi_id), () => choosePoi(item.poi_id)))}</View>
        {!catalogLoading && !catalogError && !pois.length ? <Text style={styles.caption}>Chưa có địa điểm. Bạn có thể hỏi toàn điểm đến.</Text> : null}
      </> : <>{onHistory || onNew ? <View style={styles.row}>{onHistory ? <ChoiceChip Icon={HistoryIcon} label="Lịch sử hội thoại" onPress={() => { closeSheet(); onHistory(); }} selected={false} testID="assistant-history" /> : null}{onNew && !locked ? <ChoiceChip Icon={NewChatIcon} label="Hội thoại mới" onPress={() => { closeSheet(); onNew(destination); }} selected={false} /> : null}</View> : null}<Text style={styles.caption}>Ngôn ngữ trả lời</Text><View style={styles.row}>{choice("Theo câu hỏi", language === "auto", () => setLanguage("auto"))}{choice("Tiếng Việt", language === "vi", () => setLanguage("vi"))}{choice("English", language === "en", () => setLanguage("en"))}</View><Text style={styles.caption}>Độ dài</Text><View style={styles.row}>{choice("Ngắn", mode === "short", () => setMode("short"))}{choice("Chi tiết", mode === "detailed", () => setMode("detailed"))}</View><Text style={styles.caption}>Câu hỏi đơn giản được trả lời trực tiếp. Giới thiệu chi tiết bổ sung những thông tin có nguồn.</Text></>}
    </ScrollView></View></View></Modal>
  </KeyboardAvoidingView></AppScreen>;
}
