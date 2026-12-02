import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.md },
  listContent: { padding: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  separator: { height: tokens.spacing.md },
  search: { alignItems: "center", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.sm, minHeight: 50, paddingHorizontal: tokens.spacing.md, ...tokens.shadow.card },
  searchInput: { color: tokens.color.text, flex: 1, fontFamily: tokens.font.regular, fontSize: 15, minWidth: 0, paddingVertical: tokens.spacing.sm },
  chipRow: { gap: tokens.spacing.sm, paddingRight: tokens.spacing.md },
  chip: { alignItems: "center", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: 6, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md },
  chipActive: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  chipText: { color: tokens.color.textSecondary, fontFamily: tokens.font.bold, fontSize: 13, fontWeight: "700" },
  chipTextActive: { color: tokens.color.white },
  resultCount: { color: tokens.color.muted, fontFamily: tokens.font.monoMedium, fontSize: 12, fontWeight: "700" },
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.md, padding: 12, ...tokens.shadow.card },
  pressed: { backgroundColor: tokens.color.subtle },
  thumb: { width: 96 },
  cardCopy: { flex: 1, gap: 6, minWidth: 0, paddingVertical: tokens.spacing.xs },
  cardTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.body, fontWeight: "700", lineHeight: 22 },
  metaRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 4 },
  metaStrong: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 12, fontWeight: "700", marginRight: tokens.spacing.sm },
  meta: { color: tokens.color.muted, flexShrink: 1, fontFamily: tokens.font.regular, fontSize: 12 },
  excerpt: { color: tokens.color.textSecondary, fontFamily: tokens.font.regular, fontSize: tokens.type.meta, lineHeight: 20 }
});
