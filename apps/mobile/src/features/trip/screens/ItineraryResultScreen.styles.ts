import { StyleSheet } from "react-native";
import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: tokens.color.surfaceAlt
  },
  topNav: {
    backgroundColor: tokens.color.white,
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: tokens.color.borderLight,
    gap: 10
  },
  navHeaderRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8
  },
  backButton: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 8,
    backgroundColor: tokens.color.surfaceMuted
  },
  navTitles: {
    flex: 1,
    minWidth: 0,
    alignItems: "center"
  },
  mobileHeaderTitles: {
    width: "100%",
    minWidth: 0,
    alignItems: "flex-start",
    gap: 2
  },
  titleEditRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: tokens.spacing.sm,
    maxWidth: "100%",
    minWidth: 0
  },
  titleEditRowMobile: {
    width: "100%"
  },
  // Full-size touch target (web ignores hitSlop); negative margins keep it from
  // pushing the title row taller than the 28px visual circle inside it.
  titleIconHit: {
    alignItems: "center",
    justifyContent: "center",
    height: 44,
    width: 44,
    marginVertical: -8,
    marginHorizontal: -8
  },
  titleIconButton: {
    width: 28,
    height: 28,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.subtle
  },
  titleIconButtonPressed: {
    backgroundColor: tokens.color.primarySoft
  },
  titleSaveButton: {
    backgroundColor: tokens.color.primary
  },
  titleSaveButtonPressed: {
    backgroundColor: tokens.color.primaryPressed
  },
  titleEditActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: tokens.spacing.xs
  },
  titleInput: {
    flex: 1,
    minWidth: 0,
    minHeight: 36,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: tokens.spacing.xs,
    borderRadius: tokens.radius.sm,
    borderWidth: 1,
    borderColor: tokens.color.primary,
    backgroundColor: tokens.color.surface,
    color: tokens.color.textStrong,
    fontSize: 18,
    fontWeight: "800"
  },
  titleEditError: {
    color: tokens.color.danger,
    fontSize: 12,
    fontWeight: "600",
    marginTop: 2
  },
  headerSubtitleRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 6
  },
  destinationSubtitle: {
    fontSize: 12,
    fontWeight: "600",
    color: tokens.color.textSecondary
  },
  navSpacer: {
    width: 44,
    height: 44
  },
  headerEditButton: {
    minHeight: 44,
    minWidth: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingHorizontal: 12,
    borderRadius: 10,
    backgroundColor: tokens.color.primarySoft,
    borderWidth: 1,
    borderColor: tokens.color.border
  },
  headerEditButtonText: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.primary
  },
  headerEditButtonCompact: {
    paddingHorizontal: 8,
    gap: 4
  },
  tabletDayTabsBar: {
    paddingHorizontal: 16,
    paddingTop: 10
  },
  destinationTitle: {
    fontSize: 18,
    fontWeight: "800",
    color: tokens.color.textStrong,
    flexShrink: 1
  },
  dateSubtitle: {
    fontSize: 12,
    color: tokens.color.muted,
    marginTop: 1
  },
  compactDateSubtitle: {
    fontSize: 11
  },
  scrollBody: {
    flex: 1
  },
  scrollContent: {
    paddingHorizontal: 16,
    paddingVertical: 14,
    gap: 14
  },
  saveSection: {
    gap: 8,
    paddingVertical: 8
  },
  saveNotice: {
    color: tokens.color.muted,
    fontSize: 13,
    lineHeight: 19
  },
  inlineMapSection: {
    width: "100%",
    gap: 8
  },
  sectionHeadingRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10
  },
  sectionHeading: {
    fontSize: 15,
    fontWeight: "700",
    color: tokens.color.textStrong
  },
  addSlotDayButton: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 5,
    paddingHorizontal: 12,
    borderRadius: 10,
    backgroundColor: tokens.color.primarySoft,
    borderWidth: 1,
    borderColor: tokens.color.border
  },
  addSlotDayButtonText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  tabletSplitContainer: {
    flex: 1,
    flexDirection: "row",
    paddingHorizontal: 16,
    paddingTop: 14,
    gap: 16
  },
  tabletMapPane: {
    width: "44%",
    maxWidth: 420
  },
  tabletTimelinePane: {
    flex: 1
  },
  tabletTimelineContent: {
    paddingBottom: 24,
    gap: 14
  },
  timelineSlotRow: {
    flexDirection: "row",
    alignItems: "stretch",
    gap: 10
  },
  timelineRailCol: {
    width: 18,
    alignItems: "center"
  },
  timelineRailDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: tokens.color.primary,
    marginTop: 20
  },
  timelineRailDotSelected: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: tokens.color.accentStrong
  },
  timelineRailLine: {
    flex: 1,
    width: 2,
    backgroundColor: tokens.color.border,
    marginTop: 4
  },
  timelineCardWrapper: {
    flex: 1
  },
  dayOverviewCard: {
    backgroundColor: tokens.color.white,
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: tokens.color.borderLight,
    gap: 6
  },
  dayOverviewTitleRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between"
  },
  dayThemeText: {
    fontSize: 14,
    fontWeight: "800",
    color: tokens.color.textStrong
  },
  dayMetricsRow: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 10
  },
  dayMetricItem: {
    fontSize: 12,
    color: tokens.color.muted
  },
  slotsList: {
    gap: 8
  },
  deleteSection: {
    paddingTop: 4,
    paddingBottom: 12
  },
  deletePlanButton: {
    minHeight: 48,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: tokens.color.dangerBorder,
    backgroundColor: tokens.color.dangerSurface,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 16,
    paddingVertical: 12
  },
  deletePlanButtonText: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.dangerStrong
  },
  statePad: { paddingHorizontal: tokens.spacing.md, paddingTop: tokens.spacing.sm },
  quickActions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  quickAction: { alignItems: "center", backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexGrow: 1, gap: tokens.spacing.xs, minHeight: 84, minWidth: "45%", padding: tokens.spacing.sm },
  quickActionPressed: { backgroundColor: tokens.color.subtle },
  quickActionIcon: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.md, height: 40, justifyContent: "center", width: 40 },
  quickActionIconDanger: { backgroundColor: tokens.color.dangerSurface },
  quickActionText: { color: tokens.color.text, fontSize: 12, fontWeight: "700", textAlign: "center" },
  quickActionDescription: { color: tokens.color.muted, fontSize: 11, textAlign: "center" },
  assistantButton: {
    alignItems: "center",
    alignSelf: "flex-end",
    backgroundColor: tokens.color.primary,
    borderRadius: tokens.radius.pill,
    elevation: 4,
    flexDirection: "row",
    gap: 6,
    minHeight: 48,
    minWidth: 44,
    marginHorizontal: 16,
    marginVertical: 8,
    paddingHorizontal: 14,
    shadowColor: tokens.color.shadow,
    shadowOpacity: 0.16,
    shadowRadius: 6
  },
  assistantButtonText: { color: tokens.color.white, fontSize: 13, fontWeight: "800" },
  confirmModalOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: "rgba(17, 21, 39, 0.72)",
    justifyContent: "center",
    alignItems: "center",
    padding: 20,
    zIndex: 9999,
    elevation: 24
  },
  confirmModalBackdrop: {
    position: "absolute",
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    zIndex: 1
  },
  confirmModalCard: {
    width: "100%",
    maxWidth: 400,
    backgroundColor: tokens.color.white,
    borderRadius: 20,
    padding: 20,
    gap: 12,
    zIndex: 2,
    elevation: 25
  },
  confirmModalTitle: {
    fontSize: 17,
    fontWeight: "800",
    color: tokens.color.textStrong
  },
  confirmModalMessage: {
    fontSize: 14,
    color: tokens.color.textSecondary,
    lineHeight: 20
  },
  deleteErrorBanner: {
    backgroundColor: tokens.color.dangerSurface,
    borderWidth: 1,
    borderColor: tokens.color.dangerBorder,
    borderRadius: 10,
    padding: 10
  },
  deleteErrorText: {
    fontSize: 13,
    fontWeight: "600",
    color: tokens.color.dangerStrong,
    lineHeight: 18
  },
  confirmModalActions: {
    flexDirection: "row",
    gap: 10,
    paddingTop: 4
  },
  confirmCancelBtn: {
    flex: 1,
    minHeight: 44,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: tokens.color.borderStrong,
    backgroundColor: tokens.color.white,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 12
  },
  confirmCancelBtnText: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.textGray
  },
  confirmDeleteBtn: {
    flex: 1,
    minHeight: 44,
    borderRadius: 12,
    backgroundColor: tokens.color.dangerStrong,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 12
  },
  confirmDeleteBtnDisabled: {
    opacity: 0.65
  },
  confirmDeleteBtnText: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.white
  },
  emptyWrapper: {
    flex: 1,
    paddingBottom: 24
  }
});
