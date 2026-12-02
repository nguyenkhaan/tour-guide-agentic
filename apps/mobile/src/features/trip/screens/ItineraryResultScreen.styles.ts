import { StyleSheet } from "react-native";
import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: tokens.color.bg
  },
  topNav: {
    backgroundColor: tokens.color.bg,
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 12,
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
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.card,
    ...tokens.shadow.card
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
    backgroundColor: tokens.color.sunk
  },
  titleIconButtonPressed: {
    backgroundColor: tokens.color.greenSoft
  },
  titleSaveButton: {
    backgroundColor: tokens.color.green
  },
  titleSaveButtonPressed: {
    backgroundColor: tokens.color.greenDark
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
    borderRadius: tokens.radius.md,
    borderWidth: 1.5,
    borderColor: tokens.color.ink,
    backgroundColor: tokens.color.card,
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 18
  },
  titleEditError: {
    color: tokens.color.red,
    fontFamily: tokens.font.semibold,
    fontSize: 12,
    marginTop: 2
  },
  headerSubtitleRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 6
  },
  destinationSubtitle: {
    fontFamily: tokens.font.monoSemibold,
    fontSize: 10.5,
    letterSpacing: 0.8,
    textTransform: "uppercase",
    color: tokens.color.muted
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
    paddingHorizontal: 14,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.card,
    ...tokens.shadow.card
  },
  headerEditButtonText: {
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    color: tokens.color.ink
  },
  headerEditButtonCompact: {
    paddingHorizontal: 10,
    gap: 4
  },
  tabletDayTabsBar: {
    paddingHorizontal: 16,
    paddingTop: 10
  },
  destinationTitle: {
    fontFamily: tokens.font.bold,
    fontSize: 18,
    color: tokens.color.ink,
    flexShrink: 1
  },
  dateSubtitle: {
    fontFamily: tokens.font.monoMedium,
    fontSize: 11,
    color: tokens.color.muted,
    marginTop: 1
  },
  compactDateSubtitle: {
    fontSize: 10.5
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
    gap: 10,
    paddingVertical: 8
  },
  saveNotice: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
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
    fontFamily: tokens.font.bold,
    fontSize: 17,
    color: tokens.color.ink
  },
  addSlotDayButton: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 5,
    paddingHorizontal: 14,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.card,
    ...tokens.shadow.card
  },
  addSlotDayButtonText: {
    fontFamily: tokens.font.semibold,
    fontSize: 12.5,
    color: tokens.color.ink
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
    width: 12,
    height: 12,
    borderRadius: 6,
    borderWidth: 2,
    borderColor: tokens.color.ink,
    backgroundColor: tokens.color.bg,
    marginTop: 20
  },
  timelineRailDotSelected: {
    width: 14,
    height: 14,
    borderRadius: 7,
    borderColor: tokens.color.green,
    backgroundColor: tokens.color.green
  },
  timelineRailLine: {
    flex: 1,
    width: 1.5,
    backgroundColor: tokens.color.timelineDash,
    marginTop: 4
  },
  timelineCardWrapper: {
    flex: 1
  },
  dayOverviewCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    padding: 16,
    gap: 8,
    ...tokens.shadow.card
  },
  dayOverviewTitleRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between"
  },
  dayThemeText: {
    fontFamily: tokens.font.extrabold,
    fontSize: 17,
    color: tokens.color.ink
  },
  dayMetricsRow: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 10
  },
  dayMetricItem: {
    fontFamily: tokens.font.monoMedium,
    fontSize: 11.5,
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
    minHeight: 50,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.redSoft,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 18,
    paddingVertical: 12
  },
  deletePlanButtonText: {
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    color: tokens.color.red
  },
  statePad: { paddingHorizontal: tokens.spacing.md, paddingTop: tokens.spacing.sm },
  quickActions: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  quickAction: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.listItem,
    flexGrow: 1,
    gap: tokens.spacing.xs,
    minHeight: 92,
    minWidth: "45%",
    padding: 14,
    ...tokens.shadow.card
  },
  quickActionPressed: { backgroundColor: tokens.color.sunk },
  quickActionIcon: {
    alignItems: "center",
    backgroundColor: tokens.color.limeSoft,
    borderRadius: tokens.radius.iconSm,
    height: 40,
    justifyContent: "center",
    width: 40
  },
  quickActionIconDanger: { backgroundColor: tokens.color.redSoft },
  quickActionText: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 13, textAlign: "center" },
  quickActionDescription: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 11.5, textAlign: "center" },
  assistantButton: {
    alignItems: "center",
    alignSelf: "flex-end",
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    minHeight: 46,
    minWidth: 44,
    marginHorizontal: 16,
    marginVertical: 8,
    paddingHorizontal: 18,
    ...tokens.shadow.floating
  },
  assistantButtonText: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 13.5 },
  confirmModalOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: tokens.color.backdrop,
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
    backgroundColor: tokens.color.bg,
    borderRadius: tokens.radius.photo,
    padding: 22,
    gap: 12,
    zIndex: 2,
    elevation: 25
  },
  confirmModalTitle: {
    fontFamily: tokens.font.extrabold,
    fontSize: 18,
    color: tokens.color.ink
  },
  confirmModalMessage: {
    fontFamily: tokens.font.regular,
    fontSize: 14,
    color: tokens.color.muted,
    lineHeight: 20
  },
  deleteErrorBanner: {
    backgroundColor: tokens.color.redSoft,
    borderRadius: 14,
    padding: 12
  },
  deleteErrorText: {
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    color: tokens.color.redDark,
    lineHeight: 18
  },
  confirmModalActions: {
    flexDirection: "row",
    gap: 10,
    paddingTop: 4
  },
  confirmCancelBtn: {
    flex: 1,
    minHeight: 48,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    borderColor: tokens.color.line,
    backgroundColor: tokens.color.card,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 14
  },
  confirmCancelBtnText: {
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    color: tokens.color.ink
  },
  confirmDeleteBtn: {
    flex: 1,
    minHeight: 48,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.red,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 14
  },
  confirmDeleteBtnDisabled: {
    opacity: 0.65
  },
  confirmDeleteBtnText: {
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    color: tokens.color.white
  },
  emptyWrapper: {
    flex: 1,
    paddingBottom: 24
  }
});
