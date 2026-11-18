import { Inbox, type LucideIcon } from "lucide-react-native";
import { Text, View } from "react-native";

import { AppButton } from "./AppButton";
import { IconBadge, type IconTone } from "./IconBadge";
import { styles } from "./EmptyState.styles";

type EmptyStateProps = {
  title: string;
  message: string;
  actionLabel?: string;
  onRetry?: () => void;
  /** Icon that restates the empty subject (e.g. CalendarDays for "no trips"); defaults to an empty tray. */
  Icon?: LucideIcon;
  tone?: IconTone;
};

export function EmptyState({ title, message, actionLabel, onRetry, Icon = Inbox, tone = "neutral" }: EmptyStateProps) {
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <IconBadge Icon={Icon} size="lg" tone={tone} />
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.message}>{message}</Text>
      {actionLabel && onRetry ? <AppButton fullWidth={false} label={actionLabel} onPress={onRetry} style={styles.action} /> : null}
    </View>
  );
}
