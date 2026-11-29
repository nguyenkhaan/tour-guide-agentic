import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  userWrap: { alignSelf: "flex-end", maxWidth: "85%", gap: 4, alignItems: "flex-end" },
  user: { backgroundColor: tokens.color.primary, borderRadius: 18, borderBottomRightRadius: 6, paddingHorizontal: 14, paddingVertical: 10 },
  userText: { color: tokens.color.white, fontSize: tokens.type.body, lineHeight: 24 },
  pending: { opacity: 0.6 },
  assistant: { alignSelf: "stretch", gap: 8 },
  answer: { color: tokens.color.text, fontSize: tokens.type.body, lineHeight: 24 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  meta: { flexDirection: "row", alignItems: "center", gap: 4 },
  metaText: { fontSize: 12, lineHeight: 16, color: tokens.color.muted },
  resend: { minHeight: 44, justifyContent: "center", paddingHorizontal: 4 },
  link: { fontSize: 12, fontWeight: "700", color: tokens.color.primary },
  sourceButton: { minHeight: 32, justifyContent: "center", alignSelf: "flex-start" },
  overlay: { flex: 1, backgroundColor: tokens.color.backdrop, justifyContent: "flex-end" },
  sheet: { backgroundColor: tokens.color.surface, borderTopLeftRadius: 20, borderTopRightRadius: 20, maxHeight: "80%", padding: tokens.spacing.md, gap: 12 },
  sheetTitle: { color: tokens.color.text, fontSize: tokens.type.title, fontWeight: "700" },
  sourceList: { gap: 10 },
  source: { gap: 4, borderTopWidth: 1, borderTopColor: tokens.color.borderSubtle, paddingTop: 10 },
  sourceTitle: { color: tokens.color.text, fontSize: 14, fontWeight: "700" },
  quote: { color: tokens.color.textSecondary, fontSize: 13, lineHeight: 19 },
  close: { minHeight: 44, alignItems: "center", justifyContent: "center" }
});
