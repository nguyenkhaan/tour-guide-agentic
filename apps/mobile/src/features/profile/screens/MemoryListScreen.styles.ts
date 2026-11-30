import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  cardMain: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: tokens.size.touchTarget },
  cardCopy: { flex: 1, gap: 4, minWidth: 0 },
  cardHead: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  cardTitle: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "600" },
  metaRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 4 },
  meta: { color: tokens.color.muted, fontSize: tokens.type.meta, lineHeight: 19 },
  sensitive: { alignItems: "center", backgroundColor: tokens.color.warningSurface, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 3, marginRight: 4, paddingHorizontal: 6, paddingVertical: 2 },
  sensitiveText: { color: tokens.color.warningText, fontSize: 11, fontWeight: "700" },
  detail: { borderTopColor: tokens.color.borderSubtle, borderTopWidth: StyleSheet.hairlineWidth, gap: tokens.spacing.xs, paddingTop: tokens.spacing.sm },
  detailRow: { alignItems: "flex-start", flexDirection: "row", gap: tokens.spacing.sm },
  detailLabel: { color: tokens.color.muted, fontSize: 13, width: 84 },
  detailValue: { color: tokens.color.text, fontSize: tokens.type.supporting, lineHeight: 20 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  editRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  input: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, color: tokens.color.text, fontSize: tokens.type.body, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.sm },
  switchRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  switchLabel: { color: tokens.color.text, flex: 1, fontSize: 13 },
  suggestion: { backgroundColor: tokens.color.primaryGhost, borderRadius: tokens.radius.lg, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  suggestionTitle: { color: tokens.color.text, flex: 1, fontSize: tokens.type.body, fontWeight: "700" },
  quote: { color: tokens.color.textSecondary, fontSize: 13, fontStyle: "italic" },
  suggestionText: { color: tokens.color.text, fontSize: 14, fontWeight: "700" },
  undo: { alignItems: "center", backgroundColor: tokens.color.textStrong, borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.sm, padding: tokens.spacing.sm },
  undoText: { color: tokens.color.white, flex: 1, fontSize: 13 },
  undoAction: { color: tokens.color.infoSurfaceBright, fontSize: 13, fontWeight: "800" }
});
