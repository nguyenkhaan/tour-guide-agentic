import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Chat atoms from 09-kit / 06-guide.html: `.msg.me`, `.msg.ai`, `.checking`, `.chip`, `.composer`.
export const styles = StyleSheet.create({
  bubble: { borderRadius: 20, gap: 8, maxWidth: "86%", paddingHorizontal: 14, paddingVertical: 12 },
  userBubble: { alignSelf: "flex-end", backgroundColor: tokens.color.roamBlue, borderBottomRightRadius: 6 },
  assistantBubble: { alignSelf: "flex-start", backgroundColor: tokens.color.card, borderBottomLeftRadius: 6, ...tokens.shadow.card },
  userText: { color: tokens.color.white, fontFamily: tokens.font.regular, fontSize: 14.5, lineHeight: 21 },
  assistantText: { color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 14.5, lineHeight: 21 },
  // `.checking`: real stage label in a white pill with a blue spinner
  checking: { alignItems: "center", alignSelf: "flex-start", backgroundColor: tokens.color.card, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: 8, minHeight: 34, paddingHorizontal: 14 },
  checkingText: { color: tokens.color.slate, fontFamily: tokens.font.semibold, fontSize: 12.5 },
  demoTag: { alignItems: "center", alignSelf: "flex-start", backgroundColor: tokens.color.greenSoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, paddingHorizontal: 8, paddingVertical: 3 },
  demoTagText: { color: tokens.color.greenDark, fontFamily: tokens.font.semibold, fontSize: 11.5 },
  citations: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 2 },
  citationBadge: { maxWidth: "100%" },
  typing: { alignItems: "center", flexDirection: "row", gap: 8, paddingVertical: 10 },
  chips: { gap: 8, paddingVertical: 4 },
  chip: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderRadius: tokens.radius.pill, borderWidth: 1.5, flexDirection: "row", gap: 6, height: 40, paddingHorizontal: 16 },
  chipText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  empty: { alignItems: "center", gap: 8, justifyContent: "center", paddingHorizontal: 8, paddingVertical: 24 },
  emptyTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.title, textAlign: "center" },
  emptyText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21.7, marginBottom: 4, textAlign: "center" },
  steps: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  composerWrap: { gap: 6, paddingBottom: 14, paddingHorizontal: 12, paddingTop: 6 },
  composer: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 6, padding: 6, ...tokens.shadow.floating },
  input: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.regular, fontSize: 15, maxHeight: 112, minHeight: 44, minWidth: 0, paddingHorizontal: 8, paddingVertical: 11 },
  send: { alignItems: "center", backgroundColor: tokens.color.ink, borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  sendDisabled: { opacity: 0.45 },
  hint: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 12, lineHeight: 16, paddingHorizontal: 8 },
  error: { color: tokens.color.red, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 18, paddingHorizontal: 8 }
});
