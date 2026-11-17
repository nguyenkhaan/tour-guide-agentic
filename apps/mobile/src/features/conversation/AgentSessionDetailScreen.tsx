import { useCallback, useEffect, useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View } from "react-native";
import { ChevronLeft } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import type { Message } from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { tokens } from "../../theme/tokens";
import { TextField } from "../../components/FormControls";
import type { RootStackParamList } from "../../navigation/types";
import { useAuth } from "../auth/AuthContext";
import { styles } from "./AgentSessionDetailScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AgentSessionDetail">;
type ScreenState = "loading" | "ready" | ApiErrorKind | "not_found";

export function AgentSessionDetailScreen({ navigation, route }: Props) {
  const { api, logout } = useAuth();
  const { agentSessionId, title } = route.params;
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [state, setState] = useState<ScreenState>("loading");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    try {
      const page = await api.listSessionMessages(agentSessionId);
      setMessages(page.items ?? []);
      setState("ready");
    } catch (error) {
      const apiError = asApiClientError(error);
      setState(apiError.status === 404 ? "not_found" : apiError.kind);
    }
  }, [agentSessionId, api]);

  useEffect(() => {
    void load();
  }, [load]);

  const send = async () => {
    const content = text.trim();
    if (!content || sending) return;

    setSending(true);
    setSendError(null);
    try {
      const message = await api.createSessionMessage(agentSessionId, content);
      setMessages((current) => [...current, message]);
      setText("");
    } catch (error) {
      setSendError(messageForError(asApiClientError(error)));
    } finally {
      setSending(false);
    }
  };

  return (
    <AppScreen scroll={false}>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.keyboard}>
      <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
      <View style={styles.header}>
        <Pressable accessibilityLabel="Quay lại hội thoại" accessibilityRole="button" hitSlop={12} onPress={() => navigation.goBack()}>
          <ChevronLeft color={tokens.color.text} size={26} />
        </Pressable>
        <Text numberOfLines={1} style={styles.title}>{title}</Text>
        <View style={styles.spacer} />
      </View>
      {state === "loading" ? <ScreenLoader label="Đang tải tin nhắn…" /> : null}
      {state === "ready" ? (
        <View style={styles.content}>
          {!messages.length ? <EmptyState title="Chưa có tin nhắn" message="Gửi lời nhắn đầu tiên để bắt đầu hội thoại." /> : messages.map((message) => (
            <View key={message.message_id} style={[styles.bubble, message.role === "user" ? styles.userBubble : styles.otherBubble]}>
              <Text style={styles.message}>{message.content}</Text>
            </View>
          ))}
          <View style={styles.composer}>
            <TextField containerStyle={styles.input} label="Tin nhắn" onChangeText={setText} placeholder="Nhập tin nhắn…" value={text} />
            {sendError ? <Text accessibilityRole="alert" style={styles.error}>{sendError}</Text> : null}
            <AppButton label="Gửi" loading={sending} onPress={() => void send()} />
          </View>
        </View>
      ) : null}
      {state !== "loading" && state !== "ready" ? <FailureState state={state} navigation={navigation} logout={logout} onRetry={load} /> : null}
      </ScrollView>
      </KeyboardAvoidingView>
    </AppScreen>
  );
}

function FailureState({ state, navigation, logout, onRetry }: { state: Exclude<ScreenState, "loading" | "ready">; navigation: Props["navigation"]; logout: () => Promise<void>; onRetry: () => Promise<void> }) {
  if (state === "unauthorized") return <RetryState title="Cần đăng nhập" message="Phiên đăng nhập đã hết hạn." actionLabel="Đăng xuất" onRetry={() => void logout()} />;
  if (state === "not_found") return <RetryState title="Không tìm thấy hội thoại" message="Hội thoại có thể đã bị xoá hoặc không còn thuộc tài khoản này." actionLabel="Quay lại" onRetry={() => navigation.goBack()} />;
  if (state === "conflict") return <RetryState title="Hội thoại đã được lưu trữ" message="Hãy mở lại một hội thoại đang hoạt động để tiếp tục." actionLabel="Quay lại" onRetry={() => navigation.goBack()} />;
  if (state === "validation_error") return <RetryState title="Yêu cầu chưa hợp lệ" message="Không thể tải tin nhắn với yêu cầu hiện tại." onRetry={() => void onRetry()} />;
  return <RetryState title="Không thể tải tin nhắn" message={state === "server" ? "Máy chủ chưa thể hoàn tất yêu cầu. Hãy thử lại." : "Dịch vụ tạm thời không khả dụng."} onRetry={() => void onRetry()} />;
}

function messageForError(error: ReturnType<typeof asApiClientError>): string {
  if (error.kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.";
  if (error.status === 404) return "Không tìm thấy hội thoại này.";
  if (error.kind === "conflict") return "Hội thoại đã được lưu trữ nên không thể gửi tin nhắn.";
  if (error.kind === "validation_error") return "Tin nhắn chưa hợp lệ. Hãy kiểm tra và thử lại.";
  if (error.kind === "server") return "Máy chủ chưa thể gửi tin nhắn. Hãy thử lại.";
  return "Dịch vụ tạm thời không khả dụng.";
}
