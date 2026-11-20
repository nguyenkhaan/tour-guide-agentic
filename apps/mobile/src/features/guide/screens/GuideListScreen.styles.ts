import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.md },
  listContent: { padding: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  separator: { height: tokens.spacing.md },
  search: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.sm, minHeight: 48, paddingHorizontal: tokens.spacing.md },
  searchInput: { color: tokens.color.text, flex: 1, fontSize: 15, minWidth: 0, paddingVertical: tokens.spacing.sm },
  chipRow: { gap: tokens.spacing.sm, paddingRight: tokens.spacing.md },
  chip: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 6, minHeight: 38, paddingHorizontal: tokens.spacing.md },
  chipActive: { backgroundColor: tokens.color.primary },
  chipText: { color: tokens.color.primary, fontSize: 13, fontWeight: "700" },
  chipTextActive: { color: tokens.color.white },
  resultCount: { color: tokens.color.muted, fontSize: 13, fontWeight: "700" },
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.md, padding: tokens.spacing.sm },
  pressed: { backgroundColor: tokens.color.subtle },
  thumb: { width: 96 },
  cardCopy: { flex: 1, gap: 6, minWidth: 0, paddingVertical: tokens.spacing.xs },
  cardTitle: { color: tokens.color.text, fontSize: 16, fontWeight: "800", lineHeight: 21 },
  metaRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 4 },
  metaStrong: { color: tokens.color.primary, fontSize: 12, fontWeight: "700", marginRight: tokens.spacing.sm },
  meta: { color: tokens.color.muted, flexShrink: 1, fontSize: 12 },
  excerpt: { color: tokens.color.textSecondary, fontSize: 13, lineHeight: 18 }
});
