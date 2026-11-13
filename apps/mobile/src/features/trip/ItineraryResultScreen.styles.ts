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
  scenarioButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: "#F2F4FC",
    minHeight: 44,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#D9DDEC"
  },
  scenarioButtonText: {
    fontSize: 11,
    fontWeight: "700",
    color: tokens.color.primary
  },
  modeToggleRow: {
    flexDirection: "row",
    backgroundColor: "#F3F4F6",
    borderRadius: 10,
    padding: 3
  },
  modeTab: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingVertical: 7,
    borderRadius: 8
  },
  activeModeTab: {
    backgroundColor: "#FFFFFF",
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 2
  },
  modeTabText: {
    fontSize: 13,
    fontWeight: "600",
    color: "#4B5563"
  },
  activeModeTabText: {
    color: tokens.color.primary,
    fontWeight: "700"
  },
  scrollBody: {
    flex: 1
  },
  scrollContent: {
    paddingHorizontal: 16,
    paddingVertical: 14,
    gap: 14
  },
  inlineMapSection: {
    width: "100%"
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
    gap: 12
  },
  dayMetricItem: {
    fontSize: 12,
    color: "#687087"
  },
  slotsList: {
    gap: 8
  },
  scenarioModalOverlay: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.45)",
    justifyContent: "center",
    padding: 20
  },
  scenarioModalBackdrop: {
    ...StyleSheet.absoluteFill
  },
  scenarioModalContent: {
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    padding: 20,
    gap: 12,
    maxHeight: "80%"
  },
  scenarioModalHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center"
  },
  scenarioModalTitle: {
    fontSize: 17,
    fontWeight: "800",
    color: "#111527"
  },
  scenarioItem: {
    paddingVertical: 12,
    paddingHorizontal: 14,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    marginBottom: 8,
    gap: 2
  },
  activeScenarioItem: {
    backgroundColor: "#F2F4FC",
    borderColor: tokens.color.primary
  },
  scenarioItemLabel: {
    fontSize: 14,
    fontWeight: "700",
    color: "#111527"
  },
  activeScenarioItemLabel: {
    color: tokens.color.primary
  },
  scenarioItemDesc: {
    fontSize: 12,
    color: "#687087"
  },
  scenarioCloseButton: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 22
  },
  emptyWrapper: {
    flex: 1,
    paddingBottom: 24
  },
  emptySecondaryButton: {
    alignSelf: "center",
    minHeight: 44,
    paddingHorizontal: 20,
    paddingVertical: 10,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#D9DDEC",
    backgroundColor: "#F2F4FC",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 16
  },
  emptySecondaryButtonText: {
    fontSize: 14,
    fontWeight: "700",
    color: tokens.color.primary
  }
});
