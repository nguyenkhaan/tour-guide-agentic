import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Matches PLAN-01 and PLAN-02 in docs/design/ui-redesign/03-plan.html.
export const styles = StyleSheet.create({
  content: { paddingBottom: 6 },
  listContent: { paddingBottom: 100, paddingHorizontal: tokens.spacing.lg, paddingTop: 10 },
  header: { alignItems: "flex-start", flexDirection: "row", justifyContent: "space-between", marginBottom: 14, marginTop: 8 },
  headerTextCol: { flex: 1, gap: 2 },
  navTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.display, letterSpacing: -0.75, lineHeight: 38 },
  headerSub: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13.5 },
  sortButton: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  fab: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlue,
    borderRadius: 28,
    bottom: 16,
    height: 56,
    justifyContent: "center",
    position: "absolute",
    right: 20,
    width: 56,
    ...tokens.shadow.cta
  },
  filterScroll: { marginBottom: 4, marginHorizontal: -tokens.spacing.lg },
  filterRow: { gap: 8, paddingHorizontal: tokens.spacing.lg },
  emptyState: { alignItems: "center", paddingHorizontal: 6, paddingTop: 48 },
  emptyIconWrap: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.md,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  emptyTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, marginTop: 16, textAlign: "center" },
  emptyMessage: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 20, marginBottom: 22, marginTop: 8, textAlign: "center" },
  selectionHeader: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    minHeight: 56,
    paddingHorizontal: 12,
    paddingVertical: 8,
    ...tokens.shadow.card
  },
  selectionLeft: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  selectionRight: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs },
  selectionActionBtn: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    minWidth: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  selectionCancelText: { color: tokens.color.slateMuted, fontFamily: tokens.font.semibold, fontSize: tokens.type.supporting },
  selectionCount: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 16 },
  selectionSelectAllText: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: tokens.type.supporting },
  selectionDeleteBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.alertRed,
    borderRadius: tokens.radius.md,
    flexDirection: "row",
    gap: 6,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md
  },
  selectionDeleteBtnDisabled: { opacity: 0.45 },
  selectionDeleteText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: tokens.type.supporting },
  columnWrapper: { gap: 14 },
  listFooter: {
    alignItems: "center",
    gap: tokens.spacing.sm,
    minHeight: tokens.spacing.xl,
    paddingVertical: tokens.spacing.md
  },
  loadMoreRetry: { minHeight: tokens.size.touchTarget, justifyContent: "center" },
  listEnd: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12 },
  emptyCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: tokens.spacing.md,
    marginTop: tokens.spacing.md,
    padding: tokens.spacing.lg,
    ...tokens.shadow.card
  },
  deleteModalOverlay: {
    alignItems: "center",
    backgroundColor: tokens.color.backdrop,
    flex: 1,
    justifyContent: "flex-end",
    padding: 0
  },
  deleteModalBackdrop: { bottom: 0, left: 0, position: "absolute", right: 0, top: 0 },
  deleteModalCard: {
    backgroundColor: tokens.color.card,
    borderTopLeftRadius: tokens.radius.sheet,
    borderTopRightRadius: tokens.radius.sheet,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.lg,
    paddingBottom: 32,
    paddingTop: 12,
    width: "100%",
    ...tokens.shadow.nav
  },
  sheetGrabber: {
    alignSelf: "center",
    backgroundColor: tokens.color.mistTrack,
    borderRadius: 2,
    height: 4,
    marginBottom: 10,
    width: 40
  },
  sheetIconTile: {
    alignItems: "center",
    backgroundColor: tokens.color.alertWash,
    borderRadius: tokens.radius.lg,
    height: 52,
    justifyContent: "center",
    marginBottom: 4,
    width: 52
  },
  deleteModalTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.title },
  deleteModalMessage: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: tokens.type.supporting, lineHeight: 21, marginBottom: 8 },
  deleteModalActions: { gap: 10 },
  deleteCancelBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    justifyContent: "center",
    minHeight: 52,
    paddingHorizontal: tokens.spacing.sm
  },
  deleteCancelBtnText: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.button },
  deleteConfirmBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.alertRed,
    borderRadius: tokens.radius.pill,
    justifyContent: "center",
    minHeight: 52,
    paddingHorizontal: tokens.spacing.sm
  },
  deleteConfirmBtnDisabled: { opacity: 0.6 },
  deleteConfirmBtnText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: tokens.type.button },
  errorBanner: { backgroundColor: tokens.color.alertWash, borderRadius: tokens.radius.lg, padding: 14 },
  errorText: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: tokens.type.meta },
  loadMoreRetryText: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: 14 }
});
