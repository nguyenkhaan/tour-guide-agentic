import { Text, View } from "react-native";

import { materialIcon, type AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./StatusRow.styles";

export type StatusRowVariant = "warning" | "danger" | "success" | "info" | "muted";

type StatusRowProps = {
  label: string;
  consequence?: string;
  variant?: StatusRowVariant;
  icon?: AppIcon;
  testID?: string;
};

const variantIcons: Record<StatusRowVariant, AppIcon> = {
  warning: materialIcon("warning"),
  danger: materialIcon("error"),
  success: materialIcon("check-circle"),
  info: materialIcon("info"),
  muted: materialIcon("info")
};

const variantColors: Record<StatusRowVariant, string> = {
  warning: tokens.color.cautionAmber,
  danger: tokens.color.alertRed,
  success: tokens.color.verifiedGreen,
  info: tokens.color.roamBlueDeep,
  muted: tokens.color.slate
};

export function StatusRow({ label, consequence, variant = "warning", icon, testID }: StatusRowProps) {
  const Icon = icon ?? variantIcons[variant];
  const color = variantColors[variant];
  return (
    <View accessibilityRole="text" style={styles.row} testID={testID}>
      <Icon color={color} size={18} strokeWidth={2.1} />
      <Text numberOfLines={2} style={[styles.label, { color }]}>
        {label}
        {consequence ? <Text style={styles.consequence}> · {consequence}</Text> : null}
      </Text>
    </View>
  );
}
