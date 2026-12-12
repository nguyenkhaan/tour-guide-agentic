import { Text, View } from "react-native";

import { materialIcon, type AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { AppButton } from "./AppButton";
import { styles } from "./EmptyState.styles";
import { type IconTone } from "./IconBadge";

const DefaultEmptyIcon = materialIcon("luggage");

type EmptyStateProps = {
  title: string;
  message: string;
  actionLabel?: string;
  onRetry?: () => void;
  /** Icon that restates the empty subject; defaults to luggage. */
  Icon?: AppIcon;
  tone?: IconTone;
};

const emptyTileColors: Record<IconTone, { bg: string; fg: string }> = {
  neutral: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  primary: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  green: { bg: tokens.color.verifiedWash, fg: tokens.color.verifiedGreen },
  success: { bg: tokens.color.verifiedWash, fg: tokens.color.verifiedGreen },
  warning: { bg: tokens.color.cautionWash, fg: tokens.color.cautionAmber },
  clay: { bg: tokens.color.cautionWash, fg: tokens.color.cautionAmber },
  danger: { bg: tokens.color.alertWash, fg: tokens.color.alertRed },
  red: { bg: tokens.color.alertWash, fg: tokens.color.alertRed },
  info: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  sky: { bg: tokens.color.lagoonWash, fg: tokens.color.lagoonInk },
  lagoon: { bg: tokens.color.lagoonWash, fg: tokens.color.lagoonInk },
  accent: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  lime: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  ink: { bg: tokens.color.roamBlue, fg: tokens.color.white }
};

/** Guided empty state card matching ST-01 in 09-kit.html. */
export function EmptyState({ title, message, actionLabel, onRetry, Icon = DefaultEmptyIcon, tone = "neutral" }: EmptyStateProps) {
  const palette = emptyTileColors[tone];
  return (
    <View accessibilityRole="alert" style={styles.container}>
      <View style={styles.card}>
        <View importantForAccessibility="no" style={[styles.iconTile, { backgroundColor: palette.bg }]}>
          <Icon color={palette.fg} size={28} strokeWidth={2} />
        </View>
        <Text style={styles.title}>{title}</Text>
        <Text style={styles.message}>{message}</Text>
        {actionLabel && onRetry ? (
          <AppButton label={actionLabel} onPress={onRetry} style={styles.action} variant="primary" />
        ) : null}
      </View>
    </View>
  );
}
