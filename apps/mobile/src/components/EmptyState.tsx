import { Inbox, type LucideIcon } from "lucide-react-native";
import { Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { AppButton } from "./AppButton";
import { type IconTone } from "./IconBadge";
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

const emptyCircleColors: Record<IconTone, { bg: string; fg: string }> = {
  neutral: { bg: tokens.color.greenSoft, fg: tokens.color.green },
  primary: { bg: tokens.color.greenSoft, fg: tokens.color.green },
  green: { bg: tokens.color.greenSoft, fg: tokens.color.green },
  success: { bg: tokens.color.greenSoft, fg: tokens.color.green },
  warning: { bg: tokens.color.claySoft, fg: tokens.color.clay },
  clay: { bg: tokens.color.claySoft, fg: tokens.color.clay },
  danger: { bg: tokens.color.redSoft, fg: tokens.color.red },
  red: { bg: tokens.color.redSoft, fg: tokens.color.red },
  info: { bg: tokens.color.skySoft, fg: tokens.color.sky },
  sky: { bg: tokens.color.skySoft, fg: tokens.color.sky },
  accent: { bg: tokens.color.limeSoft, fg: tokens.color.limeInk },
  lime: { bg: tokens.color.limeSoft, fg: tokens.color.limeInk },
  ink: { bg: tokens.color.ink, fg: tokens.color.lime }
};

export function EmptyState({ title, message, actionLabel, onRetry, Icon = Inbox, tone = "neutral" }: EmptyStateProps) {
  const palette = emptyCircleColors[tone];
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <View importantForAccessibility="no" style={[styles.heroCircle, { backgroundColor: palette.bg }]}>
        <Icon color={palette.fg} size={42} strokeWidth={1.8} />
      </View>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.message}>{message}</Text>
      {actionLabel && onRetry ? (
        <AppButton fullWidth={false} label={actionLabel} onPress={onRetry} style={styles.action} variant="primary" />
      ) : null}
    </View>
  );
}
