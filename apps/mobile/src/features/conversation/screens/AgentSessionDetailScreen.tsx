import type { ComponentRef } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../../api/client/errors";
import type { Message } from "../../../api/client/tourGuideApi";
import { AppScreen } from "../../../components/AppScreen";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
import type { RootStackParamList } from "../../../navigation/types";
import { useAuth } from "../../auth/AuthContext";
import { useMemorySuggestion } from "../../profile/components/MemorySuggestionDialog";
import { ChatBubble, ChatComposer, ChatEmpty, TypingBubble } from "../components/ChatParts";
import { demoSessionMessages, isDemoId } from "../conversation.demo";
import { isDemoFallbackKind, sendErrorCopy } from "../conversationCopy";
import { useDemoChat } from "../useDemoChat";
import { styles } from "./AgentSessionDetailScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AgentSessionDetail">;
type ScreenState = "loading" | "ready" | "demo" | ApiErrorKind | "not_found";

export function AgentSessionDetailScreen({ navigation, route }: Props) {
  const { api, logout } = useAuth();
  const { offer, dialog, reset: clearSuggestion } = useMemorySuggestion();
  const { agentSessionId, title } = route.params;
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [state, setState] = useState<ScreenState>("loading");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const scrollRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const { replying: demoReplying, sendDemo, cancel: cancelDemo } = useDemoChat(agentSessionId, setMessages);

  const load = useCallback(async () => {
    cancelDemo();
    clearSuggestion();
    setSendError(null);
    if (isDemoId(agentSessionId)) {
      setMessages(demoSessionMessages(agentSessionId));
      setState("demo");
      return;
    }
    setState("loading");
    try {
      const page = await api.listSessionMessages(agentSessionId);
      setMessages(page.items ?? []);
      setState("ready");
    } catch (error) {
      const apiError = asApiClientError(error);
      if (apiError.status === 404) setState("not_found");
      else if (isDemoFallbackKind(apiError.kind)) {
        setMessages(demoSessionMessages(agentSessionId));
        setState("demo");
      } else setState(apiError.kind);
    }
  }, [agentSessionId, api, cancelDemo, clearSuggestion]);

  useEffect(() => {
    void load();
  }, [load]);

  const send = async () => {
    const content = text.trim();
    if (!content || sending || demoReplying) return;
    if (state === "demo") {
      setText("");
      sendDemo(content);
      return;
    }

    setSending(true);
    setSendError(null);
    try {
      const { memory_suggestion, ...message } = await api.createSessionMessage(agentSessionId, content);
      setMessages((current) => [...current, message]);
      offer(memory_suggestion);
      setText("");
    } catch (error) {
      setSendError(sendErrorCopy(asApiClientError(error)));
    } finally {
      setSending(false);
    }
  };

  const chatting = state === "ready" || state === "demo";
  const busy = sending || demoReplying;

  return (
    <AppScreen scroll={false}>
      {dialog}
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.keyboard}>
        <ScreenHeader backLabel="Quay lại hội thoại" onBack={() => navigation.goBack()} subtitle="Trò chuyện cùng trợ lý AI" title={title} />
        {state === "loading" ? <ScreenLoader label="Đang tải tin nhắn…" /> : null}
        {chatting ? (
          <>
            {state === "demo" ? <View style={styles.banner}><DemoBanner actionLabel="Thử kết nối lại" onAction={() => void load()} /></View> : null}
            <ScrollView contentContainerStyle={styles.messages} keyboardShouldPersistTaps="handled" onContentSizeChange={() => scrollRef.current?.scrollToEnd({ animated: true })} ref={scrollRef} style={styles.scroll}>
              {!messages.length ? <ChatEmpty message="Gửi lời nhắn đầu tiên để bắt đầu hội thoại." title="Chưa có tin nhắn" /> : messages.map((message) => <ChatBubble key={message.message_id} message={message} />)}
              {busy ? <TypingBubble /> : null}
            </ScrollView>
            <ChatComposer error={sendError} inputLabel="Tin nhắn" onChangeText={setText} onSend={() => void send()} placeholder="Nhập tin nhắn…" sending={busy} value={text} />
          </>
        ) : null}
        {state !== "loading" && !chatting ? <FailureState state={state} navigation={navigation} logout={logout} onRetry={load} /> : null}
      </KeyboardAvoidingView>
    </AppScreen>
  );
}

function FailureState({ state, navigation, logout, onRetry }: { state: Exclude<ScreenState, "loading" | "ready" | "demo">; navigation: Props["navigation"]; logout?: () => Promise<void>; onRetry: () => Promise<void> }) {
  if (state === "unauthorized") return <RetryState title="Cần đăng nhập" message="Phiên đăng nhập đã hết hạn." actionLabel="Đăng xuất" onRetry={() => void logout?.()} />;
  if (state === "not_found") return <RetryState title="Không tìm thấy hội thoại" message="Hội thoại có thể đã bị xoá hoặc không còn thuộc tài khoản này." actionLabel="Quay lại" onRetry={() => navigation.goBack()} />;
  if (state === "conflict") return <RetryState title="Hội thoại đã được lưu trữ" message="Hãy mở lại một hội thoại đang hoạt động để tiếp tục." actionLabel="Quay lại" onRetry={() => navigation.goBack()} />;
  if (state === "validation_error") return <RetryState title="Yêu cầu chưa hợp lệ" message="Không thể tải tin nhắn với yêu cầu hiện tại." onRetry={() => void onRetry()} />;
  return <RetryState title="Không thể tải tin nhắn" message="Đã xảy ra lỗi khi tải hội thoại. Hãy thử lại." onRetry={() => void onRetry()} />;
}
