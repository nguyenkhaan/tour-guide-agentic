import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  userWrap: { alignSelf: "flex-end", maxWidth: "84%", gap: 4, alignItems: "flex-end" },
  user: { backgroundColor: tokens.color.roamBlue, borderRadius: 22, borderBottomRightRadius: 8, paddingHorizontal: 15, paddingVertical: 12, ...tokens.shadow.cta },
  userText: { color: tokens.color.white, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 21.7 },
  pending: { opacity: 0.6 },
  privateBubble: { alignItems: "center", backgroundColor: tokens.color.mist, flexDirection: "row", gap: 6, shadowOpacity: 0, elevation: 0 },
  privateText: { color: tokens.color.slate, flexShrink: 1, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 20 },
  // `.ai-head` + `.msg.ai` (05-on-trip.html CMP-01)
  assistantWrap: { alignSelf: "flex-start", gap: 6, maxWidth: "86%" },
  aiHead: { alignItems: "center", flexDirection: "row", gap: 8 },
  avatar: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 8, height: 24, justifyContent: "center", width: 24 },
  aiHeadText: { color: tokens.color.slateMuted, fontFamily: tokens.font.semibold, fontSize: 12 },
  assistant: { alignSelf: "flex-start", backgroundColor: tokens.color.card, borderRadius: 22, borderBottomLeftRadius: 8, paddingHorizontal: 15, paddingVertical: 12, gap: 8, ...tokens.shadow.card },
  answer: { color: tokens.color.ink, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 21.7 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  meta: { flexDirection: "row", alignItems: "center", gap: 4 },
  metaText: { fontFamily: tokens.font.monoMedium, fontSize: 11, lineHeight: 16, color: tokens.color.muted },
  resend: { minHeight: 44, justifyContent: "center", paddingHorizontal: 4 },
  link: { fontFamily: tokens.font.monoSemibold, fontSize: 9.5, letterSpacing: 0.95, textTransform: "uppercase", color: tokens.color.muted },
  sourceButton: { minHeight: 32, justifyContent: "center", alignSelf: "flex-start" },
  overlay: { flex: 1, backgroundColor: tokens.color.backdrop, justifyContent: "flex-end" },
  sheet: { backgroundColor: tokens.color.bg, borderTopLeftRadius: 32, borderTopRightRadius: 32, maxHeight: "80%", padding: tokens.spacing.md, gap: 12, ...tokens.shadow.floating },
  sheetTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700" },
  sourceList: { gap: 10 },
  source: { backgroundColor: tokens.color.surface, borderRadius: tokens.radius.md, gap: 4, borderWidth: 1, borderColor: tokens.color.borderSubtle, padding: 12 },
  sourceTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: 13.5, fontWeight: "700" },
  quote: { color: tokens.color.textSecondary, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19 },
  close: { minHeight: 44, alignItems: "center", justifyContent: "center" }
});
