import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FlatList, Keyboard, KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View } from "react-native";
import { Map as MapIcon, MapPin } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { MemoryProposalResult } from "../../../api/client/memoryApi";
import type { CompanionAction, CompanionRun, DestinationPoiImageSummary, Message, TripCompanion, TripResponse } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState } from "../../../components/AsyncState";
import { MonoLabel } from "../../../components/MonoLabel";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { tripStops } from "../../../components/trip/StopStrip";
import { tokens } from "../../../theme/tokens";
import { destinationLabel, loadDestinationCatalog } from "../../guide/guideCatalog";
import type { RootStackParamList } from "../../../navigation/types";
import { useAuth } from "../../auth/AuthContext";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { CompanionComposer } from "../components/CompanionComposer";
import { ItineraryProposalCard } from "../../../components/conversation/ItineraryProposalCard";
import { MemorySuggestionRow } from "../../../components/conversation/MemorySuggestionRow";
import { CompanionMessage } from "../components/CompanionMessage";
import { ThinkingSteps } from "../components/ThinkingSteps";
import { useCompanionRun, type CompanionRunError } from "../useCompanionRun";
import { styles } from "./TripCompanionScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripCompanion">;
type LoadState = "loading" | "ready" | ApiErrorKind;

/** 22-tro-ly-chuyen-di greeting chips: short label, full question sent on tap. */
const GREETING_CHIPS: Array<{ label: string; question: string; Icon?: typeof MapPin }> = [
  { label: "Nên đi đâu", question: "Tiếp theo tôi đi đâu?", Icon: MapPin },
  { label: "Lên kế hoạch", question: "Gợi ý điều chỉnh lịch trình hôm nay", Icon: MapIcon },
  { label: "Món ngon", question: "Gợi ý món ngon gần điểm tiếp theo" }
];
/** CMP-01 quick-question chips (`.chip.sm.soft` with icon) under the transcript. */
const FOLLOW_UPS: Array<{ label: string; icon: "near-me" | "wb-cloudy" }> = [
  { label: "Tiếp theo tôi đi đâu?", icon: "near-me" },
  { label: "Hôm nay thời tiết thế nào?", icon: "wb-cloudy" }
];
const NEAR_BOTTOM = 90;
const COMPOSER_GAP = 8;
const LANGUAGE = "vi" as const;

function errorCopy(kind: CompanionRunError): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (kind === "validation_error") return "Câu hỏi chưa hợp lệ. Hãy kiểm tra và thử lại.";
  if (kind === "interrupted") return "Lượt trả lời bị gián đoạn. Bạn có thể gửi lại.";
  return "Trợ lý đang bận hoặc mất kết nối. Câu hỏi vẫn được giữ, bạn có thể gửi lại.";
}

function failureCopy(code: string | undefined): string {
  if (code === "insufficient_context") return "Chưa đọc được dữ liệu chuyến đi.";
  if (code === "generation_failed") return "Chưa tạo được câu trả lời hợp lệ. Bạn có thể gửi lại.";
  return "Trợ lý tạm thời gián đoạn. Bạn có thể gửi lại.";
}

/** Newest first, unique by id: the transcript is an inverted list. */
function upsert(current: Message[], incoming: Message[]): Message[] {
  const byId = new Map(current.map((item) => [item.message_id, item]));
  for (const item of incoming) byId.set(item.message_id, item);
  return [...byId.values()].sort((a, b) => b.created_at.localeCompare(a.created_at) || b.message_id.localeCompare(a.message_id));
}

function tripSubtitle(title: string | null | undefined, start: string | null | undefined, end: string | null | undefined): string | undefined {
  if (!title) return undefined;
  if (!start || !end) return title;
  const index = tripDayIndex(start, end);
  return index ? `${title} · Ngày ${String(index).padStart(2, "0")}` : title;
}

