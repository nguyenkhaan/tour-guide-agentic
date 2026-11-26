import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  backdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  card: { backgroundColor: tokens.color.surface, borderRadius: tokens.radius.xl, gap: tokens.spacing.md, maxHeight: "90%", maxWidth: 460, padding: tokens.spacing.lg, width: "100%" },
  title: { color: tokens.color.text, fontSize: 18, fontWeight: "800" },
  content: { gap: tokens.spacing.sm },
  preview: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, gap: tokens.spacing.xs, padding: tokens.spacing.md },
  summary: { color: tokens.color.text, fontSize: 15, fontWeight: "700" },
  text: { color: tokens.color.textSecondary, fontSize: 14, lineHeight: 20 },
  quote: { color: tokens.color.text, fontSize: 14, fontStyle: "italic", lineHeight: 20 },
  error: { color: tokens.color.danger, fontSize: 14, lineHeight: 20 },
  conflict: { borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.md, borderWidth: 1, gap: tokens.spacing.xs, minHeight: 44, padding: tokens.spacing.sm },
  selected: { borderColor: tokens.color.primary, backgroundColor: tokens.color.primaryGhost },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  action: { flexBasis: 130, flexGrow: 1 }
});
