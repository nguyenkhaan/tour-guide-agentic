import { AlertTriangle, CheckCircle2, CircleAlert, Info, type LucideIcon } from "lucide-react-native";
import { Text, View } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./StatusRow.styles";

export type StatusRowVariant = "warning" | "danger" | "success" | "info" | "muted";

type StatusRowProps = {
  label: string;
  consequence?: string;
  variant?: StatusRowVariant;
  icon?: LucideIcon;
  testID?: string;
};

const variantIcons: Record<StatusRowVariant, LucideIcon> = {
  warning: AlertTriangle,
  danger: CircleAlert,
  success: CheckCircle2,
  info: Info,
  muted: Info
};

const variantColors: Record<StatusRowVariant, string> = {
  warning: tokens.color.warningText,
  danger: tokens.color.danger,
  success: tokens.color.success,
  info: tokens.color.info,
  muted: tokens.color.muted
};

export function StatusRow({ label, consequence, variant = "warning", icon, testID }: StatusRowProps) {
  const Icon = icon ?? variantIcons[variant];
  const color = variantColors[variant];
  return (
    <View accessibilityRole="text" style={styles.row} testID={testID}>
      <Icon color={color} size={16} strokeWidth={2.2} />
      <Text numberOfLines={2} style={[styles.label, { color }]}>
        {label}
        {consequence ? <Text style={styles.consequence}> · {consequence}</Text> : null}
      </Text>
    </View>
  );
}
