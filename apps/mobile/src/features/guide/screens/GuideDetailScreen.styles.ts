import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.lg, paddingBottom: tokens.spacing.xl },
  panel: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  hint: { color: tokens.color.muted, fontSize: tokens.type.supporting, lineHeight: 20 },
  modeRow: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  mode: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 6, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md },
  modeActive: { backgroundColor: tokens.color.primary },
  modeText: { color: tokens.color.primary, fontSize: 13, fontWeight: "700" },
  modeTextActive: { color: tokens.color.white },
  steps: { gap: tokens.spacing.xs },
  step: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  stepText: { color: tokens.color.textSecondary, fontSize: 13 },
  answer: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  answerText: { color: tokens.color.text, fontSize: tokens.type.body, lineHeight: 24 },
  citation: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, minHeight: 32 },
  citationIndex: { color: tokens.color.primary, fontSize: 12, fontWeight: "800" },
  citationText: { color: tokens.color.textSecondary, flex: 1, fontSize: 12 },
  source: { alignItems: "center", borderTopColor: tokens.color.borderSubtle, borderTopWidth: StyleSheet.hairlineWidth, flexDirection: "row", gap: tokens.spacing.sm, minHeight: 48, paddingTop: tokens.spacing.sm },
  sourceCopy: { flex: 1, minWidth: 0 },
  sourceUrl: { color: tokens.color.primary, fontSize: 14, fontWeight: "700" },
  sourceMeta: { color: tokens.color.muted, fontSize: 12, marginTop: 2 }
});
