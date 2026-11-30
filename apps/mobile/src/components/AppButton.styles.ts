import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const variantStyles = StyleSheet.create({
  primary: { backgroundColor: tokens.color.primary, borderColor: tokens.color.primary },
  outline: { backgroundColor: tokens.color.white, borderColor: tokens.color.primary },
  soft: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primarySoft },
  danger: { backgroundColor: tokens.color.danger, borderColor: tokens.color.danger }
});

export const labelStyles = StyleSheet.create({
  primary: { color: tokens.color.white },
  outline: { color: tokens.color.primary },
  soft: { color: tokens.color.primary },
  danger: { color: tokens.color.white }
});

export const styles = StyleSheet.create({
  button: { alignItems: "center", borderRadius: tokens.radius.pill, borderWidth: 1, justifyContent: "center", minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.lg },
  content: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "center", maxWidth: "100%" },
  disabled: { opacity: 0.48 },
  fullWidth: { alignSelf: "stretch" },
  label: { flexShrink: 1, fontSize: tokens.type.body, fontWeight: "600", textAlign: "center" },
  pressed: { opacity: 0.82, transform: [{ scale: 0.985 }] }
});
