import type { ComponentRef } from "react";
import { Plus } from "lucide-react-native";
import { useCallback, useEffect, useRef, useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { AgentSession, Message, TripAssistantMessageResponse } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { ChatBubble, ChatComposer, ChatEmpty, ProgressSteps, TypingBubble } from "../components/ChatParts";
import { destinationLabel, friendlyProgress, sendErrorCopy, tripSuggestions, type ProgressStep } from "../conversationCopy";
import { useDemoChat } from "../useDemoChat";
import { styles } from "./TripAssistantScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripAssistant">;
type ScreenState = "loading" | "ready" | "demo" | "invalid_context" | Exclude<ApiErrorKind, "unavailable" | "server">;

const DEMO_SESSION_ID = "demo-trip-assistant";

export function TripAssistantScreen({ navigation, route }: Props) {
  const { api, logout } = useAuth();
  const { offer, dialog, reset: clearSuggestion } = useMemorySuggestion();
  const { tripId, destinationId } = route.params;
  const destinationName = destinationLabel(destinationId);
  const [session, setSession] = useState<AgentSession | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [state, setState] = useState<ScreenState>("loading");
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [creating, setCreating] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [assistantStatus, setAssistantStatus] = useState<TripAssistantMessageResponse["status"] | null>(null);
  const [steps, setSteps] = useState<ProgressStep[]>([]);
  const [retryText, setRetryText] = useState<string | null>(null);
  const scrollRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const { replying: demoReplying, sendDemo, cancel: cancelDemo } = useDemoChat(DEMO_SESSION_ID, setMessages);

  const resetConversation = useCallback(() => {
    clearSuggestion();
    setMessages([]);
    setAssistantStatus(null);
    setSteps([]);
    setRetryText(null);
    setSendError(null);
  }, [clearSuggestion]);

  const enterDemo = useCallback(() => {
    setSession(null);
    resetConversation();
    setState("demo");
  }, [resetConversation]);

  const load = useCallback(async () => {
    cancelDemo();
    if (!api.listTripAssistantSessions || !api.createTripAssistantSession || !api.listTripAssistantMessages) {
      enterDemo();
      return;
    }
    setState("loading");
    setSendError(null);
    try {
      const page = await api.listTripAssistantSessions(tripId);
      const reusable = (page.items ?? []).filter((item) => item.status === "active" && item.trip_id === tripId && (!item.destination_id || item.destination_id === destinationId)).sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))[0];
      const currentSession = reusable ?? await api.createTripAssistantSession(tripId, { destination_id: destinationId, title: `Trợ lý ${destinationName}` });
      if (currentSession.trip_id !== tripId || (currentSession.destination_id && currentSession.destination_id !== destinationId)) {
        setState("invalid_context");
        return;
      }
      const history = await api.listTripAssistantMessages(tripId, currentSession.agent_session_id);
      setSession(currentSession);
      resetConversation();
      setMessages(history.items ?? []);
      setState("ready");
    } catch (error) {
      const kind = asApiClientError(error).kind;
      if (kind === "unavailable" || kind === "server") enterDemo();
      else setState(kind);
    }
  }, [api, cancelDemo, destinationId, destinationName, enterDemo, resetConversation, tripId]);

  useEffect(() => { void load(); }, [load]);

  const createNewSession = async () => {
    if (creating) return;
    if (state === "demo") {
      cancelDemo();
      resetConversation();
      return;
    }
    if (!api.createTripAssistantSession) return;
    setCreating(true);
    setSendError(null);
    try {
      const next = await api.createTripAssistantSession(tripId, { destination_id: destinationId, title: `Phiên mới · ${destinationName}` });
      if (next.trip_id !== tripId || (next.destination_id && next.destination_id !== destinationId)) {
        setState("invalid_context");
        return;
      }
      setSession(next);
      resetConversation();
    } catch (error) {
      setSendError(sendErrorCopy(asApiClientError(error)));
    } finally {
      setCreating(false);
    }
  };

  const send = async (content = text.trim()) => {
    if (!content || sending || demoReplying) return;
    if (state === "demo") {
      setText("");
      sendDemo(content);
      return;
    }
    if (!session || !api.sendTripAssistantMessage) return;
    setSending(true);
    setSendError(null);
    setAssistantStatus(null);
    setSteps([]);
    try {
      const response = await api.sendTripAssistantMessage(tripId, session.agent_session_id, { content, language: "vi" });
      setMessages((current) => [...current, response.user_message, ...(response.assistant_message ? [response.assistant_message] : [])]);
      offer(response.memory_suggestion);
      setText("");
      setSteps(friendlyProgress(response.progress ?? []));
      setAssistantStatus(response.status);
      setRetryText(response.retryable ? content : null);
    } catch (error) {
      setSendError(sendErrorCopy(asApiClientError(error)));
      setRetryText(content);
    } finally {
      setSending(false);
    }
  };

  const chatting = state === "ready" || state === "demo";
  const busy = sending || demoReplying;

  return <AppScreen scroll={false}>
    {dialog}
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.container}>
      <ScreenHeader
        onBack={() => navigation.goBack()}
        backLabel="Quay lại lịch trình"
        right={chatting ? <Pressable accessibilityLabel="Bắt đầu phiên mới" accessibilityRole="button" disabled={creating || busy} hitSlop={6} onPress={() => void createNewSession()} style={styles.newSession} testID="trip-assistant-new-session"><Plus color={tokens.color.primary} size={16} /><Text style={styles.newSessionText}>Phiên mới</Text></Pressable> : undefined}
        subtitle={`${destinationName} · Chuyến đi của bạn`}
        title="Trợ lý chuyến đi"
      />
      {state === "loading" ? <ScreenLoader label="Đang mở ngữ cảnh chuyến đi…" /> : null}
      {state === "invalid_context" ? <RetryState title="Phiên không đúng chuyến đi" message="Để bảo vệ ngữ cảnh, phiên này không được dùng cho chuyến khác." actionLabel="Tải lại" onRetry={() => void load()} /> : null}
      {state === "unauthorized" ? <RetryState title="Cần đăng nhập" message="Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục." actionLabel="Đăng xuất" onRetry={() => void logout?.()} /> : null}
      {state === "conflict" || state === "validation_error" ? <RetryState title="Ngữ cảnh chuyến đi đã thay đổi" message="Hãy tải lại để trợ lý dùng thông tin mới nhất." actionLabel="Tải lại" onRetry={() => void load()} /> : null}
      {state === "cancelled" || state === "unexpected" ? <RetryState title="Trợ lý chưa khả dụng" message="Đã xảy ra lỗi khi mở trợ lý. Hãy thử lại." actionLabel="Thử lại" onRetry={() => void load()} /> : null}
      {chatting ? <>
        {state === "demo" ? <View style={styles.banner}><DemoBanner actionLabel="Thử kết nối lại" onAction={() => void load()} /></View> : null}
        <ScrollView contentContainerStyle={styles.messages} keyboardShouldPersistTaps="handled" onContentSizeChange={() => scrollRef.current?.scrollToEnd({ animated: true })} ref={scrollRef} style={styles.scroll}>
          {!messages.length ? <ChatEmpty disabled={busy} message={`Trợ lý giữ nguyên ngữ cảnh chuyến đi ${destinationName} khi bạn hỏi về giờ, điểm dừng hoặc thay đổi kế hoạch.`} onSelect={(question) => void send(question)} suggestions={tripSuggestions} title="Hỏi bất cứ điều gì về lịch trình" /> : messages.map((message) => <ChatBubble key={message.message_id} message={message} />)}
          {busy ? <TypingBubble /> : null}
          <ProgressSteps steps={steps} />
          {assistantStatus === "insufficient_evidence" ? <StatusRow label="Chưa đủ bằng chứng để trả lời" consequence="Bạn có thể hỏi lại cụ thể hơn" /> : null}
          {assistantStatus === "provider_unavailable" ? <StatusRow label="Trợ lý tạm thời chưa khả dụng" consequence="Dữ liệu lịch trình vẫn được giữ nguyên" /> : null}
          {retryText && !busy ? <AppButton fullWidth={false} label="Thử lại câu hỏi" onPress={() => void send(retryText)} variant="outline" /> : null}
        </ScrollView>
        <ChatComposer error={sendError} hint="Trợ lý không tự thay đổi lịch trình khi chưa có xác nhận của bạn." inputLabel="Tin nhắn cho trợ lý chuyến đi" onChangeText={setText} onSend={() => void send()} placeholder="Hỏi về lịch trình…" sendTestID="trip-assistant-send" sending={busy} value={text} />
      </> : null}
    </KeyboardAvoidingView>
  </AppScreen>;
}
