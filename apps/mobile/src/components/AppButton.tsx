import type { LucideIcon } from "lucide-react-native";
import { ActivityIndicator, Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";

import { labelStyles, sizeLabelStyles, sizeStyles, styles, variantStyles } from "./AppButton.styles";
import { tokens } from "../theme/tokens";

export type ButtonVariant = "primary" | "lime" | "green" | "outline" | "soft" | "ghost" | "danger";
export type ButtonSize = "md" | "sm";

type AppButtonProps = {
  label: string;
  accessibilityLabel?: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: ButtonSize;
  disabled?: boolean;
  loading?: boolean;
  fullWidth?: boolean;
  style?: StyleProp<ViewStyle>;
  testID?: string;
  /** Optional leading icon that restates the label (e.g. Sparkles for an AI action). */
  icon?: LucideIcon;
  /** Optional trailing icon (e.g. ArrowRight for forward CTA). */
  trailingIcon?: LucideIcon;
};

const solidVariants = new Set<ButtonVariant>(["primary", "lime", "green"]);

export function AppButton({
  label,
  accessibilityLabel,
  onPress,
  variant = "primary",
  size = "md",
  disabled = false,
  loading = false,
  fullWidth = true,
  style,
  testID,
  icon: Icon,
  trailingIcon: TrailingIcon
}: AppButtonProps) {
  const inactive = disabled || loading;
  const isSolid = solidVariants.has(variant);
  const iconColor = inactive && isSolid ? tokens.color.white : labelStyles[variant].color;
  const iconSize = size === "sm" ? 16 : 18;

  return (
    <Pressable
      accessibilityLabel={accessibilityLabel}
      accessibilityRole="button"
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        sizeStyles[size],
        variantStyles[variant],
        fullWidth && styles.fullWidth,
        inactive && (isSolid ? styles.solidDisabled : styles.disabled),
        pressed && !inactive && styles.pressed,
        style
      ]}
      testID={testID}
    >
      <View style={styles.content}>
        {loading ? (
          <ActivityIndicator color={iconColor} />
        ) : Icon ? (
          <View importantForAccessibility="no">
            <Icon color={iconColor} size={iconSize} strokeWidth={2.1} />
          </View>
        ) : null}
        <Text
          numberOfLines={2}
          style={[
            styles.label,
            sizeLabelStyles[size],
            labelStyles[variant],
            inactive && isSolid && styles.solidDisabledLabel
          ]}
        >
          {label}
        </Text>
        {!loading && TrailingIcon ? (
          <View importantForAccessibility="no">
            <TrailingIcon color={iconColor} size={iconSize} strokeWidth={2.1} />
          </View>
        ) : null}
      </View>
    </Pressable>
  );
}
