import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  content: { gap: tokens.spacing.lg, paddingBottom: tokens.spacing.xl, paddingHorizontal: tokens.spacing.md, paddingTop: tokens.spacing.xs },
  profileCard: { backgroundColor: tokens.color.surfaceCool, borderColor: tokens.color.borderSubtle, borderWidth: 1, borderRadius: tokens.radius.xl, gap: tokens.spacing.md, padding: tokens.spacing.md },
  identityRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.md },
  identityCopy: { flex: 1, gap: tokens.spacing.xs, minWidth: 0 },
  avatar: { alignItems: "center", backgroundColor: tokens.color.avatarSurface, borderRadius: tokens.radius.pill, height: 64, justifyContent: "center", width: 64 },
  initial: { color: tokens.color.primary, fontSize: 26, fontWeight: "800" },
  name: { color: tokens.color.text, fontSize: tokens.type.heading, fontWeight: "700" },
  factRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, minWidth: 0 },
  factText: { color: tokens.color.muted, flexShrink: 1, fontSize: 13 },
  facts: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  factChip: { alignItems: "center", backgroundColor: tokens.color.surface, borderRadius: tokens.radius.pill, flexDirection: "row", flexShrink: 1, gap: tokens.spacing.xs, paddingHorizontal: tokens.spacing.sm + tokens.spacing.xs, paddingVertical: 6 },
  factChipText: { color: tokens.color.textSecondary, flexShrink: 1, fontSize: 13, fontWeight: "600" },
  section: { gap: tokens.spacing.sm + tokens.spacing.xs },
  group: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, overflow: "hidden" },
  divider: { backgroundColor: tokens.color.borderSubtle, height: 1, marginLeft: 64 },
  editorError: { alignSelf: "stretch", color: tokens.color.danger, fontSize: 14, lineHeight: 20 },
  fullWidth: { alignSelf: "stretch" },
  modalBackdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  modalScroll: { maxHeight: "92%", maxWidth: 480, width: "100%" },
  modalCard: { alignItems: "center", backgroundColor: tokens.color.surface, borderRadius: tokens.radius.xl, gap: tokens.spacing.md, padding: tokens.spacing.md },
  modalHeader: { alignItems: "center", alignSelf: "stretch", flexDirection: "row", justifyContent: "space-between" },
  modalTitle: { color: tokens.color.text, flexShrink: 1, fontSize: tokens.type.heading, fontWeight: "700" },
  closeButton: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.pill, height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  localeField: { alignSelf: "stretch", gap: tokens.spacing.sm },
  localeOptions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  fieldLabelRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, marginBottom: tokens.spacing.xs },
  fieldLabel: { color: tokens.color.text, fontSize: 15, fontWeight: "600" },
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
