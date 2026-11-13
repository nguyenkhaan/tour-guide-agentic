import { StyleSheet } from "react-native";
import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: {
    backgroundColor: "#F7F7FA",
    gap: 10
  },
  inlineContainer: {
    backgroundColor: "#FFFFFF",
    borderRadius: 18,
    padding: 12,
    borderWidth: 1,
    borderColor: "#D9DDEC",
    shadowColor: "#111527",
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.06,
    shadowRadius: 8,
    elevation: 2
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
    backgroundColor: "#EEF0F6",
    borderRadius: 10,
    padding: 3,
    gap: 2
  },
  layerChip: {
    minHeight: 36,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
    justifyContent: "center",
    alignItems: "center"
  },
  activeLayerChip: {
    backgroundColor: "#FFFFFF",
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.08,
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
  layerPickerBtn: {
    minHeight: 44,
    minWidth: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 12,
    backgroundColor: "#EEF2FF",
    borderWidth: 1,
    borderColor: "#C7D2FE"
  },
  layerPickerBtnText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  canvasFrame: {
    position: "relative",
    borderRadius: 14,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "#CBD5E1",
    backgroundColor: "#E6EFF9"
  },
  floatingControlsCol: {
    position: "absolute",
    top: 8,
    right: 8,
    gap: 6,
    zIndex: 20
  },
  mapControlBtn: {
    width: 44,
    height: 44,
    minWidth: 44,
    minHeight: 44,
    borderRadius: 12,
    backgroundColor: "rgba(255, 255, 255, 0.96)",
    borderWidth: 1,
    borderColor: "#D9DDEC",
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#111527",
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.14,
    shadowRadius: 4,
    elevation: 4
  },
  expandFloatingBtn: {
    borderColor: "#C7D2FE",
    backgroundColor: "#F5F7FF"
  },
  pinStripContainer: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingVertical: 2
  },
  pinChip: {
    minHeight: 44,
    minWidth: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#F8FAFC",
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#D9DDEC",
    paddingHorizontal: 8,
    paddingVertical: 6
  },
  activePinChip: {
    backgroundColor: "#FDF2F8",
    borderColor: "#B22459"
  },
  errorPinChip: {
    borderColor: "#FCA5A5",
    backgroundColor: "#FEF2F2"
  },
  pinCircle: {
    width: 26,
    height: 26,
    borderRadius: 13,
    backgroundColor: "#3F52B4",
    alignItems: "center",
    justifyContent: "center"
  },
  selectedPinCircle: {
    backgroundColor: "#B22459"
  },
  errorPinCircle: {
    backgroundColor: "#DC2626"
  },
  pinNumber: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "800"
  },
  inlineSelectedChip: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
    backgroundColor: "#F8FAFC",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    paddingHorizontal: 12,
    paddingVertical: 8
  },
  inlineSelectedInfo: {
    flex: 1,
    gap: 2
  },
  inlineSelectedTitle: {
    fontSize: 12,
    fontWeight: "700",
    color: "#171B30"
  },
  inlineSelectedSub: {
    fontSize: 11,
    color: "#4B5563"
  },
  inlineChipDetailBtn: {
    minHeight: 44,
    minWidth: 44,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: 12,
    borderRadius: 10,
    backgroundColor: "#EEF2FF"
  },
  inlineChipDetailText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  selectedCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 14,
    padding: 12,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    gap: 6
  },
  selectedCardHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8
  },
  selectedOrderBadge: {
    backgroundColor: "#B22459",
    borderRadius: 6,
    paddingHorizontal: 7,
    paddingVertical: 2
  },
  selectedOrderText: {
    color: "#FFFFFF",
    fontSize: 11,
    fontWeight: "800"
  },
  selectedTitle: {
    flex: 1,
    fontSize: 14,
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
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    backgroundColor: "#EEF2FF",
    borderRadius: 10,
    paddingVertical: 10,
    marginTop: 2
  },
  detailActionBtnText: {
    fontSize: 13,
    fontWeight: "700",
    color: tokens.color.primary
  },
  unverifiedBanner: {
    backgroundColor: "#FEF3C7",
    borderColor: "#FCD34D",
    borderRadius: 10,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8
  },
  unverifiedBannerText: {
    color: "#92400E",
    fontSize: 12,
    lineHeight: 16
  },
  modalOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: "rgba(17, 21, 39, 0.55)",
    justifyContent: "flex-end",
    zIndex: 9999,
    elevation: 24
  },
  modalBackdrop: {
    flex: 1,
    width: "100%"
  },
  layerSheet: {
    width: "100%",
    maxHeight: "80%",
    backgroundColor: "#FFFFFF",
    borderTopLeftRadius: 22,
    borderTopRightRadius: 22,
    paddingHorizontal: 20,
    paddingTop: 18,
    paddingBottom: 28,
    gap: 12,
    zIndex: 2,
    elevation: 25
  },
  layerSheetHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between"
  },
  layerSheetTitle: {
    fontSize: 17,
    fontWeight: "800",
    color: "#111527"
  },
  layerCloseBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 22,
    backgroundColor: "#F3F4F6"
  },
  layerOptionBtn: {
    minHeight: 54,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    backgroundColor: "#FFFFFF"
  },
  layerOptionBtnActive: {
    backgroundColor: "#EEF2FF",
    borderColor: tokens.color.primary
  },
  layerOptionDisabled: {
    opacity: 0.5
  },
  layerOptionTextCol: {
    flex: 1,
    gap: 2
  },
  layerOptionTitle: {
    fontSize: 15,
    fontWeight: "700",
    color: "#111527"
  },
  layerOptionTitleActive: {
    color: tokens.color.primary
  },
  layerOptionDesc: {
    fontSize: 12,
    color: "#687087"
  },
  fullscreenOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: "#FFFFFF",
    paddingHorizontal: 10,
    paddingVertical: 14,
    justifyContent: "center",
    zIndex: 9999,
    elevation: 24
  },
  fullscreenCard: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 12,
    gap: 10
  },
  fullscreenHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8
  },
  fullscreenTitle: {
    flex: 1,
    fontSize: 16,
    fontWeight: "800",
    color: "#111527"
  },
  fullscreenHeaderActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8
  },
  collapseBtn: {
    minWidth: 44,
    minHeight: 44,
    borderRadius: 12,
    backgroundColor: "#F3F4F6",
    alignItems: "center",
    justifyContent: "center"
  },
  fullscreenCanvasFrame: {
    flex: 1,
    minHeight: 320
  }
});
