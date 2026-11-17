import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.lg },
  hero: { gap: tokens.spacing.sm },
  chipRow: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  chip: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", flexShrink: 1, gap: tokens.spacing.xs, maxWidth: "100%", minHeight: 28, paddingHorizontal: tokens.spacing.sm },
  chipText: { color: tokens.color.primary, flexShrink: 1, fontSize: 12, fontWeight: "800" },
  title: { color: tokens.color.text, fontSize: 24, fontWeight: "800", lineHeight: 30 },
  caption: { color: tokens.color.muted, fontSize: 13, lineHeight: 18 },
  facts: { backgroundColor: tokens.color.surfaceCool, borderRadius: tokens.radius.lg, gap: tokens.spacing.md, padding: tokens.spacing.md },
  factRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  factCopy: { flex: 1, gap: 2, minWidth: 0 },
  factLabel: { color: tokens.color.muted, fontSize: 12, fontWeight: "700" },
  factValue: { color: tokens.color.text, fontSize: 14, fontWeight: "700", lineHeight: 20 },
  factUnverified: { color: tokens.color.warningText, fontWeight: "600" },
  section: { gap: tokens.spacing.sm },
  body: { color: tokens.color.textSecondary, fontSize: 14, lineHeight: 22 },
  more: { alignItems: "center", alignSelf: "flex-start", flexDirection: "row", gap: tokens.spacing.xs, minHeight: 32 },
  moreText: { color: tokens.color.primary, fontSize: 13, fontWeight: "800" },
  galleryRow: { gap: tokens.spacing.sm, paddingRight: tokens.spacing.md },
  galleryItem: { width: 160 }
});
