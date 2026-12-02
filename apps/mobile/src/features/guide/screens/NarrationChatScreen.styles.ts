import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  fill: { flex: 1, minHeight: 0 },
  chatLayout: { flex: 1, minHeight: 0, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 8, width: "100%", maxWidth: 1000, alignSelf: "center" },
  transcript: { gap: 16, paddingVertical: 16 },
  headerActions: { flexDirection: "row", gap: 6 },
  headerAction: { width: tokens.size.touchTarget, height: tokens.size.touchTarget, alignItems: "center", justifyContent: "center", borderRadius: tokens.radius.pill, backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderWidth: 1 },
  context: { backgroundColor: tokens.color.greenSoft, borderRadius: tokens.radius.md, padding: 14, flexDirection: "row", alignItems: "center", gap: 12 },
  contextText: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: 14, fontWeight: "700", flex: 1 },
  welcome: { gap: 12, paddingVertical: 12 },
  progress: { flexDirection: "row", gap: 10, alignItems: "center", padding: 12 },
  composer: { borderTopWidth: 1, borderTopColor: tokens.color.borderSubtle, paddingTop: 12, gap: 8, backgroundColor: tokens.color.bg },
  composerRow: { flexDirection: "row", gap: 10, alignItems: "flex-end" },
  composerInput: { flex: 1, minHeight: 48, maxHeight: 120, textAlignVertical: "top" },
  composerOptions: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 },
  overlay: { flex: 1, backgroundColor: tokens.color.backdrop, justifyContent: "center", padding: 16 },
  sheet: { backgroundColor: tokens.color.bg, borderRadius: 28, width: "100%", maxWidth: 600, maxHeight: "85%", alignSelf: "center", overflow: "hidden", ...tokens.shadow.floating },
  container: { gap: 16, paddingBottom: 24 },
  title: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700" },
  caption: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.meta, lineHeight: 20 },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  panel: { borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, padding: 16, gap: 12, backgroundColor: tokens.color.surface, ...tokens.shadow.card },
  option: { backgroundColor: tokens.color.surface, borderRadius: tokens.radius.pill, borderWidth: 1, borderColor: tokens.color.borderSubtle, paddingHorizontal: 14, paddingVertical: 10, minHeight: tokens.size.touchTarget, justifyContent: "center" },
  selected: { backgroundColor: tokens.color.greenSoft, borderColor: tokens.color.green },
  optionText: { color: tokens.color.text, fontFamily: tokens.font.medium, fontSize: 14 },
  input: { backgroundColor: tokens.color.surface, borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, minHeight: tokens.size.touchTarget, color: tokens.color.text, fontFamily: tokens.font.regular, padding: 12, fontSize: 15 },
  question: { minHeight: 96, textAlignVertical: "top" },
  user: { alignSelf: "flex-end", maxWidth: "85%", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.lg, borderBottomRightRadius: 8, padding: 14, gap: 8 },
  assistant: { alignSelf: "stretch", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderWidth: 1, borderRadius: tokens.radius.lg, borderBottomLeftRadius: 8, padding: 16, gap: 8, ...tokens.shadow.card },
  answer: { color: tokens.color.text, fontFamily: tokens.font.regular, fontSize: tokens.type.body, lineHeight: 24 },
  sources: { gap: 10 },
  source: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: tokens.color.borderSubtle, paddingTop: 10, gap: 6 },
  link: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 13, fontWeight: "700" },
  quote: { color: tokens.color.textSecondary, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  error: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 21 }
});
