import { StyleSheet } from "react-native";
import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: {
    backgroundColor: tokens.color.bg,
    gap: 10
  },
  inlineContainer: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    padding: 14,
    ...tokens.shadow.card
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
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    padding: 4,
    gap: 2
  },
  layerChip: {
    minHeight: 36,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: tokens.radius.pill,
    justifyContent: "center",
    alignItems: "center"
  },
  activeLayerChip: {
    backgroundColor: tokens.color.card,
    ...tokens.shadow.card
  },
  layerChipText: {
    fontFamily: tokens.font.semibold,
    fontSize: 11.5,
    color: tokens.color.muted
  },
  activeLayerChipText: {
    color: tokens.color.ink
  },
  layerPickerBtn: {
    minHeight: 44,
    minWidth: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.sunk
  },
  layerPickerBtnText: {
    fontFamily: tokens.font.semibold,
    fontSize: 12,
    color: tokens.color.ink
  },
  canvasFrame: {
    position: "relative",
    borderRadius: tokens.radius.lg,
    overflow: "hidden",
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
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.card,
    alignItems: "center",
    justifyContent: "center",
    ...tokens.shadow.card
  },
  expandFloatingBtn: {
    backgroundColor: tokens.color.card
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
    backgroundColor: tokens.color.card,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: tokens.color.ink,
    paddingHorizontal: 8,
    paddingVertical: 6
  },
  activePinChip: {
    backgroundColor: tokens.color.green,
    borderColor: tokens.color.green
  },
  errorPinChip: {
    borderColor: tokens.color.red,
    backgroundColor: tokens.color.redSoft
  },
  pinCircle: {
    width: 26,
    height: 26,
    borderRadius: 8,
    backgroundColor: tokens.color.ink,
    alignItems: "center",
    justifyContent: "center"
  },
  selectedPinCircle: {
    backgroundColor: tokens.color.green
  },
  errorPinCircle: {
    backgroundColor: tokens.color.red
  },
  pinNumber: {
    color: tokens.color.white,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 12
  },
  inlineSelectedChip: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
    backgroundColor: tokens.color.bg,
    borderRadius: tokens.radius.lg,
    paddingHorizontal: 14,
    paddingVertical: 10
  },
  inlineSelectedInfo: {
    flex: 1,
    gap: 2
  },
  inlineSelectedTitle: {
    fontFamily: tokens.font.bold,
    fontSize: 13,
    color: tokens.color.ink
  },
  inlineSelectedSub: {
    fontFamily: tokens.font.regular,
    fontSize: 11.5,
    color: tokens.color.muted
  },
  inlineChipDetailBtn: {
    minHeight: 44,
    minWidth: 44,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: 14,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.ink
  },
  inlineChipDetailText: {
    fontFamily: tokens.font.semibold,
    fontSize: 12,
    color: tokens.color.white
  },
  selectedCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    padding: 14,
    gap: 8,
    ...tokens.shadow.card
  },
  selectedCardHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8
  },
  selectedOrderBadge: {
    backgroundColor: tokens.color.green,
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 3
  },
  selectedOrderText: {
    color: tokens.color.white,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 11
  },
  selectedTitle: {
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: 15,
    color: tokens.color.ink
  },
  selectedCategoryBadge: {
    backgroundColor: tokens.color.greenSoft,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: tokens.radius.pill
  },
  selectedCategoryText: {
    fontFamily: tokens.font.semibold,
    fontSize: 11,
    color: tokens.color.greenDark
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
    fontFamily: tokens.font.regular,
    fontSize: 12,
    color: tokens.color.muted
  },
  unverifiedText: {
    color: tokens.color.clayDark,
    fontFamily: tokens.font.semibold
  },
  detailActionBtn: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    paddingVertical: 10,
    marginTop: 2
  },
  detailActionBtnText: {
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    color: tokens.color.ink
  },
  unverifiedBanner: {
    backgroundColor: tokens.color.claySoft,
    borderRadius: tokens.radius.alert,
    paddingHorizontal: 14,
    paddingVertical: 10
  },
  unverifiedBannerText: {
    color: tokens.color.clayDark,
    fontFamily: tokens.font.medium,
    fontSize: 12,
    lineHeight: 16
  },
  modalOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: tokens.color.backdrop,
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
    backgroundColor: tokens.color.bg,
    borderTopLeftRadius: tokens.radius.sheet,
    borderTopRightRadius: tokens.radius.sheet,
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
    fontFamily: tokens.font.extrabold,
    fontSize: 18,
    color: tokens.color.ink
  },
  layerCloseBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.card,
    ...tokens.shadow.card
  },
  layerOptionBtn: {
    minHeight: 54,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    borderColor: "transparent",
    backgroundColor: tokens.color.card
  },
  layerOptionBtnActive: {
    borderColor: tokens.color.ink
  },
  layerOptionDisabled: {
    opacity: 0.5
  },
  layerOptionTextCol: {
    flex: 1,
    gap: 2
  },
  layerOptionTitle: {
    fontFamily: tokens.font.semibold,
    fontSize: 15,
    color: tokens.color.ink
  },
  layerOptionTitleActive: {
    color: tokens.color.green
  },
  layerOptionDesc: {
    fontFamily: tokens.font.regular,
    fontSize: 12,
    color: tokens.color.muted
  },
  fullscreenOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: tokens.color.bg,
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
    backgroundColor: tokens.color.bg,
    borderRadius: tokens.radius.xl,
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
    fontFamily: tokens.font.bold,
    fontSize: 17,
    color: tokens.color.ink
  },
  fullscreenHeaderActions: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8
  },
  collapseBtn: {
    minWidth: 44,
    minHeight: 44,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.card,
    alignItems: "center",
    justifyContent: "center",
    ...tokens.shadow.card
  },
  fullscreenCanvasFrame: {
    flex: 1,
    minHeight: 320
  }
});
