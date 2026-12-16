import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useContext, useEffect, useRef, useState } from "react";
import { ActivityIndicator, FlatList, KeyboardAvoidingView, Platform, Pressable, Text, TextInput, View } from "react-native";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";

import { asApiClientError } from "../../../api/client/errors";
import type { AgentSession, ApprovalRequest, Message, SendAssistantChatMessageRequest, TripSelection } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { useDestinationCovers } from "../../../components/trip/useDestinationCovers";
import { useVoiceInput } from "../../../components/useVoiceInput";
import { VoiceInputButton } from "../../../components/VoiceInputButton";
import { openTripFromAnyTab } from "../../../navigation/tripRouting";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { ChatBubble, TypingBubble } from "../../conversation/components/ChatParts";
import { actionErrorCopy, sendErrorCopy } from "../../conversation/conversationCopy";
import { PlanBoardCard } from "../../trip/components/PlanBoardCard";
import { ApprovalRequestCard } from "../components/ApprovalRequestCard";
import { TripSelectionCard } from "../components/TripSelectionCard";
import { styles } from "./AssistantChatScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AssistantChat">;
type FailedAction = { message: string } & (
  { action: "send"; request: SendAssistantChatMessageRequest } | { action: "load" | "restore" }
);
const MAX_MESSAGE_LENGTH = 2000;
const messageKey = (message: Message) => message.message_id;
const replacesItinerary = (action: string) => action === "create_itinerary" || action === "adjust_itinerary";

function metadataIds(value: unknown) {
  return new Set(Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []);
}

function reconcileSupersededCards(messages: Message[], incoming: Message): Message[] {
  const approvalIds = metadataIds(incoming.metadata_json?.superseded_approval_ids);
  const selectionIds = metadataIds(incoming.metadata_json?.superseded_selection_ids);
  const replacesApproval = incoming.approval_requests?.some((approval) => (
    approval.status === "pending" && replacesItinerary(approval.action_type)
  ));
  const replacesSelection = incoming.trip_selection?.status === "active";
  if (!approvalIds.size && !selectionIds.size && !replacesApproval && !replacesSelection) return messages;

  return messages.map((message) => {
    const shouldSupersede = (approval: NonNullable<Message["approval_requests"]>[number]) => (
      approval.status === "pending" && (
        approvalIds.has(approval.approval_id) || (replacesApproval && replacesItinerary(approval.action_type))
      )
    );
    const approvals = message.approval_requests;
    const selection = message.trip_selection;
    const updateApprovals = approvals?.some(shouldSupersede);
    const updateSelection = selection?.status === "active" && (
      selectionIds.has(selection.selection_id) || replacesSelection
    );
    if (!updateApprovals && !updateSelection) return message;
    return {
      ...message,
      approval_requests: updateApprovals ? approvals?.map((approval) => (
        shouldSupersede(approval) ? { ...approval, status: "superseded" } : approval
      )) : approvals,
      trip_selection: updateSelection ? { ...selection, status: "superseded" } : selection,
    };
  });
}

export function AssistantChatScreen(props: Props) {
  const sessionId = props.route.params?.agentSessionId;
  return <AssistantConversation key={sessionId ?? "fresh"} {...props} />;
}

