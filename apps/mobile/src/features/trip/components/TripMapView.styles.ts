import { StyleSheet } from "react-native";
import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: {
    backgroundColor: tokens.color.surfaceAlt,
    gap: 10
  },
  inlineContainer: {
    backgroundColor: tokens.color.white,
    borderRadius: 18,
    padding: 12,
    borderWidth: 1,
    borderColor: tokens.color.border,
    shadowColor: tokens.color.textStrong,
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
    backgroundColor: tokens.color.surfaceMuted,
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
    backgroundColor: tokens.color.white,
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 1 },
    shadowOpacity: 0.08,
    shadowRadius: 2,
    elevation: 1
  },
  layerChipText: {
    fontSize: 11,
    fontWeight: "600",
    color: tokens.color.textSecondary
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
    backgroundColor: tokens.color.primarySoft,
    borderWidth: 1,
    borderColor: tokens.color.borderIndigo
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
    borderColor: tokens.color.borderSlate,
    backgroundColor: tokens.color.mapSurface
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
    borderColor: tokens.color.border,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: tokens.color.textStrong,
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.14,
    shadowRadius: 4,
    elevation: 4
  },
  expandFloatingBtn: {
    borderColor: tokens.color.borderIndigo,
    backgroundColor: tokens.color.surfaceCool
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
    backgroundColor: tokens.color.surfaceCloud,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: tokens.color.border,
    paddingHorizontal: 8,
    paddingVertical: 6
  },
  activePinChip: {
    backgroundColor: tokens.color.surfacePink,
    borderColor: tokens.color.accentStrong
  },
  errorPinChip: {
    borderColor: tokens.color.dangerBorder,
    backgroundColor: tokens.color.dangerSurface
  },
  pinCircle: {
    width: 26,
    height: 26,
    borderRadius: 13,
    backgroundColor: tokens.color.indigoText,
    alignItems: "center",
    justifyContent: "center"
  },
  selectedPinCircle: {
    backgroundColor: tokens.color.accentStrong
  },
  errorPinCircle: {
    backgroundColor: tokens.color.dangerStrong
  },
  pinNumber: {
    color: tokens.color.white,
    fontSize: 12,
    fontWeight: "800"
  },
  inlineSelectedChip: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
    backgroundColor: tokens.color.surfaceCloud,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: tokens.color.borderLight,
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
    color: tokens.color.text
  },
  inlineSelectedSub: {
    fontSize: 11,
    color: tokens.color.textSecondary
  },
  inlineChipDetailBtn: {
    minHeight: 44,
    minWidth: 44,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: 12,
    borderRadius: 10,
    backgroundColor: tokens.color.primarySoft
  },
  inlineChipDetailText: {
    fontSize: 12,
    fontWeight: "700",
    color: tokens.color.primary
  },
  selectedCard: {
    backgroundColor: tokens.color.white,
    borderRadius: 14,
    padding: 12,
    borderWidth: 1,
    borderColor: tokens.color.borderLight,
    gap: 6
  },
  selectedCardHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8
  },
  selectedOrderBadge: {
    backgroundColor: tokens.color.accentStrong,
    borderRadius: 6,
    paddingHorizontal: 7,
    paddingVertical: 2
  },
  selectedOrderText: {
    color: tokens.color.white,
    fontSize: 11,
    fontWeight: "800"
  },
  selectedTitle: {
    flex: 1,
    fontSize: 14,
    fontWeight: "800",
    color: tokens.color.textStrong
  },
  selectedCategoryBadge: {
    backgroundColor: tokens.color.primarySoft,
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
    color: tokens.color.textSecondary
  },
  unverifiedText: {
    color: tokens.color.warningStrong,
    fontWeight: "600"
  },
  detailActionBtn: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    backgroundColor: tokens.color.primarySoft,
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
    backgroundColor: tokens.color.warningSurfaceDeep,
    borderColor: tokens.color.warningBorderSoft,
    borderRadius: 10,
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8
  },
  unverifiedBannerText: {
    color: tokens.color.brownDark,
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
    backgroundColor: tokens.color.white,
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
    color: tokens.color.textStrong
  },
  layerCloseBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 22,
    backgroundColor: tokens.color.surfaceMuted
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
    borderColor: tokens.color.borderLight,
    backgroundColor: tokens.color.white
  },
  layerOptionBtnActive: {
    backgroundColor: tokens.color.primarySoft,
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
    color: tokens.color.textStrong
  },
  layerOptionTitleActive: {
    color: tokens.color.primary
  },
  layerOptionDesc: {
    fontSize: 12,
    color: tokens.color.muted
  },
  fullscreenOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: tokens.color.white,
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
    backgroundColor: tokens.color.white,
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
    color: tokens.color.textStrong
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
    backgroundColor: tokens.color.surfaceMuted,
    alignItems: "center",
    justifyContent: "center"
  },
  fullscreenCanvasFrame: {
    flex: 1,
    minHeight: 320
  }
});
