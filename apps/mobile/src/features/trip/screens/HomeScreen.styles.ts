import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.lg, paddingBottom: tokens.spacing.xl, paddingTop: tokens.spacing.sm },
  greetingRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  avatar: { alignItems: "center", backgroundColor: tokens.color.avatarSurface, borderRadius: tokens.radius.pill, height: 44, justifyContent: "center", width: 44 },
  avatarText: { color: tokens.color.primary, fontSize: tokens.type.title, fontWeight: "700" },
  greetingCopy: { flex: 1, minWidth: 0 },
  greetingTitle: { color: tokens.color.text, fontSize: tokens.type.heading, fontWeight: "700" },
  greetingSubtitle: { color: tokens.color.muted, fontSize: 13, marginTop: 2 },
  hero: { backgroundColor: tokens.color.primary, borderRadius: tokens.radius.xl, gap: tokens.spacing.sm, overflow: "hidden", padding: tokens.spacing.lg },
  heroHeading: { alignItems: "center", flexDirection: "row", gap: 12 },
  heroIcon: { alignItems: "center", backgroundColor: tokens.color.white, borderRadius: tokens.radius.md, height: 48, justifyContent: "center", width: 48 },
  heroTitle: { color: tokens.color.white, flex: 1, fontSize: tokens.type.display, fontWeight: "700", lineHeight: 32 },
  heroSubtitle: { color: tokens.color.infoSurfaceBright, fontSize: tokens.type.supporting, lineHeight: 22 },
  heroButton: { backgroundColor: tokens.color.white, borderColor: tokens.color.white, marginTop: tokens.spacing.xs },
  section: { gap: tokens.spacing.sm },
  emptyCard: { backgroundColor: tokens.color.surfaceCool, borderRadius: tokens.radius.lg },
  tileGrid: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  tripCard: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, overflow: "hidden", padding: tokens.spacing.sm },
  tripBody: { gap: tokens.spacing.sm, paddingHorizontal: tokens.spacing.xs, paddingTop: tokens.spacing.md },
  tripTitle: { color: tokens.color.text, fontSize: tokens.type.title, fontWeight: "700" },
  statusChip: { alignItems: "center", alignSelf: "flex-start", borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.xs, paddingHorizontal: tokens.spacing.sm, paddingVertical: 4 },
  statusSuccess: { backgroundColor: tokens.color.successSurface },
  statusInfo: { backgroundColor: tokens.color.infoSurface },
  statusNeutral: { backgroundColor: tokens.color.surfaceMuted },
  statusText: { fontSize: 12, fontWeight: "800" },
  metaRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, minWidth: 0 },
  metaText: { color: tokens.color.muted, flexShrink: 1, fontSize: 13 },
  rowCard: { alignItems: "center", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexDirection: "row", gap: 12, padding: 12 },
  pressed: { backgroundColor: tokens.color.subtle },
  thumb: { width: 72 },
  rowCopy: { flex: 1, gap: tokens.spacing.xs, minWidth: 0 },
  rowTitle: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "700" }
});
