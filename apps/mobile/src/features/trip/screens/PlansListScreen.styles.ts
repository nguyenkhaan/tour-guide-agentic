import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/16-danh-sach-ke-hoach.html (and 34-trong for the empty list).
export const styles = StyleSheet.create({
  content: { paddingBottom: 6 },
  listContent: { gap: 16, paddingBottom: 28, paddingHorizontal: 20, paddingTop: 10 },
  header: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginBottom: 18, marginTop: 10 },
  navTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: 34, letterSpacing: -0.8 },
  headerCreateButton: { alignItems: "center", backgroundColor: tokens.color.green, borderRadius: 14, height: 46, justifyContent: "center", width: 46 },
  filterScroll: { marginBottom: 2, marginHorizontal: -20 },
  filterRow: { gap: 8, paddingHorizontal: 20 },
  emptyState: { alignItems: "center", paddingHorizontal: 6, paddingTop: 60 },
  emptyIconWrap: { alignItems: "center", backgroundColor: tokens.color.greenSoft, borderRadius: 75, height: 150, justifyContent: "center", width: 150 },
  emptyTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.heading, letterSpacing: -0.4, marginTop: 26, textAlign: "center" },
  emptyMessage: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21.7, marginBottom: 26, marginTop: 8, textAlign: "center" },
  selectionHeader: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    minHeight: 54,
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
  selectionCancelText: { color: tokens.color.muted, fontFamily: tokens.font.semibold, fontSize: tokens.type.supporting },
  selectionCount: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 15 },
  selectionSelectAllText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: tokens.type.supporting },
  selectionDeleteBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.red,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 5,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md
  },
  selectionDeleteBtnDisabled: { opacity: 0.45 },
  selectionDeleteText: { color: tokens.color.white, fontFamily: tokens.font.semibold, fontSize: tokens.type.supporting },
  columnWrapper: { gap: 14 },
  listFooter: {
    alignItems: "center",
    gap: tokens.spacing.sm,
    minHeight: tokens.spacing.xl,
    paddingVertical: tokens.spacing.md
  },
  loadMoreRetry: { minHeight: tokens.size.touchTarget, justifyContent: "center" },
  listEnd: { color: tokens.color.muted, fontFamily: tokens.font.monoMedium, fontSize: 11 },
  emptyCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: tokens.spacing.md,
    marginTop: tokens.spacing.md,
    padding: tokens.spacing.xl,
    ...tokens.shadow.card
  },
  deleteModalOverlay: {
    alignItems: "center",
    backgroundColor: tokens.color.backdrop,
    flex: 1,
    justifyContent: "center",
    padding: tokens.spacing.lg
  },
  deleteModalBackdrop: { bottom: 0, left: 0, position: "absolute", right: 0, top: 0 },
  deleteModalCard: {
    backgroundColor: tokens.color.bg,
    borderRadius: tokens.radius.photo,
    gap: tokens.spacing.md,
    maxWidth: 400,
    padding: 22,
    width: "100%"
  },
  deleteModalTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: 18 },
  deleteModalMessage: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.supporting, lineHeight: 20 },
  deleteModalActions: { flexDirection: "row", gap: tokens.spacing.sm },
  deleteCancelBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    flex: 1,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  deleteCancelBtnText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: tokens.type.supporting },
  deleteConfirmBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.red,
    borderRadius: tokens.radius.pill,
    flex: 1,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  deleteConfirmBtnDisabled: { opacity: 0.6 },
  deleteConfirmBtnText: { color: tokens.color.white, fontFamily: tokens.font.semibold, fontSize: tokens.type.supporting },
  errorBanner: { backgroundColor: tokens.color.redSoft, borderRadius: tokens.radius.alert, padding: 14 },
  errorText: { color: tokens.color.redDark, fontFamily: tokens.font.medium, fontSize: tokens.type.meta },
  loadMoreRetryText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 13 },
});
