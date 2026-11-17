import { ArrowLeft, Bot, Plus } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import type { AgentSession, Message, TripAssistantMessageResponse } from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../components/AsyncState";
import { StatusRow } from "../../components/StatusRow";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useAuth } from "../auth/AuthContext";
import { styles } from "./TripAssistantScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripAssistant">;
type ScreenState = "loading" | "ready" | ApiErrorKind | "invalid_context";

const destinationLabel = (id: string) => id === "nha-trang" ? "Nha Trang" : id === "da-lat" ? "Đà Lạt" : id;

export function TripAssistantScreen({ navigation, route }: Props) {
  const { api } = useAuth();
  const { tripId, destinationId } = route.params;
  const [session, setSession] = useState<AgentSession | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [state, setState] = useState<ScreenState>("loading");
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [creating, setCreating] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [assistantStatus, setAssistantStatus] = useState<TripAssistantMessageResponse["status"] | null>(null);
  const [progress, setProgress] = useState<string[]>([]);
  const [retryText, setRetryText] = useState<string | null>(null);

  const loadMessages = useCallback(async (currentSession: AgentSession) => {
    if (!api.listTripAssistantMessages) return;
    const page = await api.listTripAssistantMessages(tripId, currentSession.agent_session_id);
    setMessages(page.items ?? []);
  }, [api, tripId]);

  const load = useCallback(async () => {
    if (!api.listTripAssistantSessions || !api.createTripAssistantSession || !api.listTripAssistantMessages) {
      setState("unavailable");
      return;
    }
    setState("loading");
    setSendError(null);
    try {
      const page = await api.listTripAssistantSessions(tripId);
      const reusable = (page.items ?? []).filter((item) => item.status === "active" && item.trip_id === tripId && (!item.destination_id || item.destination_id === destinationId)).sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))[0];
      const currentSession = reusable ?? await api.createTripAssistantSession(tripId, { destination_id: destinationId, title: `Trợ lý ${destinationLabel(destinationId)}` });
      if (currentSession.trip_id !== tripId || (currentSession.destination_id && currentSession.destination_id !== destinationId)) {
        setState("invalid_context");
        return;
      }
      setSession(currentSession);
      await loadMessages(currentSession);
      setState("ready");
    } catch (error) {
      setState(asApiClientError(error).kind);
    }
  }, [api, destinationId, loadMessages, tripId]);

  useEffect(() => { void load(); }, [load]);

  const createNewSession = async () => {
    if (!api.createTripAssistantSession || creating) return;
    setCreating(true);
    setSendError(null);
    try {
      const next = await api.createTripAssistantSession(tripId, { destination_id: destinationId, title: `Phiên mới · ${destinationLabel(destinationId)}` });
      if (next.trip_id !== tripId || (next.destination_id && next.destination_id !== destinationId)) {
        setState("invalid_context");
        return;
      }
      setSession(next);
      setMessages([]);
      setAssistantStatus(null);
      setProgress([]);
    } catch (error) {
      setSendError(asApiClientError(error).message);
    } finally {
      setCreating(false);
    }
  };

  const send = async (content = text.trim()) => {
    if (!content || !session || !api.sendTripAssistantMessage || sending) return;
    setSending(true);
    setSendError(null);
    setAssistantStatus(null);
    setProgress([]);
    try {
      const response = await api.sendTripAssistantMessage(tripId, session.agent_session_id, { content, language: "vi" });
      setMessages((current) => [...current, response.user_message, ...(response.assistant_message ? [response.assistant_message] : [])]);
      setText("");
      setProgress(response.progress ?? []);
      setAssistantStatus(response.status);
      setRetryText(response.retryable ? content : null);
    } catch (error) {
      const clientError = asApiClientError(error);
      setSendError(clientError.message);
      setRetryText(content);
    } finally {
      setSending(false);
    }
  };

  const retry = () => { if (retryText) void send(retryText); };
  const contextTitle = useMemo(() => `${destinationLabel(destinationId)} · chuyến ${tripId.slice(0, 8)}`, [destinationId, tripId]);

  return <AppScreen scroll={false}>
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.container}>
      <View style={styles.header}><Pressable accessibilityLabel="Quay lại lịch trình" accessibilityRole="button" hitSlop={12} onPress={() => navigation.goBack()} style={styles.back}><ArrowLeft color={tokens.color.text} size={22} /></Pressable><View style={styles.headerCopy}><Text style={styles.title}>Trợ lý chuyến đi</Text><Text numberOfLines={1} style={styles.context}>{contextTitle}</Text></View><Pressable accessibilityRole="button" disabled={creating} onPress={() => void createNewSession()} style={styles.newSession} testID="trip-assistant-new-session"><Plus color={tokens.color.primary} size={16} /><Text style={styles.newSessionText}>Phiên mới</Text></Pressable></View>
      {state === "loading" ? <ScreenLoader label="Đang mở ngữ cảnh chuyến đi…" /> : null}
      {state === "invalid_context" ? <RetryState title="Phiên không đúng chuyến đi" message="Để bảo vệ ngữ cảnh, phiên này không được dùng cho chuyến khác." actionLabel="Tải lại" onRetry={() => void load()} /> : null}
      {state !== "loading" && state !== "ready" && state !== "invalid_context" ? <RetryState title="Trợ lý chưa khả dụng" message={assistantError(state)} actionLabel="Thử lại" onRetry={() => void load()} /> : null}
      {state === "ready" ? <>
        <ScrollView contentContainerStyle={styles.messages} keyboardShouldPersistTaps="handled" style={styles.scroll}>
          {!messages.length ? <View style={styles.empty}><Bot color={tokens.color.primary} size={30} /><Text style={styles.emptyTitle}>Hỏi bất cứ điều gì về lịch trình</Text><Text style={styles.emptyText}>Trợ lý giữ nguyên ngữ cảnh chuyến đi này khi bạn hỏi về giờ, điểm dừng hoặc thay đổi kế hoạch.</Text></View> : messages.map((message) => <MessageBubble key={message.message_id} message={message} />)}
          {assistantStatus === "insufficient_evidence" ? <StatusRow label="Chưa đủ bằng chứng để trả lời" consequence="Bạn có thể hỏi lại theo cách cụ thể hơn" /> : null}
          {assistantStatus === "provider_unavailable" ? <StatusRow label="Trợ lý tạm thời chưa khả dụng" consequence="Dữ liệu lịch trình vẫn được giữ nguyên" /> : null}
          {progress.length ? <Text style={styles.progress}>Đã xử lý: {progress.join(" · ")}</Text> : null}
          {retryText ? <AppButton fullWidth={false} label="Thử lại câu hỏi" onPress={retry} variant="outline" /> : null}
        </ScrollView>
        <View style={styles.composer}><TextInput accessibilityLabel="Tin nhắn cho trợ lý chuyến đi" editable={!sending} multiline onChangeText={setText} placeholder="Hỏi về lịch trình…" placeholderTextColor={tokens.color.muted} style={styles.input} value={text} />{sendError ? <Text accessibilityRole="alert" style={styles.error}>{sendError}</Text> : null}<View style={styles.sendRow}><Text style={styles.progress}>Không tự ý thay đổi lịch nếu chưa xác nhận</Text><AppButton fullWidth={false} label="Gửi" loading={sending} onPress={() => void send()} style={styles.send} testID="trip-assistant-send" /></View></View>
      </> : null}
    </KeyboardAvoidingView>
  </AppScreen>;
}

function MessageBubble({ message }: { message: Message }) {
  const user = message.role === "user";
  return <View style={[styles.bubble, user ? styles.userBubble : styles.assistantBubble]}><Text style={user ? styles.userText : styles.assistantText}>{message.content}</Text><Text style={user ? styles.timestampLight : styles.timestamp}>{formatTime(message.created_at)}</Text>{message.citations_json?.map((citation, index) => <Text key={index} style={styles.citation}>Nguồn: {citationLabel(citation)}</Text>)}</View>;
}

function citationLabel(value: Record<string, unknown>): string {
  const title = value.title ?? value.doc_id ?? value.source_url;
  return typeof title === "string" ? title : "Nguồn đã trích dẫn";
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Thời gian chưa khả dụng" : date.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

function assistantError(kind: Exclude<ScreenState, "loading" | "ready" | "invalid_context">): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn.";
  if (kind === "conflict" || kind === "validation_error") return "Ngữ cảnh chuyến đi đã thay đổi, hãy thử tải lại.";
  return "Không thể kết nối trợ lý lúc này.";
}
