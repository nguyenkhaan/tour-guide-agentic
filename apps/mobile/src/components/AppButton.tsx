import { ActivityIndicator, Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";

import type { AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { labelStyles, sizeLabelStyles, sizeStyles, styles, variantStyles } from "./AppButton.styles";

export type ButtonVariant = "primary" | "tonal" | "lime" | "green" | "outline" | "dangerOutline" | "soft" | "ghost" | "danger" | "text";
export type ButtonSize = "md" | "sm" | "compact" | "chip";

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
  /** Optional leading icon that restates the label. */
  icon?: AppIcon;
  /** Optional trailing icon (e.g. arrow_forward for forward CTA). */
  trailingIcon?: AppIcon;
};

const solidVariants = new Set<ButtonVariant>(["primary", "green", "danger"]);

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
  const compact = size === "compact" || size === "chip";
  const iconColor = inactive && isSolid ? tokens.color.slate : labelStyles[variant].color;
  const iconSize = size === "md" ? 20 : 16;
  const surface = [
    styles.button,
    sizeStyles[size],
    variantStyles[variant],
    compact && (variant === "outline" || variant === "dangerOutline" ? styles.compactOutline : styles.compactBorderless),
    inactive && isSolid && styles.solidDisabled
  ];

  return (
    <Pressable
      accessibilityLabel={accessibilityLabel}
      accessibilityRole="button"
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [
        compact ? styles.compactTarget : surface,
        fullWidth && styles.fullWidth,
        inactive && !isSolid && styles.disabled,
        pressed && !inactive && (
          compact
            ? styles.compactPressed
            : variant === "primary"
              ? styles.primaryPressed
              : styles.pressed
        ),
        style
      ]}
      testID={testID}
    >
      <View style={[styles.content, compact && surface, compact && fullWidth && styles.fullWidth]}>
        {loading ? (
          <ActivityIndicator color={loading && variant === "primary" ? tokens.color.white : iconColor} size="small" />
        ) : Icon ? (
          <View importantForAccessibility="no">
            <Icon color={iconColor} size={iconSize} strokeWidth={2.1} />
          </View>
        ) : null}
        <Text
          numberOfLines={compact ? 1 : 2}
          style={[
            styles.label,
            sizeLabelStyles[size],
            labelStyles[variant],
            inactive && isSolid && !loading && styles.solidDisabledLabel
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
