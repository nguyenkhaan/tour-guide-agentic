import { ActivityIndicator, Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";

import { labelStyles, styles, variantStyles } from "./AppButton.styles";

type ButtonVariant = "primary" | "outline" | "soft" | "danger";

type AppButtonProps = {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  disabled?: boolean;
  loading?: boolean;
  fullWidth?: boolean;
  style?: StyleProp<ViewStyle>;
};

export function AppButton({
  label,
  onPress,
  variant = "primary",
  disabled = false,
  loading = false,
  fullWidth = true,
  style
}: AppButtonProps) {
  const inactive = disabled || loading;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        variantStyles[variant],
        fullWidth && styles.fullWidth,
        inactive && styles.disabled,
        pressed && !inactive && styles.pressed,
        style
      ]}
    >
      <View style={styles.content}>
        {loading ? <ActivityIndicator color={labelStyles[variant].color} /> : null}
        <Text style={[styles.label, labelStyles[variant]]}>{label}</Text>
      </View>
    </Pressable>
  );
}
