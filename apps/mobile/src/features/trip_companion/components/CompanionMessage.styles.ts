import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  userWrap: { alignSelf: "flex-end", maxWidth: "85%", gap: 4, alignItems: "flex-end" },
  user: { backgroundColor: tokens.color.ink, borderRadius: tokens.radius.lg, borderBottomRightRadius: 8, paddingHorizontal: 16, paddingVertical: 12 },
  userText: { color: tokens.color.white, fontFamily: tokens.font.regular, fontSize: tokens.type.body, lineHeight: 24 },
  pending: { opacity: 0.6 },
  assistant: { alignSelf: "stretch", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderWidth: 1, borderRadius: tokens.radius.lg, borderBottomLeftRadius: 8, paddingHorizontal: 16, paddingVertical: 14, gap: 8, ...tokens.shadow.card },
  answer: { color: tokens.color.text, fontFamily: tokens.font.regular, fontSize: tokens.type.body, lineHeight: 24 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  meta: { flexDirection: "row", alignItems: "center", gap: 4 },
  metaText: { fontFamily: tokens.font.monoMedium, fontSize: 11, lineHeight: 16, color: tokens.color.muted },
  resend: { minHeight: 44, justifyContent: "center", paddingHorizontal: 4 },
  link: { fontFamily: tokens.font.bold, fontSize: 12, fontWeight: "700", color: tokens.color.green },
  sourceButton: { minHeight: 32, justifyContent: "center", alignSelf: "flex-start" },
  overlay: { flex: 1, backgroundColor: tokens.color.backdrop, justifyContent: "flex-end" },
  sheet: { backgroundColor: tokens.color.bg, borderTopLeftRadius: 32, borderTopRightRadius: 32, maxHeight: "80%", padding: tokens.spacing.md, gap: 12, ...tokens.shadow.floating },
  sheetTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700" },
  sourceList: { gap: 10 },
  source: { backgroundColor: tokens.color.surface, borderRadius: tokens.radius.md, gap: 4, borderWidth: 1, borderColor: tokens.color.borderSubtle, padding: 12 },
  sourceTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: 14, fontWeight: "700" },
  quote: { color: tokens.color.textSecondary, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19 },
  close: { minHeight: 44, alignItems: "center", justifyContent: "center" }
});
