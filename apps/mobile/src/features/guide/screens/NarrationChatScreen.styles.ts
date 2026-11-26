import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  fill: { flex: 1, minHeight: 0 },
  chatLayout: { flex: 1, minHeight: 0, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 8, width: "100%", maxWidth: 1000, alignSelf: "center" },
  transcript: { gap: 16, paddingVertical: 16 },
  context: { backgroundColor: tokens.color.primarySoft, borderRadius: 14, padding: 12, flexDirection: "row", alignItems: "center", gap: 12 },
  contextText: { color: tokens.color.text, fontSize: 14, fontWeight: "700", flex: 1 },
  welcome: { gap: 14, paddingVertical: 16 },
  progress: { flexDirection: "row", gap: 10, alignItems: "center", padding: 12 },
  composer: { borderTopWidth: 1, borderTopColor: tokens.color.borderSubtle, paddingTop: 12, gap: 8, backgroundColor: tokens.color.surface },
  composerRow: { flexDirection: "row", gap: 10, alignItems: "flex-end" },
  composerInput: { flex: 1, minHeight: 48, maxHeight: 120, textAlignVertical: "top" },
  composerOptions: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 },
  overlay: { flex: 1, backgroundColor: "rgba(15,23,42,0.35)", justifyContent: "center", padding: 16 },
  sheet: { backgroundColor: tokens.color.surface, borderRadius: 18, width: "100%", maxWidth: 600, maxHeight: "85%", alignSelf: "center", overflow: "hidden" },
  container: { gap: 16, paddingBottom: 24 },
  title: { color: tokens.color.text, fontSize: 17, fontWeight: "700" },
  caption: { color: tokens.color.muted, fontSize: 13, lineHeight: 19 },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  panel: { borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: 16, padding: 16, gap: 12, backgroundColor: tokens.color.surface },
  option: { borderRadius: 20, borderWidth: 1, borderColor: tokens.color.borderSubtle, paddingHorizontal: 14, paddingVertical: 10, minHeight: 44 },
  selected: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primary },
  optionText: { color: tokens.color.text, fontSize: 14 },
  input: { borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: 12, minHeight: 46, color: tokens.color.text, padding: 12, fontSize: 15 },
  question: { minHeight: 96, textAlignVertical: "top" },
  user: { alignSelf: "flex-end", maxWidth: "95%", backgroundColor: tokens.color.primarySoft, borderRadius: 16, padding: 14, gap: 8 },
  assistant: { alignSelf: "stretch", borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: 16, padding: 14, gap: 8 },
  answer: { color: tokens.color.text, fontSize: 15, lineHeight: 24 },
  sources: { gap: 10 },
  source: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: tokens.color.borderSubtle, paddingTop: 10, gap: 6 },
  link: { color: tokens.color.primary, fontSize: 13, fontWeight: "700" },
  quote: { color: tokens.color.textSecondary, fontSize: 13, lineHeight: 20 },
  error: { color: tokens.color.danger, fontSize: 14, lineHeight: 21 }
});
