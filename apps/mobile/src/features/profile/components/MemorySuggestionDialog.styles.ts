import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  backdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  // 30-de-xuat-luu-so-thich: ivory dialog, lime 56px icon, h-lg title
  card: { backgroundColor: tokens.color.bg, borderRadius: 28, maxHeight: "90%", maxWidth: 460, padding: 22, width: "100%", ...tokens.shadow.floating },
  icon: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: 28, height: 56, justifyContent: "center", width: 56 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.heading, letterSpacing: -0.4, lineHeight: 28.8, marginBottom: 6, marginTop: 14 },
  content: { gap: 14 },
  preview: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, paddingHorizontal: 14, paddingVertical: 4 },
  kv: { borderBottomColor: tokens.color.line, borderBottomWidth: 1, flexDirection: "row", gap: 12, justifyContent: "space-between", paddingVertical: 13 },
  kvLast: { borderBottomWidth: 0 },
  kvKey: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14 },
  kvValue: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.semibold, fontSize: 14, textAlign: "right" },
  summary: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: 15, fontWeight: "700" },
  text: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 20.9 },
  quote: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 13.5, lineHeight: 20.9 },
  error: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 20 },
  conflict: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.md, borderWidth: 1, gap: tokens.spacing.xs, minHeight: 44, padding: tokens.spacing.sm },
  selected: { borderColor: tokens.color.green, backgroundColor: tokens.color.greenSoft },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 4 },
  action: { flexBasis: 130, flexGrow: 1 }
});