/** 1-based day of the trip for today, or null outside the trip dates. */
function tripDayIndex(start: string, end: string): number | null {
  const day = 86_400_000;
  const today = new Date();
  const todayUtc = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const startUtc = Date.parse(`${start}T00:00:00Z`);
  const endUtc = Date.parse(`${end}T00:00:00Z`);
  if (Number.isNaN(startUtc) || Number.isNaN(endUtc) || todayUtc < startUtc || todayUtc > endUtc) return null;
  return Math.round((todayUtc - startUtc) / day) + 1;
}

type NextStop = { slot: Slot; image: DestinationPoiImageSummary | null; category: string | null };
type Slot = NonNullable<TripResponse["itinerary"]>["days"][number]["slots"][number];

/** Today's first visit stop that is not completed yet; null outside the trip or without an itinerary. */
function nextStopOf(trip: TripResponse): Slot | null {
  if (!trip.start_date || !trip.end_date) return null;
  const index = tripDayIndex(trip.start_date, trip.end_date);
  const day = index ? trip.itinerary?.days.find((item) => item.day_number === index) : null;
  const completed = new Set(trip.completed_slot_ids ?? []);
  return day ? tripStops({ itinerary: { ...trip.itinerary!, days: [day] } }).find((slot) => !completed.has(slot.slot_id)) ?? null : null;
}

