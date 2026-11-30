import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  header: {
    alignItems: "center",
    flexDirection: "row",
    marginHorizontal: -tokens.spacing.sm,
    marginTop: -tokens.spacing.sm
  },
  headerSpacer: { width: tokens.size.touchTarget },
  assistantHeaderButton: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, height: 44, justifyContent: "center", width: 44 },
  navTitle: {
    color: tokens.color.text,
    flex: 1,
    fontSize: 20,
    fontWeight: "600",
    textAlign: "center"
  },
  content: { flex: 1, gap: tokens.spacing.md },
  contextPill: {
    alignSelf: "flex-start",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.pill,
    marginTop: tokens.spacing.sm,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: 4
  },
  contextPillText: {
    color: tokens.color.primary,
    fontSize: 12,
    fontWeight: "800"
  },
  title: {
    color: tokens.color.text,
    fontSize: 26,
    fontWeight: "800"
  },
  subtitle: { color: tokens.color.muted, fontSize: 14, lineHeight: 20 },
  sectionCard: {
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  sectionHeaderRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.xs
  },
  sectionHeaderLabel: {
    color: tokens.color.text,
    fontSize: 15,
    fontWeight: "800"
  },
  stopInfoCard: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    padding: tokens.spacing.sm
  },
  stopThumb: {
    backgroundColor: tokens.color.surface,
    borderRadius: tokens.radius.md,
    height: 56,
    width: 56
  },
  stopIconFallback: {
    alignItems: "center",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.md,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  stopInfoBody: {
    flex: 1,
    gap: 2
  },
  stopInfoName: {
    color: tokens.color.text,
    fontSize: 16,
    fontWeight: "800"
  },
  stopInfoMeta: {
    color: tokens.color.muted,
    fontSize: 12
  },
  stopInfoChangeHint: {
    color: tokens.color.primary,
    fontSize: 12,
    fontWeight: "700",
    marginTop: 2
  },
  timeRow: {
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  timeCol: {
    flex: 1
  },
  sectionLabel: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "700" },
  preferenceSection: { gap: tokens.spacing.sm },
  preferenceHelper: { color: tokens.color.muted, fontSize: 13, lineHeight: 19 },
  modeRow: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  action: { gap: tokens.spacing.sm, marginTop: tokens.spacing.xs },
  removeButton: {
    alignItems: "center",
    borderColor: tokens.color.dangerBorder,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.xs,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md
  },
  removeButtonText: {
    color: tokens.color.danger,
    fontSize: 14,
    fontWeight: "700"
  },
  aiOptimizeBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    marginTop: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  aiOptimizeBannerTextCol: {
    flex: 1,
    gap: 4
  },
  aiOptimizeTitle: {
    color: tokens.color.text,
    fontSize: 17,
    fontWeight: "800"
  },
  aiOptimizeDesc: {
    color: tokens.color.muted,
    fontSize: 13,
    lineHeight: 19
  },
  disabledNotice: { backgroundColor: tokens.color.warningSurfaceAlt, borderRadius: tokens.radius.md, padding: tokens.spacing.md },
  disabledNoticeText: { color: tokens.color.text, fontSize: 14, lineHeight: 20 },
  findingsCard: {
    backgroundColor: tokens.color.warningSurfaceSoft,
    borderColor: tokens.color.warningBorderStrong,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    gap: tokens.spacing.xs,
    padding: tokens.spacing.md
  },
  findingsTitle: { color: tokens.color.warningDark, fontSize: 15, fontWeight: "800" },
  finding: { color: tokens.color.text, fontSize: 14, lineHeight: 20 },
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
  slotPickerMeta: { color: tokens.color.muted, fontSize: 12 }
});
