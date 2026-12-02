import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  // Ink identity card with lime mono stats (28-ho-so)
  profileCard: { backgroundColor: tokens.color.ink, borderRadius: tokens.radius.xl, padding: 20, ...tokens.shadow.card },
  identityRow: { alignItems: "center", flexDirection: "row", gap: 14 },
  identityCopy: { flex: 1, minWidth: 0 },
  avatar: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: 32, height: 64, justifyContent: "center", width: 64 },
  initial: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: 24 },
  name: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 18 },
  email: { color: "rgba(255,255,255,0.7)", fontFamily: tokens.font.regular, fontSize: 13 },
  stats: { flexDirection: "row", gap: 8, marginTop: 18 },
  stat: { backgroundColor: "rgba(255,255,255,0.08)", borderRadius: 16, flex: 1, paddingHorizontal: 12, paddingVertical: 10 },
  statValue: { color: tokens.color.lime, fontFamily: tokens.font.monoSemibold, fontSize: 20 },
  statLabel: { color: "rgba(255,255,255,0.7)", fontFamily: tokens.font.regular, fontSize: 11.5 },
  list: { gap: 12 },
  logout: { marginTop: 20 },
  demoCatalog: { marginTop: 16 },
  editorError: { alignSelf: "stretch", color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 20 },
  fullWidth: { alignSelf: "stretch" },
  modalBackdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  modalScroll: { maxHeight: "92%", maxWidth: 480, width: "100%" },
  modalCard: { alignItems: "center", backgroundColor: tokens.color.surface, borderRadius: 28, gap: tokens.spacing.md, padding: tokens.spacing.lg, ...tokens.shadow.floating },
  modalHeader: { alignItems: "center", alignSelf: "stretch", flexDirection: "row", justifyContent: "space-between" },
  modalTitle: { color: tokens.color.text, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: tokens.type.heading, fontWeight: "700" },
  closeButton: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.pill, height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  localeField: { alignSelf: "stretch", gap: tokens.spacing.sm },
  localeOptions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  fieldLabelRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, marginBottom: tokens.spacing.xs },
  fieldLabel: { color: tokens.color.text, fontFamily: tokens.font.semibold, fontSize: 15, fontWeight: "600" },
  modalActions: { alignSelf: "stretch", flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  modalAction: { flexBasis: 120, flexGrow: 1 }
});

export const preferenceStyles = StyleSheet.create({
  group: { backgroundColor: tokens.color.surfaceSoft, borderRadius: tokens.radius.md, gap: tokens.spacing.sm, marginBottom: tokens.spacing.sm, padding: tokens.spacing.sm + tokens.spacing.xs },
  groupHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between" },
  key: { color: tokens.color.text, flexShrink: 1, fontSize: 14, fontWeight: "800" },
  iconButton: { alignItems: "center", height: 32, justifyContent: "center", width: 32 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.xs + 2 },
  badge: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, flexDirection: "row", gap: tokens.spacing.xs, maxWidth: "100%", minHeight: 32, paddingHorizontal: tokens.spacing.sm + tokens.spacing.xs },
  badgeText: { color: tokens.color.primary, flexShrink: 1, fontSize: 13, fontWeight: "600" },
  addValue: { alignItems: "center", borderColor: tokens.color.primary, borderRadius: tokens.radius.pill, borderStyle: "dashed", borderWidth: 1, flexDirection: "row", gap: tokens.spacing.xs, minHeight: 32, paddingHorizontal: tokens.spacing.sm + tokens.spacing.xs },
  addValueText: { color: tokens.color.primary, fontSize: 13, fontWeight: "700" },
  addGroup: { alignItems: "center", borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderStyle: "dashed", borderWidth: 1, flexDirection: "row", gap: tokens.spacing.xs, justifyContent: "center", minHeight: tokens.size.touchTarget },
  groupInput: { borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.text, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.sm + tokens.spacing.xs },
  inlineInput: { borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.text, minHeight: 32, minWidth: 100, paddingHorizontal: tokens.spacing.sm, paddingVertical: 4 }
});