function AssistantConversation({ navigation, route }: Props) {
  const { api } = useAuth();
  const insets = useContext(SafeAreaInsetsContext);
  const savedId = route.params?.agentSessionId;
  const [session, setSession] = useState<AgentSession | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<Message | null>(null);
  const [failure, setFailure] = useState<FailedAction | null>(null);
  const [loading, setLoading] = useState(Boolean(savedId));
  const [restoring, setRestoring] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [destinationNames, setDestinationNames] = useState<Record<string, string>>({});
  const [approvalBusyId, setApprovalBusyId] = useState<string | null>(null);
  const [approvalErrors, setApprovalErrors] = useState<Record<string, string>>({});
  const [selectionBusyId, setSelectionBusyId] = useState<string | null>(null);
  const [selectionErrors, setSelectionErrors] = useState<Record<string, string>>({});
  const inFlight = useRef(false);
  const transcript = useRef<FlatList<Message>>(null);

  useEffect(() => {
    let current = true;
    void api.getDestinations().then((catalog) => {
      if (!current) return;
      setDestinationNames(Object.fromEntries(catalog.items.map((item) => [item.destination_id, item.name_vi])));
    }).catch(() => undefined);
    return () => { current = false; };
  }, [api]);

  useEffect(() => {
    if (!savedId) return;
    let current = true;
    setLoading(true);
    setFailure(null);
    const load = async () => {
      try {
        const loaded = await api.getAgentSession(savedId);
        if (loaded.kind !== "assistant_chat") throw new Error("Not an assistant chat");
        const history: Message[] = [];
        let cursor: string | undefined;
        do {
          const page = await api.listSessionMessages(savedId, { limit: 100, cursor });
          if (!current) return;
          history.push(...(page.items ?? []));
          cursor = page.has_more ? page.next_cursor ?? undefined : undefined;
        } while (cursor);
        setMessages(history);
        setSession(loaded);
      } catch (error) {
        if (current) setFailure({ action: "load", message: sendErrorCopy(asApiClientError(error)) });
      } finally {
        if (current) setLoading(false);
      }
    };
    void load();
    return () => { current = false; };
  }, [api, loadAttempt, savedId]);

  const archived = session?.status === "archived";
  const busy = pending !== null;
  const locked = loading || busy || restoring || Boolean(savedId && !session);
  const planCards = messages.flatMap((message) => message.created_plans ?? []);
  const covers = useDestinationCovers(api, planCards.flatMap((card) => card.destination_id ? [card.destination_id] : []));
  const renderMessage = ({ item }: { item: Message }) => (
    <View style={styles.message}>
      <ChatBubble message={item} rich />
      {item.created_plans?.length ? (
        <View style={styles.createdPlans} testID="assistant-chat-created-plans">
          {item.approval_requests?.some((approval) => approval.status === "approved" && replacesItinerary(approval.action_type))
            ? <Text style={styles.approvedPlans}>Chuyến đi đã được phê duyệt</Text> : null}
          {item.created_plans.map((card) => (
            <PlanBoardCard key={card.trip_id} trip={card}
              cover={covers[card.destination_id]}
              destinationName={destinationNames[card.destination_id]}
              onOpen={() => openTripFromAnyTab(navigation, card.trip_id)} />
          ))}
        </View>
      ) : null}
      {item.approval_requests?.length ? (
        <View style={styles.createdPlans}>
          {item.approval_requests.map((approval) => (
            <ApprovalRequestCard
              approval={approval}
              busy={approvalBusyId === approval.approval_id}
              error={approvalErrors[approval.approval_id]}
              key={approval.approval_id}
              onCancel={(approvalId) => void cancelApproval(approvalId)}
              onConfirm={(approvalId, options) => void confirmApproval(approvalId, options)}
            />
          ))}
        </View>
      ) : null}
      {item.trip_selection ? (
        <TripSelectionCard
          busy={selectionBusyId === item.trip_selection.selection_id}
          error={selectionErrors[item.trip_selection.selection_id]}
          onSelect={(tripId) => void selectTrip(item.trip_selection!.selection_id, tripId)}
          selection={item.trip_selection}
        />
      ) : null}
    </View>
  );
  const changeDraft = (text: string) => {
    setDraft(text);
    setFailure((previous) => previous?.action === "send" ? null : previous);
  };
  const voice = useVoiceInput({ value: draft, onChange: changeDraft, maxLength: MAX_MESSAGE_LENGTH, disabled: locked || archived });

  const send = async (request: SendAssistantChatMessageRequest) => {
    if (inFlight.current || locked || archived) return;
    inFlight.current = true;
    setFailure(null);
    setPending({
      message_id: request.client_turn_id ?? "pending-turn", agent_session_id: session?.agent_session_id ?? "",
      role: "user", content: request.content, created_at: new Date().toISOString()
    });
    try {
      const active = session ?? await api.createAssistantChatSession();
      setSession(active);
      const turn = await api.sendAssistantChatMessage(active.agent_session_id, request);
      setMessages((previous) => {
        if (previous.some((message) => message.message_id === turn.assistant_message.message_id)) return previous;
        return [
          ...reconcileSupersededCards(previous, turn.assistant_message),
          turn.user_message,
          turn.assistant_message,
        ];
      });
      setDraft("");
    } catch (error) {
      setFailure({ action: "send", message: sendErrorCopy(asApiClientError(error)), request });
    } finally {
      inFlight.current = false;
      setPending(null);
    }
  };

  const updateApproval = (
    approvalId: string,
    status: string,
    createdPlans: NonNullable<Message["created_plans"]>[number][] = [],
    confirmed?: ApprovalRequest
  ) => {
    setMessages((previous) => previous.map((message) => {
      if (!message.approval_requests?.some((approval) => approval.approval_id === approvalId)) {
        return message;
      }
      return {
        ...message,
        approval_requests: message.approval_requests.map((approval) => (
          approval.approval_id === approvalId
            ? { ...approval, ...confirmed, status: status as typeof approval.status }
            : approval
        )),
        created_plans: [
          ...(message.created_plans ?? []),
          ...createdPlans.filter((plan) => !(message.created_plans ?? []).some((existing) => existing.trip_id === plan.trip_id))
        ]
      };
    }));
  };

  const confirmApproval = async (
    approvalId: string,
    options: { consent_to_sensitive_storage: boolean }
  ) => {
    if (!session || approvalBusyId || !api.confirmAssistantApproval) return;
    setApprovalBusyId(approvalId);
    setApprovalErrors((previous) => ({ ...previous, [approvalId]: "" }));
    try {
      const decision = await api.confirmAssistantApproval(session.agent_session_id, approvalId, {
        idempotency_key: `approval-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`,
        consent_to_sensitive_storage: options.consent_to_sensitive_storage
      });
      updateApproval(approvalId, decision?.approval?.status ?? "approved", decision?.created_plans ?? [], decision?.approval);
    } catch (error) {
      const apiError = asApiClientError(error);
      if (apiError.status === 409) {
        updateApproval(approvalId, "conflict");
      }
      setApprovalErrors((previous) => ({
        ...previous,
        [approvalId]: apiError.status === 409
          ? "Phiên bản lịch trình không còn khớp. Vui lòng xem lại kế hoạch mới nhất."
          : apiError.message
      }));
    } finally {
      setApprovalBusyId(null);
    }
  };

  const cancelApproval = async (approvalId: string) => {
    if (!session || approvalBusyId || !api.cancelAssistantApproval) return;
    setApprovalBusyId(approvalId);
    setApprovalErrors((previous) => ({ ...previous, [approvalId]: "" }));
    try {
      const decision = await api.cancelAssistantApproval(session.agent_session_id, approvalId);
      updateApproval(approvalId, decision?.approval?.status ?? "cancelled");
    } catch (error) {
      const apiError = asApiClientError(error);
      if (apiError.status === 409) {
        updateApproval(approvalId, "conflict");
      }
      setApprovalErrors((previous) => ({
        ...previous,
        [approvalId]: apiError.status === 409
          ? "Phiên bản lịch trình không còn khớp. Vui lòng xem lại kế hoạch mới nhất."
          : apiError.message
      }));
    } finally {
      setApprovalBusyId(null);
    }
  };

  const selectTrip = async (selectionId: string, tripId: string) => {
    if (!session || selectionBusyId || !api.selectAssistantTrip) return;
    setSelectionBusyId(selectionId);
    setSelectionErrors((previous) => ({ ...previous, [selectionId]: "" }));
    try {
      const selected = await api.selectAssistantTrip(session.agent_session_id, selectionId, tripId);
      setMessages((previous) => previous.map((message) => {
        if (message.trip_selection?.selection_id !== selectionId) return message;
        const next: TripSelection = {
          ...message.trip_selection,
          ...(selected ?? {}),
          status: "selected",
          selected_trip_id: selected?.selected_trip_id ?? tripId
        };
        return { ...message, trip_selection: next };
      }));
    } catch (error) {
      const apiError = asApiClientError(error);
      setSelectionErrors((previous) => ({
        ...previous,
        [selectionId]: apiError.status === 409
          ? "Danh sách chuyến đi đã thay đổi. Hãy hỏi lại để chọn từ danh sách mới."
          : apiError.message
      }));
    } finally {
      setSelectionBusyId(null);
    }
  };

  const submit = () => {
    const content = draft.trim();
    if (!content || voice.active) return;
    if (failure?.action === "send") {
      void send(failure.request);
      return;
    }
    const clientTurnId = `turn-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
    void send({ content, client_turn_id: clientTurnId });
  };

  const restore = async () => {
    if (!session || inFlight.current) return;
    inFlight.current = true;
    setRestoring(true);
    setFailure(null);
    try {
      setSession(await api.updateAgentSession(session.agent_session_id, { status: "active" }));
    } catch (error) {
      setFailure({ action: "restore", message: actionErrorCopy(asApiClientError(error), "restore") });
    } finally {
      inFlight.current = false;
      setRestoring(false);
    }
  };

  const retry = () => {
    if (failure?.action === "send") void send(failure.request);
    if (failure?.action === "restore") void restore();
    if (failure?.action === "load") setLoadAttempt((value) => value + 1);
  };
  const sendDisabled = locked || voice.active || !draft.trim();

  return <AppScreen scroll={false}>
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : "height"} keyboardVerticalOffset={insets?.top ?? 0} style={styles.screen}>
      <ScreenHeader title={session?.title || "Trợ lý du lịch"} variant="centered"
        onBack={() => navigation.goBack()}
        right={<Pressable accessibilityRole="button" accessibilityLabel="Cuộc trò chuyện mới"
          testID="assistant-chat-new" style={styles.newChat} disabled={busy || restoring}
          onPress={() => navigation.replace("AssistantChat")}>
          <MaterialIcons color={tokens.color.roamBlue} name="add-comment" size={20} />
        </Pressable>} />
      <FlatList ref={transcript} testID="assistant-chat-transcript" style={styles.transcript}
        contentContainerStyle={styles.transcriptContent} keyboardShouldPersistTaps="handled"
        data={messages} keyExtractor={messageKey} renderItem={renderMessage}
        onContentSizeChange={() => transcript.current?.scrollToEnd({ animated: false })}
        ListEmptyComponent={loading ? <ActivityIndicator color={tokens.color.roamBlue} /> : !failure && !pending && !archived ? <View style={styles.welcome}>
          <View style={styles.iconTile}><MaterialIcons color={tokens.color.roamBlue} name="smart-toy" size={30} /></View>
          <Text style={styles.welcomeTitle}>Chào bạn!</Text>
          <Text style={styles.welcomeText}>Bạn muốn trò chuyện về điều gì hôm nay?</Text>
        </View> : undefined}
        ListFooterComponent={pending ? <View style={styles.pending} accessibilityLiveRegion="polite">
          <ChatBubble message={pending} /><TypingBubble />
        </View> : undefined} />
      {failure ? <View accessibilityRole="alert" style={styles.error}>
        <Text style={styles.errorText}>{failure.message}</Text>
        <AppButton label="Thử lại" onPress={retry} testID="assistant-chat-retry" variant="outline" />
      </View> : null}
      {archived ? <View style={styles.archive}>
        <Text style={styles.note}>Hội thoại này đã được lưu trữ.</Text>
        <AppButton label="Khôi phục hội thoại" onPress={() => void restore()} loading={restoring}
          testID="assistant-chat-restore" variant="outline" />
      </View> : <View style={styles.composerArea} testID="assistant-chat-composer">
        {voice.error ? <Text accessibilityRole="alert" style={styles.errorText}>{voice.error}</Text> : null}
        <View style={styles.composer}>
          <TextInput accessibilityLabel="Tin nhắn cho trợ lý" testID="assistant-chat-input"
            placeholder="Nhập tin nhắn…" placeholderTextColor={tokens.color.slateMuted} style={styles.input}
            multiline maxLength={MAX_MESSAGE_LENGTH} editable={!locked && !voice.active}
            value={busy ? "" : draft} onChangeText={changeDraft} />
          <VoiceInputButton active={voice.active} disabled={locked} onPress={() => void voice.toggle()} />
          <Pressable accessibilityRole="button" accessibilityLabel="Gửi" testID="assistant-chat-send"
            accessibilityState={{ disabled: sendDisabled, busy }} disabled={sendDisabled} onPress={submit}
            style={[styles.send, sendDisabled && styles.disabled]}>
            <MaterialIcons color={tokens.color.white} name="arrow-upward" size={20} />
          </Pressable>
        </View>
      </View>}
    </KeyboardAvoidingView>
  </AppScreen>;
}
