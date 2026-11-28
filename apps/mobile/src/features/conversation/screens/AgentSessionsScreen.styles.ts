import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  content: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  filters: { gap: tokens.spacing.sm },
  filter: { alignItems: "center", borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.xs, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md },
  filterActive: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primarySoft },
  filterText: { color: tokens.color.muted, fontSize: 13, fontWeight: "700" },
  filterTextActive: { color: tokens.color.primary },
  undo: { alignItems: "center", backgroundColor: tokens.color.textStrong, borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between", padding: tokens.spacing.sm },
  undoText: { color: tokens.color.white, flex: 1, fontSize: 13 },
  undoAction: { color: tokens.color.infoSurfaceBright, fontSize: 13, fontWeight: "800" },
  list: { gap: tokens.spacing.sm },
  card: { alignItems: "flex-start", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexDirection: "row" },
  cardMain: { borderRadius: tokens.radius.lg, flex: 1, flexDirection: "row", gap: tokens.spacing.sm, minWidth: 0, padding: tokens.spacing.md },
  pressed: { backgroundColor: tokens.color.subtle },
  cardCopy: { flex: 1, gap: tokens.spacing.xs, minWidth: 0 },
  cardTitle: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "700" },
  summary: { color: tokens.color.muted, fontSize: tokens.type.meta, lineHeight: 20 },
  metaRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  chip: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", flexShrink: 1, gap: 4, paddingHorizontal: tokens.spacing.sm, paddingVertical: 3 },
  chipText: { color: tokens.color.primary, flexShrink: 1, fontSize: 12, fontWeight: "700" },
  meta: { alignItems: "center", flexDirection: "row", gap: 4 },
  metaText: { color: tokens.color.muted, fontSize: 12 },
  archive: { alignItems: "center", height: 48, justifyContent: "center", width: 48 }
});
