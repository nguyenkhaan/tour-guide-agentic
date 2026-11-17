import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md },
  hero: { gap: tokens.spacing.sm },
  title: { color: tokens.color.text, fontSize: 27, fontWeight: "800", lineHeight: 32 },
  meta: { color: tokens.color.primary, fontSize: 13, fontWeight: "800" },
  excerpt: { color: tokens.color.muted, fontSize: 15, lineHeight: 23 },
  section: { gap: tokens.spacing.sm },
  sectionTitle: { color: tokens.color.text, fontSize: 18, fontWeight: "800" },
  body: { color: tokens.color.textSecondary, fontSize: 15, lineHeight: 23 },
  facts: { backgroundColor: tokens.color.surfaceCool, borderRadius: tokens.radius.md, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  fact: { color: tokens.color.textSecondary, fontSize: 14, lineHeight: 20 },
  factStrong: { color: tokens.color.text, fontWeight: "800" },
  galleryRow: { gap: tokens.spacing.sm },
  galleryItem: { width: 148 },
  galleryUnavailable: { color: tokens.color.muted, fontSize: 12, fontStyle: "italic" },
  unavailable: { color: tokens.color.muted, fontSize: 14, fontStyle: "italic" },
  divider: { backgroundColor: tokens.color.borderLight, height: StyleSheet.hairlineWidth }
});
