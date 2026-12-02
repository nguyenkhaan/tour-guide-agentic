import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  backdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  card: { backgroundColor: tokens.color.bg, borderRadius: 28, gap: tokens.spacing.md, maxHeight: "90%", maxWidth: 460, padding: tokens.spacing.lg, width: "100%", ...tokens.shadow.floating },
  title: { color: tokens.color.text, fontFamily: tokens.font.extrabold, fontSize: 19, fontWeight: "800" },
  content: { gap: tokens.spacing.sm },
  preview: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: 18, borderWidth: 1, gap: tokens.spacing.xs, padding: tokens.spacing.md },
  summary: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: 15, fontWeight: "700" },
  text: { color: tokens.color.textSecondary, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 20 },
  quote: { color: tokens.color.text, fontFamily: tokens.font.mediumItalic, fontSize: 14, fontStyle: "italic", lineHeight: 20 },
  error: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 20 },
  conflict: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.md, borderWidth: 1, gap: tokens.spacing.xs, minHeight: 44, padding: tokens.spacing.sm },
  selected: { borderColor: tokens.color.green, backgroundColor: tokens.color.greenSoft },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  action: { flexBasis: 130, flexGrow: 1 }
});
