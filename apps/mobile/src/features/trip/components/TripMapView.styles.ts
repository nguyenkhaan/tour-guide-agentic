import { StyleSheet } from "react-native";
import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: {
    backgroundColor: "#F7F7FA",
    gap: 12
  },
  controlsRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexWrap: "wrap",
    gap: 8
  },
  layerToggleRow: {
    flexDirection: "row",
    backgroundColor: "#E5E7EB",
    borderRadius: 8,
    padding: 2
  },
  layerChip: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6
  },
  activeLayerChip: {
    backgroundColor: "#FFFFFF",
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.1,
    shadowRadius: 2,
    elevation: 1
  },
  layerChipText: {
    fontSize: 11,
    fontWeight: "600",
    color: "#4B5563"
  },
  activeLayerChipText: {
    color: tokens.color.primary,
    fontWeight: "700"
  },
  mapCanvas: {
    height: 380,
    backgroundColor: "#E6EFF9",
    borderRadius: 16,
    position: "relative",
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "#CBD5E1"
  },
  satelliteCanvas: {
    backgroundColor: "#1E293B"
  },
  trafficCanvas: {
    backgroundColor: "#FEF3C7"
  },
  gridOverlay: {
    ...StyleSheet.absoluteFill,
    opacity: 0.15
  },
  segmentLine: {
    position: "absolute",
    height: 3,
    backgroundColor: "#3F52B4",
    borderRadius: 2
  },
  segmentUnverified: {
    backgroundColor: "#D97706"
  },
  segmentBadge: {
    position: "absolute",
    backgroundColor: "rgba(255, 255, 255, 0.92)",
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#D1D5DB"
  },
  segmentBadgeText: {
    fontSize: 9,
    fontWeight: "700",
    color: "#374151"
  },
  pinContainer: {
    position: "absolute",
    width: 32,
    height: 32,
    marginLeft: -16,
    marginTop: -16,
    alignItems: "center",
    justifyContent: "center",
    zIndex: 10
  },
  pinCircle: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: "#3F52B4",
    borderWidth: 2,
    borderColor: "#FFFFFF",
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.25,
    shadowRadius: 3,
    elevation: 4
  },
  selectedPinCircle: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: "#B22459",
    borderColor: "#FFFFFF",
    borderWidth: 3,
    elevation: 6
  },
  errorPinCircle: {
    backgroundColor: "#DC2626"
  },
  pinNumber: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "800"
  },
  selectedCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: "#D1D3DB",
    gap: 8,
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.08,
    shadowRadius: 6,
    elevation: 3
  },
  selectedCardHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8
  },
  selectedOrderBadge: {
    backgroundColor: "#3F52B4",
    borderRadius: 6,
    paddingHorizontal: 6,
    paddingVertical: 2
  },
  selectedOrderText: {
    color: "#FFFFFF",
    fontSize: 11,
    fontWeight: "800"
  },
  selectedTitle: {
    flex: 1,
    fontSize: 15,
    fontWeight: "800",
    color: "#111527"
  },
  selectedCategoryBadge: {
    backgroundColor: "#F2F4FC",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6
  },
  selectedCategoryText: {
    fontSize: 11,
    fontWeight: "700",
    color: tokens.color.primary
  },
  selectedMetaRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    flexWrap: "wrap"
  },
  selectedMetaItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4
  },
  selectedMetaText: {
    fontSize: 12,
    color: "#4B5563"
  },
  unverifiedText: {
    color: "#D97706",
    fontWeight: "600"
  },
  detailActionBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
    backgroundColor: "#EEF2FF",
    borderRadius: 8,
    paddingVertical: 8,
    marginTop: 4
  },
  detailActionBtnText: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.primary
  },
  unverifiedBanner: {
    backgroundColor: "#FEF3C7",
    borderColor: "#FCD34D",
    borderRadius: 8,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8
  },
  unverifiedBannerText: {
    color: "#92400E",
    fontSize: 12,
    lineHeight: 16
  },
  attributionFooter: {
    alignItems: "center",
    paddingVertical: 4
  },
  attributionText: {
    fontSize: 10,
    color: "#9C9FAF",
    textAlign: "center"
  }
});
