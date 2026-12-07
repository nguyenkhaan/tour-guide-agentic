import type { LucideIcon } from "lucide-react-native";
import { View } from "react-native";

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
  | "ink";

const toneColors: Record<IconTone, { fg: string; bg: string }> = {
  primary: { fg: tokens.color.green, bg: tokens.color.greenSoft },
  success: { fg: tokens.color.green, bg: tokens.color.greenSoft },
  warning: { fg: tokens.color.clay, bg: tokens.color.claySoft },
  danger: { fg: tokens.color.red, bg: tokens.color.redSoft },
  info: { fg: tokens.color.sky, bg: tokens.color.skySoft },
  neutral: { fg: tokens.color.ink, bg: tokens.color.sunk },
  accent: { fg: tokens.color.limeInk, bg: tokens.color.limeSoft },
  green: { fg: tokens.color.green, bg: tokens.color.greenSoft },
  lime: { fg: tokens.color.limeInk, bg: tokens.color.limeSoft },
  clay: { fg: tokens.color.clay, bg: tokens.color.claySoft },
  red: { fg: tokens.color.red, bg: tokens.color.redSoft },
  sky: { fg: tokens.color.sky, bg: tokens.color.skySoft },
  ink: { fg: tokens.color.lime, bg: tokens.color.ink }
};

type IconBadgeProps = { Icon: LucideIcon; tone?: IconTone; size?: "sm" | "md" | "lg" };

const dimensions = {
  sm: { box: 38, icon: 16, radius: tokens.radius.iconSm },
  md: { box: 46, icon: 21, radius: tokens.radius.icon },
  lg: { box: 56, icon: 26, radius: tokens.radius.icon }
};

/** A meaning-bearing icon on a tinted rounded square; always paired with a visible label. */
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
