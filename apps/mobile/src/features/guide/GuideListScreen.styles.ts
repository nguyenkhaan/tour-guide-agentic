import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.lg, paddingHorizontal: tokens.spacing.md },
  header: { gap: tokens.spacing.xs, paddingTop: tokens.spacing.sm },
  eyebrow: { color: tokens.color.primary, fontSize: 12, fontWeight: "800", letterSpacing: 0.5, textTransform: "uppercase" },
  title: { color: tokens.color.text, fontSize: 30, fontWeight: "800", letterSpacing: -0.5 },
  subtitle: { color: tokens.color.muted, fontSize: 15, lineHeight: 21 },
  languageRow: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  languageToggle: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.sm },
  languageText: { color: tokens.color.primary, fontSize: 12, fontWeight: "800" },
  search: { alignItems: "center", backgroundColor: tokens.color.surfaceCool, borderColor: tokens.color.borderLight, borderRadius: tokens.radius.md, borderWidth: 1, flexDirection: "row", minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.sm },
  searchInput: { color: tokens.color.text, flex: 1, fontSize: 15, marginLeft: tokens.spacing.sm, paddingVertical: tokens.spacing.sm },
  filterScroll: { flexGrow: 0 },
  filterRow: { gap: tokens.spacing.sm, paddingRight: tokens.spacing.md },
  filter: { alignItems: "center", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderLight, borderRadius: tokens.radius.pill, borderWidth: 1, justifyContent: "center", minHeight: 40, paddingHorizontal: tokens.spacing.md },
  filterActive: { backgroundColor: tokens.color.primary, borderColor: tokens.color.primary },
  filterText: { color: tokens.color.muted, fontSize: 13, fontWeight: "700" },
  filterTextActive: { color: tokens.color.white },
  listHeader: { alignItems: "baseline", flexDirection: "row", justifyContent: "space-between" },
  resultCount: { color: tokens.color.muted, fontSize: 13 },
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderLight, borderRadius: tokens.radius.lg, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.sm, minHeight: 132, overflow: "hidden", padding: tokens.spacing.sm },
  cardImage: { width: 112 },
  cardContent: { flex: 1, gap: tokens.spacing.xs, justifyContent: "center", paddingVertical: tokens.spacing.xs },
  destination: { color: tokens.color.primary, fontSize: 11, fontWeight: "800", letterSpacing: 0.4, textTransform: "uppercase" },
  cardTitle: { color: tokens.color.text, fontSize: 17, fontWeight: "800", lineHeight: 22 },
  category: { color: tokens.color.accent, fontSize: 12, fontWeight: "700" },
  excerpt: { color: tokens.color.muted, fontSize: 13, lineHeight: 18 },
  source: { color: tokens.color.mutedStrong, fontSize: 11, marginTop: tokens.spacing.xs },
  unavailable: { color: tokens.color.muted, fontSize: 12, fontStyle: "italic" }
});
