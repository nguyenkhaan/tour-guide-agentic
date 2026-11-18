import { CloudOff, type LucideIcon } from "lucide-react-native";
import { ActivityIndicator, Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { AppButton } from "./AppButton";
import { IconBadge, type IconTone } from "./IconBadge";
export { EmptyState } from "./EmptyState";
import { styles } from "./AsyncState.styles";

type RetryStateProps = {
  title: string;
  message: string;
  actionLabel?: string;
  onRetry?: () => void;
  /** Icon that says what went wrong; defaults to a "no connection" cloud. */
  Icon?: LucideIcon;
  tone?: IconTone;
};

type ScreenLoaderProps = { label?: string; Icon?: LucideIcon };

export function ScreenLoader({ label = "Đang tải…", Icon }: ScreenLoaderProps) {
  return (
    <View accessibilityLabel="loading" style={styles.container}>
      {Icon ? <IconBadge Icon={Icon} size="lg" /> : null}
      <ActivityIndicator color={tokens.color.primary} size="large" />
      <Text style={styles.message}>{label}</Text>
    </View>
  );
}

export function RetryState({ title, message, actionLabel = "Thử lại", onRetry, Icon = CloudOff, tone = "danger" }: RetryStateProps) {
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <IconBadge Icon={Icon} size="lg" tone={tone} />
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.message}>{message}</Text>
      {actionLabel && onRetry ? <AppButton fullWidth={false} label={actionLabel} onPress={onRetry} style={styles.action} /> : null}
    </View>
  );
}