export function TripCompanionScreen({ route, navigation }: Props) {
  const { tripId } = route.params;
  const { api, memoryApi, logout } = useAuth();
  const { offer, dialog, reset: resetSuggestion } = useMemorySuggestion();
  const insets = useSafeAreaInsets();
  const [focused, setFocused] = useState(true);
  const [keyboardOpen, setKeyboardOpen] = useState(false);
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [attempt, setAttempt] = useState(0);
  const [messages, setMessages] = useState<Message[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [pending, setPending] = useState<Message | null>(null);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<{ text: string; openTrip?: boolean; login?: boolean } | null>(null);
  const [memorySuggestions, setMemorySuggestions] = useState<Record<string, MemoryProposalResult>>({});
  const seenSuggestionRuns = useRef<Set<string>>(new Set());
  const [subtitle, setSubtitle] = useState<string | undefined>();
  const [nextStop, setNextStop] = useState<NextStop | null>(null);
  const list = useRef<FlatList<Message>>(null);
  const nearBottom = useRef(true);
  const userScrolling = useRef(false);
  // The question being posted; `fromDraft` says whether a failure may put it back in the composer.
  const sending = useRef<{ text: string; fromDraft: boolean } | null>(null);
  const lastSent = useRef<{ text: string; fromDraft: boolean } | null>(null);
  const loadingMore = useRef(false);
  const [olderFailed, setOlderFailed] = useState(false);

  const applyCompanion = useCallback((data: TripCompanion) => {
    setMessages(upsert([], data.messages.items ?? []));
    setNextCursor(data.messages.has_more ? data.messages.next_cursor ?? null : null);
    return data.active_run ?? null;
  }, []);

  const onSettled = useCallback((run: CompanionRun) => {
    setPending(null);
    if (run.status === "failed" && lastSent.current?.fromDraft) {
      const text = lastSent.current.text;
      setDraft((current) => current || text);
    }
    lastSent.current = null;
    setMessages((current) => upsert(current, [run.user_message, ...(run.assistant_message ? [run.assistant_message] : [])]));
    if (
      run.status === "completed" &&
      run.assistant_message &&
      run.memory_suggestion &&
      !seenSuggestionRuns.current.has(run.run_id)
    ) {
      seenSuggestionRuns.current.add(run.run_id);
      const messageId = run.assistant_message.message_id;
      const suggestion = run.memory_suggestion;
      setMemorySuggestions((current) => ({ ...current, [messageId]: suggestion }));
    }
    if (run.status === "failed") setNotice({ text: failureCopy(run.error?.code), openTrip: run.error?.code === "insufficient_context" });
  }, []);

  const companion = useCompanionRun({
    api,
    tripId,
    focused,
    onSettled,
    onError: (kind) => handleError(kind)
  });
  const { phase, run, start, resume, cancel } = companion;

  const reload = useCallback(async () => {
    if (!api.getTripCompanion) return;
    const active = applyCompanion(await api.getTripCompanion(tripId));
    if (active) resume(active);
  }, [api, applyCompanion, resume, tripId]);

  function handleError(kind: CompanionRunError) {
    const turn = lastSent.current;
    if (turn !== null) {
      setPending(null);
      // A resend or suggestion never overwrites what the user is typing now.
      if (turn.fromDraft) setDraft((current) => current || turn.text);
      if (kind === "conflict") {
        void reload().catch(() => setNotice({ text: errorCopy("unavailable") }));
        return;
      }
    } else if (kind === "interrupted") {
      void reload().catch(() => undefined);
    }
    setNotice({ text: errorCopy(kind), login: kind === "unauthorized" });
  }

  useEffect(() => {
    let alive = true;
    setLoadState("loading");
    void (async () => {
      try {
        if (!api.getTripCompanion) throw new Error("Trip companion API unavailable");
        const data = await api.getTripCompanion(tripId);
        if (!alive) return;
        const active = applyCompanion(data);
        setLoadState("ready");
        if (active) resume(active);
      } catch (error) {
        if (alive) setLoadState(asApiClientError(error).kind);
      }
    })();
    void api.getTrip(tripId)
      .then(async (trip) => {
        if (!alive) return;
        const place = trip.destination_id ? destinationLabel(trip.destination_id) : trip.title;
        setSubtitle(tripSubtitle(place, trip.start_date, trip.end_date));
        const slot = nextStopOf(trip);
        if (!slot) return;
        setNextStop({ slot, image: null, category: null });
        const catalog = trip.destination_id ? await loadDestinationCatalog(api, trip.destination_id).catch(() => []) : [];
        const poi = catalog.find((item) => item.poi_id === slot.poi_id);
        if (alive && poi) setNextStop({ slot, image: poi.primary_image ?? null, category: poi.category ?? null });
      })
      .catch(() => undefined);
    return () => { alive = false; };
  }, [api, tripId, attempt]);

  useEffect(() => {
    const unsubscribeFocus = navigation.addListener?.("focus", () => setFocused(true));
    const unsubscribeBlur = navigation.addListener?.("blur", () => setFocused(false));
    return () => { unsubscribeFocus?.(); unsubscribeBlur?.(); };
  }, [navigation]);

  useEffect(() => {
    // iOS reports before the animation; Android (edge-to-edge) only after it settles.
    const showEvent = Platform.OS === "ios" ? "keyboardWillShow" : "keyboardDidShow";
    const hideEvent = Platform.OS === "ios" ? "keyboardWillHide" : "keyboardDidHide";
    const show = Keyboard.addListener(showEvent, () => {
      setKeyboardOpen(true);
      if (nearBottom.current) list.current?.scrollToOffset({ offset: 0, animated: true });
    });
    const hide = Keyboard.addListener(hideEvent, () => setKeyboardOpen(false));
    return () => { show.remove(); hide.remove(); };
  }, []);

  const send = async (explicit?: string) => {
    const fromDraft = explicit === undefined;
    const text = (explicit ?? draft).trim();
    // `phase` stays idle while the POST is in flight; `sending` blocks a second tap until then.
    if (!text || phase !== "idle" || sending.current !== null) return;
    const now = new Date().toISOString();
    setNotice(null);
    if (fromDraft) setDraft("");
    setPending({ message_id: `pending-${now}`, agent_session_id: "", role: "user", content: text, citations_json: [], metadata_json: {}, created_at: now } as Message);
    nearBottom.current = true;
    userScrolling.current = false;
    sending.current = { text, fromDraft };
    lastSent.current = { text, fromDraft };
    list.current?.scrollToOffset({ offset: 0, animated: true });
    try {
      await start(text, "auto");
    } finally {
      sending.current = null;
    }
  };

  useEffect(() => {
    seenSuggestionRuns.current.clear();
    setMemorySuggestions({});
    resetSuggestion();
  }, [tripId, resetSuggestion]);

  const onAction = (action: CompanionAction) => {
    if (action.type === "open_itinerary_day") navigation.navigate("ItineraryEdit", { tripId, dayNumber: action.day_number, initialMode: "note" });
    else if (action.type === "open_slot") navigation.navigate("ItineraryEdit", { tripId, slotId: action.slot_id, initialMode: "slot" });
  };

  const loadOlder = async () => {
    if (!nextCursor || loadingMore.current || !api.listCompanionMessages) return;
    loadingMore.current = true;
    setOlderFailed(false);
    try {
      const page = await api.listCompanionMessages(tripId, { cursor: nextCursor });
      setMessages((current) => upsert(current, page.items ?? []));
      setNextCursor(page.has_more ? page.next_cursor ?? null : null);
    } catch {
      // The live turn is unaffected; show a retry at the top of the transcript.
      setOlderFailed(true);
    } finally {
      loadingMore.current = false;
    }
  };

  const running = phase !== "idle";
  const data = useMemo(() => {
    // Once the server accepted the turn, its stored user message replaces the optimistic one.
    if (run && running) return upsert(messages, [run.user_message]);
    return pending ? [pending, ...messages] : messages;
  }, [messages, pending, run, running]);

  const newest = data[0];
  const interruptedId = !running && !pending && newest?.role === "user" &&
    !(newest.metadata_json as Record<string, unknown> | undefined)?.run_status
    ? newest.message_id
    : null;

  const thinking = running ? <View style={styles.thinking}>
    <ThinkingSteps language={LANGUAGE} reconnecting={phase === "reconnecting"} running steps={run?.steps ?? []} />
  </View> : undefined;

  let body;
  if (loadState === "loading") {
    body = <View accessibilityLabel="Đang tải cuộc trò chuyện" style={styles.skeleton}>
      <View style={[styles.skeletonLine, styles.skeletonShort]} />
      <View style={styles.skeletonLine} />
      <View style={[styles.skeletonLine, styles.skeletonShort]} />
    </View>;
  } else if (loadState === "unauthorized") {
    body = <RetryState actionLabel="Đăng nhập" message="Phiên đăng nhập đã hết hạn." onRetry={() => void logout()} title="Cần đăng nhập" />;
  } else if (loadState !== "ready") {
    body = <RetryState message="Không tải được cuộc trò chuyện lúc này." onRetry={() => setAttempt((value) => value + 1)} title="Chưa tải được trợ lý" />;
  } else if (!data.length && !running) {
    body = <View style={styles.empty}>
      <Text style={styles.greeting}>Xin chào! <Text style={styles.greetingAccent}>Mình là trợ lý</Text>{"\n"}<Text style={styles.greetingBold}>Bạn cần gì hôm nay?</Text></Text>
      <View style={styles.suggestions}>
        {GREETING_CHIPS.map(({ label, question, Icon }) => <Pressable accessibilityLabel={question} accessibilityRole="button" key={label} onPress={() => void send(question)} style={styles.chip}>
          {Icon ? <Icon color={tokens.color.ink} size={16} strokeWidth={1.9} /> : null}
          <Text style={styles.chipText}>{label}</Text>
        </Pressable>)}
      </View>
    </View>;
  } else {
    body = <FlatList
      contentContainerStyle={styles.transcript}
      data={data}
      inverted
      keyExtractor={(item) => item.message_id}
      keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "on-drag"}
      keyboardShouldPersistTaps="handled"
      ListFooterComponent={olderFailed ? <View accessibilityRole="alert" style={styles.olderError}>
        <Text style={styles.olderErrorText}>Không tải được tin nhắn cũ hơn.</Text>
        <AppButton fullWidth={false} label="Thử lại" onPress={() => void loadOlder()} variant="outline" />
      </View> : undefined}
      ListHeaderComponent={<>
        {!running ? <ScrollView contentContainerStyle={styles.followUps} horizontal keyboardShouldPersistTaps="handled" showsHorizontalScrollIndicator={false} style={styles.followUpScroll}>
          {FOLLOW_UPS.map(({ label, icon }) => <Pressable accessibilityRole="button" key={label} onPress={() => void send(label)} style={styles.chip}><MaterialIcons color={tokens.color.roamBlue} name={icon} size={16} /><Text style={styles.chipText}>{label}</Text></Pressable>)}
        </ScrollView> : null}
        {thinking}
      </>}
      onContentSizeChange={() => { if (nearBottom.current) list.current?.scrollToOffset({ offset: 0, animated: true }); }}
      onEndReached={() => void loadOlder()}
      onEndReachedThreshold={0.3}
      onScrollBeginDrag={() => { userScrolling.current = true; }}
      onScrollEndDrag={() => { userScrolling.current = false; }}
      onMomentumScrollBegin={() => { userScrolling.current = true; }}
      onMomentumScrollEnd={() => { userScrolling.current = false; }}
      onScroll={(event) => { if (userScrolling.current) nearBottom.current = event.nativeEvent.contentOffset.y <= NEAR_BOTTOM; }}
      ref={list}
      renderItem={({ item }) => <View><CompanionMessage
        language={LANGUAGE}
        message={item}
        onAction={onAction}
        onResend={(message) => void send(message.content)}
        canResend={!running && item.message_id === newest?.message_id}
        interrupted={item.message_id === interruptedId}
        pending={item === pending}
      />{item.itinerary_proposal ? <ItineraryProposalCard proposal={item.itinerary_proposal} api={api} onOpen={(savedTripId) => navigation.navigate("ItineraryResult", { tripId: savedTripId })} /> : null}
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
      ) : null}</View>}
      scrollEventThrottle={100}
      style={styles.fill}
      testID="companion-transcript"
    />;
  }

  return <AppScreen edges={["top"]} scroll={false}>
    {focused ? dialog : null}
    <KeyboardAvoidingView behavior="padding" keyboardVerticalOffset={insets.top} style={styles.fill}>
      <View style={styles.header}>
        <ScreenHeader
          onBack={() => navigation.goBack()}
          right={
            <Pressable
              accessibilityLabel="Mở lịch trình"
              accessibilityRole="button"
              onPress={() => navigation.navigate("ItineraryResult", { tripId })}
              style={styles.iconButton}
            >
              <MaterialIcons color={tokens.color.inkSoft} name="calendar-month" size={22} />
            </Pressable>
          }
          subtitle={subtitle}
          title="Trợ lý hành trình"
          variant="centered"
        />
        {nextStop ? (
          <View style={styles.next} testID="companion-next-stop">
            <VerifiedImage category={nextStop.category} compact fallbackLabel={nextStop.slot.poi_name ?? "Điểm tiếp theo"} fill image={nextStop.image} />
            <View pointerEvents="none" style={styles.nextScrim} />
            <View style={styles.nextBody}>
              <View style={styles.nextCopy}>
                <MonoLabel color={tokens.color.white}>{`Điểm tiếp theo · ${nextStop.slot.start_time.slice(0, 5)}`}</MonoLabel>
                <Text numberOfLines={1} style={styles.nextTitle}>{nextStop.slot.poi_name ?? "Điểm chưa có tên"}</Text>
              </View>
              <Pressable
                accessibilityLabel="Xem đường đi trên bản đồ"
                accessibilityRole="button"
                onPress={() => navigation.navigate("ItineraryResult", { tripId, initialTab: "map" })}
                style={styles.nextGo}
              >
                <MaterialIcons color={tokens.color.white} name="navigation" size={20} />
              </Pressable>
            </View>
          </View>
        ) : null}
      </View>
      <View style={styles.fill}>{body}</View>
      {notice ? <View accessibilityRole="alert" style={styles.notice}>
        <Text style={styles.noticeText}>{notice.text}</Text>
        {notice.openTrip ? <AppButton fullWidth={false} label="Mở lịch trình" onPress={() => navigation.navigate("ItineraryResult", { tripId })} variant="outline" /> : null}
        {notice.login ? <AppButton fullWidth={false} label="Đăng nhập" onPress={() => void logout()} variant="outline" /> : null}
      </View> : null}
      {loadState === "ready" ? <CompanionComposer
        bottomInset={keyboardOpen ? COMPOSER_GAP : insets.bottom}
        onChangeText={setDraft}
        onSend={() => void send()}
        onStop={() => void cancel()}
        phase={phase}
        value={draft}
      /> : null}
    </KeyboardAvoidingView>
  </AppScreen>;
}
