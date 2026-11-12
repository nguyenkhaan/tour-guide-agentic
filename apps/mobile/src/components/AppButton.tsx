import { ActivityIndicator, Pressable, StyleSheet, Text, View, type StyleProp, type ViewStyle } from "react-native";

import { tokens } from "../theme/tokens";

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

const variantStyles = StyleSheet.create({
  primary: { backgroundColor: tokens.color.primary, borderColor: tokens.color.primary },
  outline: { backgroundColor: tokens.color.white, borderColor: tokens.color.primary },
  soft: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primarySoft },
  danger: { backgroundColor: tokens.color.danger, borderColor: tokens.color.danger }
});

const labelStyles = StyleSheet.create({
  primary: { color: tokens.color.white },
  outline: { color: tokens.color.primary },
  soft: { color: tokens.color.primary },
  danger: { color: tokens.color.white }
});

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

const styles = StyleSheet.create({
  button: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.lg
  },
  content: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "center" },
  disabled: { opacity: 0.48 },
  fullWidth: { alignSelf: "stretch" },
  label: { fontSize: 16, fontWeight: "700" },
  pressed: { opacity: 0.85 }
});
