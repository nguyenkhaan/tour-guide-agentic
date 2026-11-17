import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.lg, paddingBottom: tokens.spacing.xl, paddingHorizontal: tokens.spacing.md },
  hero: { backgroundColor: tokens.color.primary, borderRadius: tokens.radius.xl, gap: tokens.spacing.sm, overflow: "hidden", padding: tokens.spacing.lg },
  heroEyebrow: { color: tokens.color.infoSurfaceBright, fontSize: 12, fontWeight: "800", letterSpacing: 0.6, textTransform: "uppercase" },
  heroTitle: { color: tokens.color.white, fontSize: 29, fontWeight: "800", lineHeight: 35 },
  heroSubtitle: { color: tokens.color.infoSurfaceBright, fontSize: 14, lineHeight: 21 },
  sectionHeader: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", gap: tokens.spacing.sm },
  sectionHeaderNarrow: { alignItems: "flex-start", flexDirection: "column", gap: tokens.spacing.xs },
  sectionTitle: { color: tokens.color.text, flexShrink: 1, fontSize: 19, fontWeight: "800" },
  sectionLinkNarrow: { alignSelf: "flex-end" },
  link: { color: tokens.color.primary, fontSize: 13, fontWeight: "800" },
  tripCard: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderLight, borderRadius: tokens.radius.lg, borderWidth: 1, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  tripTop: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  tripIcon: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.md, height: 44, justifyContent: "center", width: 44 },
  tripCopy: { flex: 1, gap: tokens.spacing.xxs },
  tripDestination: { color: tokens.color.primary, fontSize: 12, fontWeight: "800" },
  tripTitle: { color: tokens.color.text, fontSize: 17, fontWeight: "800" },
  tripMeta: { color: tokens.color.muted, fontSize: 13 },
  tripAction: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, minHeight: 42, justifyContent: "center", paddingHorizontal: tokens.spacing.md },
  tripActionText: { color: tokens.color.primary, fontSize: 13, fontWeight: "800" },
  destinationGrid: { gap: tokens.spacing.sm },
  destinationRow: { flexDirection: "row", gap: tokens.spacing.sm },
  destinationCard: { backgroundColor: tokens.color.surfaceCool, borderRadius: tokens.radius.lg, flex: 1, gap: tokens.spacing.xs, minHeight: 108, padding: tokens.spacing.md },
  destinationBadge: { alignItems: "center", backgroundColor: tokens.color.infoSurfaceBright, borderRadius: tokens.radius.pill, height: 34, justifyContent: "center", width: 34 },
  destinationName: { color: tokens.color.text, fontSize: 16, fontWeight: "800" },
  destinationHint: { color: tokens.color.muted, fontSize: 12, lineHeight: 17 },
  empty: { color: tokens.color.muted, fontSize: 14, lineHeight: 20 },
  unavailable: { color: tokens.color.muted, fontSize: 13, fontStyle: "italic" }
});
