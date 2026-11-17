import type { LucideIcon } from "lucide-react-native";
import { View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./IconBadge.styles";

export type IconTone = "primary" | "success" | "warning" | "danger" | "info" | "neutral" | "accent";

const toneColors: Record<IconTone, { fg: string; bg: string }> = {
  primary: { fg: tokens.color.primary, bg: tokens.color.primarySoft },
  success: { fg: tokens.color.success, bg: tokens.color.successSurface },
  warning: { fg: tokens.color.warningText, bg: tokens.color.warningSurface },
  danger: { fg: tokens.color.danger, bg: tokens.color.dangerSurface },
  info: { fg: tokens.color.info, bg: tokens.color.infoSurface },
  neutral: { fg: tokens.color.textSecondary, bg: tokens.color.surfaceMuted },
  accent: { fg: tokens.color.accentStrong, bg: tokens.color.surfacePink }
};

type IconBadgeProps = { Icon: LucideIcon; tone?: IconTone; size?: "sm" | "md" | "lg" };

const dimensions = { sm: { box: 32, icon: 16 }, md: { box: 44, icon: 21 }, lg: { box: 56, icon: 26 } };

/** A meaning-bearing icon on a tinted rounded square; always paired with a visible label. */
export function IconBadge({ Icon, tone = "primary", size = "md" }: IconBadgeProps) {
  const { box, icon } = dimensions[size];
  const colors = toneColors[tone];
  return (
    <View importantForAccessibility="no" style={[styles.badge, { backgroundColor: colors.bg, height: box, width: box }]}>
      <Icon color={colors.fg} size={icon} strokeWidth={2} />
    </View>
  );
}

export function toneColor(tone: IconTone): string {
  return toneColors[tone].fg;
}
