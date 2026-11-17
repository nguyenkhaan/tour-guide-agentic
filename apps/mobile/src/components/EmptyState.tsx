import { Text, View } from "react-native";

import { AppButton } from "./AppButton";
import { styles } from "./EmptyState.styles";

type EmptyStateProps = {
  title: string;
  message: string;
  actionLabel?: string;
  onRetry?: () => void;
};

export function EmptyState({ title, message, actionLabel, onRetry }: EmptyStateProps) {
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.message}>{message}</Text>
      {actionLabel && onRetry ? <AppButton label={actionLabel} onPress={onRetry} style={styles.action} /> : null}
    </View>
  );
}
