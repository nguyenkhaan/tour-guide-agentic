import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  header: {
    alignItems: "center",
    flexDirection: "row",
    marginHorizontal: -tokens.spacing.sm,
    marginTop: -tokens.spacing.sm
  },
  headerSpacer: { width: tokens.size.touchTarget },
  navTitle: { color: tokens.color.text, flex: 1, fontSize: 20, fontWeight: "600", textAlign: "center" },
  content: { flex: 1, gap: tokens.spacing.md },
  title: { color: tokens.color.text, fontSize: 29, fontWeight: "800", marginTop: tokens.spacing.md },
  subtitle: { color: tokens.color.muted, fontSize: 15, lineHeight: 22 },
  slotCard: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.lg, gap: tokens.spacing.xs, padding: tokens.spacing.md },
  slotName: { color: tokens.color.text, fontSize: 17, fontWeight: "800" },
  slotMeta: { color: tokens.color.muted, fontSize: 14 },
  sectionLabel: { color: tokens.color.text, fontSize: 16, fontWeight: "800" },
  preferenceSection: { gap: tokens.spacing.sm },
  preferenceHelper: { color: tokens.color.muted, fontSize: 13, lineHeight: 19 },
  modeRow: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  action: { gap: tokens.spacing.sm, marginTop: tokens.spacing.sm },
  disabledNotice: { backgroundColor: "#FFF5E8", borderRadius: tokens.radius.md, padding: tokens.spacing.md },
  disabledNoticeText: { color: tokens.color.text, fontSize: 14, lineHeight: 20 },
  findingsCard: { backgroundColor: "#FFF9E8", borderColor: "#F0C36A", borderRadius: tokens.radius.md, borderWidth: 1, gap: tokens.spacing.xs, padding: tokens.spacing.md },
  findingsTitle: { color: "#9A5B00", fontSize: 15, fontWeight: "800" },
  finding: { color: tokens.color.text, fontSize: 14, lineHeight: 20 },
  successCard: { backgroundColor: "#E4FAF0", borderRadius: tokens.radius.md, padding: tokens.spacing.md },
  successText: { color: tokens.color.success, fontSize: 14, lineHeight: 20 },
  errorText: { color: tokens.color.danger, fontSize: 14, lineHeight: 20 },
  emptyText: { color: tokens.color.muted, fontSize: 15, lineHeight: 22 },
  slotPickerList: { gap: tokens.spacing.xs },
  slotPickerItem: {
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    gap: 2,
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm
  },
  slotPickerItemSelected: {
    backgroundColor: tokens.color.primarySoft,
    borderColor: tokens.color.primary
  },
  slotPickerTitle: { color: tokens.color.text, fontSize: 14, fontWeight: "700" },
  slotPickerMeta: { color: tokens.color.muted, fontSize: 12 },
  selectedPoiBox: {
    alignItems: "center",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.md,
    flexDirection: "row",
    gap: tokens.spacing.xs,
    padding: tokens.spacing.sm
  },
  selectedPoiText: { color: tokens.color.primary, flex: 1, fontSize: 14, fontWeight: "700" },
  removeNotice: {
    alignItems: "center",
    backgroundColor: "#FEF2F2",
    borderColor: "#FCA5A5",
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  removeNoticeText: { color: tokens.color.danger, flex: 1, fontSize: 14, lineHeight: 20 }
});
