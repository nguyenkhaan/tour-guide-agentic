import { ActivityIndicator, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { AppButton } from "./AppButton";
import { styles } from "./AsyncState.styles";

type RetryStateProps = {
  title: string;
  message: string;
  actionLabel?: string;
  onRetry?: () => void;
};

export function ScreenLoader({ label = "Đang tải…" }: { label?: string }) {
  return (
    <View accessibilityLabel="loading" style={styles.container}>
      <ActivityIndicator color={tokens.color.primary} size="large" />
      <Text style={styles.message}>{label}</Text>
    </View>
  );
}
export function EmptyState({ title, message, actionLabel, onRetry }: RetryStateProps) {
  return <StateCard title={title} message={message} actionLabel={actionLabel} onRetry={onRetry} />;
}

export function RetryState({ title, message, actionLabel = "Thử lại", onRetry }: RetryStateProps) {
  return <StateCard title={title} message={message} actionLabel={actionLabel} onRetry={onRetry} />;
}

function StateCard({ title, message, actionLabel, onRetry }: RetryStateProps) {
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.message}>{message}</Text>
      {actionLabel && onRetry ? <AppButton label={actionLabel} onPress={onRetry} style={styles.action} /> : null}
    </View>
  );
}
