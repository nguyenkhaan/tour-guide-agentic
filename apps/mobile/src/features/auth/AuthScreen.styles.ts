import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  content: { gap: tokens.spacing.xl, justifyContent: "center", paddingHorizontal: tokens.spacing.lg },
  error: { color: tokens.color.danger, fontSize: 14, lineHeight: 20 },
  eyebrow: { color: tokens.color.primary, fontSize: 13, fontWeight: "800", letterSpacing: 1.2 },
  form: { gap: tokens.spacing.md },
  hero: { gap: tokens.spacing.sm },
  subtitle: { color: tokens.color.muted, fontSize: 16, lineHeight: 23 },
  title: { color: tokens.color.text, fontSize: 30, fontWeight: "800" }
});
