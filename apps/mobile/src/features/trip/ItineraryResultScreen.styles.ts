import { StyleSheet } from "react-native";
import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: "#F7F7FA"
  },
  topNav: {
    backgroundColor: "#FFFFFF",
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: "#E5E7EB",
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
    backgroundColor: "#F3F4F6"
  },
  navTitles: {
    flex: 1,
    alignItems: "center"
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
  tabletDayTabsBar: {
    paddingHorizontal: 16,
    paddingTop: 10
  },
  destinationTitle: {
    fontSize: 18,
    fontWeight: "800",
    color: "#111527"
  },
  dateSubtitle: {
    fontSize: 12,
    color: "#687087",
    marginTop: 1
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
    color: "#111527"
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
    backgroundColor: "#B22459"
  },
  timelineRailLine: {
    flex: 1,
    width: 2,
    backgroundColor: "#D9DDEC",
    marginTop: 4
  },
  timelineCardWrapper: {
    flex: 1
  },
  dayOverviewCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: "#E5E7EB",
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
    color: "#111527"
  },
  dayMetricsRow: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 10
  },
  dayMetricItem: {
    fontSize: 12,
    color: "#687087"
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
    borderColor: "#FCA5A5",
    backgroundColor: "#FEF2F2",
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 16,
    paddingVertical: 12
  },
  deletePlanButtonText: {
    fontSize: 14,
    fontWeight: "700",
    color: "#DC2626"
  },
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
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    padding: 20,
    gap: 12,
    zIndex: 2,
    elevation: 25
  },
  confirmModalTitle: {
    fontSize: 17,
    fontWeight: "800",
    color: "#111527"
  },
  confirmModalMessage: {
    fontSize: 14,
    color: "#4B5563",
    lineHeight: 20
  },
  deleteErrorBanner: {
    backgroundColor: "#FEF2F2",
    borderWidth: 1,
    borderColor: "#FCA5A5",
    borderRadius: 10,
    padding: 10
  },
  deleteErrorText: {
    fontSize: 13,
    fontWeight: "600",
    color: "#DC2626",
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
    borderColor: "#D1D5DB",
    backgroundColor: "#FFFFFF",
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 12
  },
  confirmCancelBtnText: {
    fontSize: 14,
    fontWeight: "700",
    color: "#374151"
  },
  confirmDeleteBtn: {
    flex: 1,
    minHeight: 44,
    borderRadius: 12,
    backgroundColor: "#DC2626",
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
    color: "#FFFFFF"
  },
  emptyWrapper: {
    flex: 1,
    paddingBottom: 24
  }
});
