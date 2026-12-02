import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  messageRow: { alignItems: "flex-end", flexDirection: "row", gap: tokens.spacing.sm },
  messageRowUser: { justifyContent: "flex-end" },
  bubble: { borderRadius: tokens.radius.lg, flexShrink: 1, gap: tokens.spacing.xs, maxWidth: "82%", minWidth: 0, paddingHorizontal: tokens.spacing.md, paddingVertical: 12 },
  userBubble: { backgroundColor: tokens.color.ink, borderBottomRightRadius: 8 },
  assistantBubble: { backgroundColor: tokens.color.surface, borderBottomLeftRadius: 8, borderColor: tokens.color.borderSubtle, borderWidth: 1, ...tokens.shadow.card },
  userText: { color: tokens.color.white, fontFamily: tokens.font.regular, fontSize: tokens.type.body, lineHeight: 24 },
  assistantText: { color: tokens.color.text, fontFamily: tokens.font.regular, fontSize: tokens.type.body, lineHeight: 24 },
  time: { alignSelf: "flex-end", color: tokens.color.muted, fontFamily: tokens.font.monoMedium, fontSize: 11 },
  timeUser: { alignSelf: "flex-end", color: "rgba(255,255,255,0.68)", fontFamily: tokens.font.monoMedium, fontSize: 11 },
  demoTag: { alignItems: "center", alignSelf: "flex-start", backgroundColor: tokens.color.greenSoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.xs, paddingHorizontal: tokens.spacing.sm, paddingVertical: 3 },
  demoTagText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 12, fontWeight: "700" },
  citation: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs },
  citationText: { color: tokens.color.green, flexShrink: 1, fontFamily: tokens.font.medium, fontSize: 12, lineHeight: 17 },
  typing: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  typingText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13 },
  chips: { gap: tokens.spacing.sm, paddingVertical: tokens.spacing.xs },
  chip: { alignItems: "center", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.xs, minHeight: tokens.size.touchTarget, paddingHorizontal: 14, ...tokens.shadow.card },
  chipText: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 13, fontWeight: "700" },
  empty: { alignItems: "center", gap: tokens.spacing.sm, justifyContent: "center", paddingHorizontal: tokens.spacing.sm, paddingVertical: tokens.spacing.lg },
  emptyTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700", textAlign: "center" },
  emptyText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 20, marginBottom: tokens.spacing.xs, textAlign: "center" },
  steps: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.xs, paddingLeft: 40 },
  step: { alignItems: "center", backgroundColor: tokens.color.greenSoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.xs, paddingHorizontal: tokens.spacing.sm, paddingVertical: 3 },
  stepText: { color: tokens.color.green, fontFamily: tokens.font.semibold, fontSize: 12, fontWeight: "600" },
  composer: { backgroundColor: tokens.color.bg, borderTopColor: tokens.color.borderSubtle, borderTopWidth: 1, gap: tokens.spacing.xs, paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.sm },
  composerRow: { alignItems: "flex-end", flexDirection: "row", gap: tokens.spacing.sm },
  input: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.pill, borderWidth: 1, color: tokens.color.text, flex: 1, fontFamily: tokens.font.regular, fontSize: 15, lineHeight: 21, maxHeight: 112, minHeight: tokens.size.touchTarget, minWidth: 0, paddingHorizontal: 16, paddingVertical: 12, ...tokens.shadow.card },
  send: { alignItems: "center", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.xs, height: tokens.size.touchTarget, justifyContent: "center", paddingHorizontal: tokens.spacing.md },
  sendDisabled: { opacity: 0.45 },
  sendText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 14, fontWeight: "800" },
  hint: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 12, lineHeight: 16 },
  error: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 18 }
});
