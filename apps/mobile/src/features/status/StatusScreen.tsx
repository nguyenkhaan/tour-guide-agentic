import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Button, StyleSheet, Text, View } from "react-native";

import { createTourGuideApi, type StatusApi } from "../../api/client/tourGuideApi";
import { asApiClientError } from "../../api/client/errors";
import { tokens } from "../../theme/tokens";

type StatusState =
  | { type: "loading" }
  | { type: "ready"; userId: string }
  | { type: "unauthorized"; message: string }
  | { type: "unavailable"; message: string }
  | { type: "server"; message: string };

type SettledStatusState = Exclude<StatusState, { type: "loading" }>;

function contentFor(state: SettledStatusState) {
  switch (state.type) {
    case "ready":
      return { title: "Dịch vụ đã sẵn sàng", color: tokens.color.success, detail: `Đã xác thực: ${state.userId}` };
    case "unauthorized":
      return { title: "Cần đăng nhập", color: tokens.color.warning, detail: state.message };
    case "unavailable":
      return { title: "Dịch vụ tạm thời không khả dụng", color: tokens.color.danger, detail: state.message };
    case "server":
      return { title: "Máy chủ gặp lỗi", color: tokens.color.danger, detail: state.message };
  }
}

const defaultApi = createTourGuideApi();

export function StatusScreen({ api = defaultApi }: { api?: StatusApi }) {
  const [state, setState] = useState<StatusState>({ type: "loading" });

  const checkStatus = useCallback(async () => {
    setState({ type: "loading" });
    try {
      await api.getLiveness();
      try {
        const session = await api.getSession();
        setState({ type: "ready", userId: session.user_id });
      } catch (error) {
        const apiError = asApiClientError(error);
        setState(
          apiError.kind === "unauthorized"
            ? { type: "unauthorized", message: apiError.message }
            : apiError.kind === "unavailable"
              ? { type: "unavailable", message: apiError.message }
              : { type: "server", message: apiError.message }
        );
      }
    } catch (error) {
      const apiError = asApiClientError(error);
      setState(
        apiError.kind === "unavailable"
          ? { type: "unavailable", message: apiError.message }
          : { type: "server", message: apiError.message }
      );
    }
  }, [api]);

  useEffect(() => {
    void checkStatus();
  }, [checkStatus]);

  if (state.type === "loading") {
    return (
      <View style={styles.container} accessibilityLabel="loading-status">
        <ActivityIndicator color={tokens.color.primary} />
        <Text style={styles.message}>Đang kiểm tra kết nối…</Text>
      </View>
    );
  }

  const content = contentFor(state);

  return (
    <View style={styles.container} accessibilityRole="summary">
      <Text style={[styles.title, { color: content.color }]}>{content.title}</Text>
      <Text style={styles.message}>{content.detail}</Text>
      <View style={styles.button}>
        <Button title="Thử lại" onPress={() => void checkStatus()} color={tokens.color.primary} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: "center", padding: tokens.spacing.lg, backgroundColor: tokens.color.background },
  title: { fontSize: 22, fontWeight: "700", textAlign: "center" },
  message: { color: tokens.color.muted, fontSize: 16, marginTop: tokens.spacing.md, textAlign: "center" },
  button: { marginTop: tokens.spacing.lg }
});
