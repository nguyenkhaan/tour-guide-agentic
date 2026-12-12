import { View } from "react-native";

import type { AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./IconBadge.styles";

export type IconTone =
  | "primary"
  | "success"
  | "warning"
  | "danger"
  | "info"
  | "neutral"
  | "accent"
  | "green"
  | "lime"
  | "clay"
  | "red"
  | "sky"
  | "lagoon"
  | "ink";

const toneColors: Record<IconTone, { fg: string; bg: string }> = {
  primary: { fg: tokens.color.roamBlue, bg: tokens.color.roamBlueWash },
  success: { fg: tokens.color.verifiedGreen, bg: tokens.color.verifiedWash },
  warning: { fg: tokens.color.cautionAmber, bg: tokens.color.cautionWash },
  danger: { fg: tokens.color.alertRed, bg: tokens.color.alertWash },
  info: { fg: tokens.color.roamBlue, bg: tokens.color.roamBlueWash },
  neutral: { fg: tokens.color.slate, bg: tokens.color.mist },
  accent: { fg: tokens.color.roamBlue, bg: tokens.color.roamBlueWash },
  green: { fg: tokens.color.verifiedGreen, bg: tokens.color.verifiedWash },
  lime: { fg: tokens.color.roamBlue, bg: tokens.color.roamBlueWash },
  clay: { fg: tokens.color.cautionAmber, bg: tokens.color.cautionWash },
  red: { fg: tokens.color.alertRed, bg: tokens.color.alertWash },
  sky: { fg: tokens.color.lagoonInk, bg: tokens.color.lagoonWash },
  lagoon: { fg: tokens.color.lagoonInk, bg: tokens.color.lagoonWash },
  ink: { fg: tokens.color.white, bg: tokens.color.roamBlue }
};

type IconBadgeProps = { Icon: AppIcon; tone?: IconTone; size?: "sm" | "md" | "lg" };

const dimensions = {
  sm: { box: 36, icon: 18, radius: tokens.radius.sm },
  md: { box: 44, icon: 22, radius: tokens.radius.sm },
  lg: { box: 56, icon: 26, radius: tokens.radius.md }
};

/** A meaning-bearing icon on a tinted rounded square (`.itile` in 09-kit.html). */
export function IconBadge({ Icon, tone = "primary", size = "md" }: IconBadgeProps) {
  const { box, icon, radius } = dimensions[size];
  const colors = toneColors[tone];
  return (
    <View
      importantForAccessibility="no"
      style={[styles.badge, { backgroundColor: colors.bg, borderRadius: radius, height: box, width: box }]}
    >
      <Icon color={colors.fg} size={icon} strokeWidth={1.9} />
    </View>
  );
}

export function toneColor(tone: IconTone): string {
  return toneColors[tone].fg;
}
