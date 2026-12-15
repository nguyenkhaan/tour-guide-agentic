import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, FlatList, KeyboardAvoidingView, Platform, Pressable, Text, TextInput, View } from "react-native";

import { asApiClientError } from "../../../api/client/errors";
import type { AgentSession, Message, SendAssistantChatMessageRequest } from "../../../api/client/tourGuideApi";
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
import { styles } from "./AssistantChatScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AssistantChat">;
type FailedAction = { message: string } & (
  { action: "send"; request: SendAssistantChatMessageRequest } | { action: "load" | "restore" }
);
const MAX_MESSAGE_LENGTH = 2000;
const messageKey = (message: Message) => message.message_id;

export function AssistantChatScreen(props: Props) {
  const sessionId = props.route.params?.agentSessionId;
  return <AssistantConversation key={sessionId ?? "fresh"} {...props} />;
}

function AssistantConversation({ navigation, route }: Props) {
  const { api } = useAuth();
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
      <ChatBubble message={item} />
      {item.created_plans?.length ? (
        <View style={styles.createdPlans} testID="assistant-chat-created-plans">
          {item.created_plans.map((card) => (
            <PlanBoardCard key={card.trip_id} trip={card}
              cover={covers[card.destination_id]}
              destinationName={destinationNames[card.destination_id]}
              onOpen={() => openTripFromAnyTab(navigation, card.trip_id)} />
          ))}
        </View>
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
      setMessages((previous) => [...previous, turn.user_message, turn.assistant_message]);
      setDraft("");
    } catch (error) {
      setFailure({ action: "send", message: sendErrorCopy(asApiClientError(error)), request });
    } finally {
      inFlight.current = false;
      setPending(null);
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
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.screen}>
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
