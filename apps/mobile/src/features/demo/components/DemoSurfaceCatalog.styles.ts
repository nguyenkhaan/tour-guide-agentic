import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, overflow: "hidden" },
  header: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm + tokens.spacing.xs, minHeight: 60, paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.sm },
  headerCopy: { flex: 1, gap: tokens.spacing.xxs, minWidth: 0 },
  title: { color: tokens.color.text, fontSize: 15, fontWeight: "700" },
  summary: { color: tokens.color.muted, fontSize: 12 },
  list: { borderTopColor: tokens.color.borderSubtle, borderTopWidth: 1 },
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm + tokens.spacing.xs, minHeight: 52, paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.sm },
  pressed: { backgroundColor: tokens.color.subtle },
  rowCopy: { flex: 1, gap: tokens.spacing.xxs, minWidth: 0 },
  rowTitle: { color: tokens.color.text, fontSize: 14, fontWeight: "600" },
  route: { color: tokens.color.muted, fontSize: 12 },
  chip: { alignItems: "center", borderRadius: tokens.radius.pill, flexDirection: "row", gap: 3, paddingHorizontal: tokens.spacing.sm, paddingVertical: 3 },
  chipApi: { backgroundColor: tokens.color.successSurface },
  chipDemo: { backgroundColor: tokens.color.surfacePink },
  chipText: { fontSize: 12, fontWeight: "800" },
  chipApiText: { color: tokens.color.success },
  chipDemoText: { color: tokens.color.accentStrong }
});
