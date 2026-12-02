import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  header: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    paddingBottom: 14
  },
  headerTextGroup: {
    flex: 1,
    gap: 2,
    paddingRight: tokens.spacing.sm
  },
  navTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: 30,
    letterSpacing: -0.6
  },
  navSubtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.meta
  },
  headerCreateButton: {
    minHeight: 44,
    paddingHorizontal: 16
  },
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
  content: { gap: 14, paddingBottom: 14 },
  listContent: { padding: 18, paddingBottom: 32 },
  columnWrapper: { gap: 14 },
  listFooter: {
    alignItems: "center",
    gap: tokens.spacing.sm,
    minHeight: tokens.spacing.xl,
    paddingVertical: tokens.spacing.md
  },
  loadMoreRetry: { minHeight: tokens.size.touchTarget, justifyContent: "center" },
  listEnd: { color: tokens.color.muted, fontFamily: tokens.font.monoMedium, fontSize: 11 },
  searchBar: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.input,
    flexDirection: "row",
    gap: 10,
    minHeight: 52,
    paddingHorizontal: 16,
    ...tokens.shadow.card
  },
  searchInput: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: 15,
    minWidth: 0,
    paddingVertical: tokens.spacing.sm
  },
  compactBar: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.xs,
    justifyContent: "space-between"
  },
  filterPillGroup: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  filterPill: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    justifyContent: "center",
    minHeight: 40,
    paddingHorizontal: 14
  },
  filterPillSelected: {
    backgroundColor: tokens.color.ink,
    borderColor: tokens.color.ink
  },
  filterPillText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13 },
  filterPillTextSelected: { color: tokens.color.white },
  sortToggleBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    flexDirection: "row",
    gap: 5,
    justifyContent: "center",
    minHeight: 40,
    paddingHorizontal: 12
  },
  sortToggleText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 12.5 },
  emptyCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: tokens.spacing.md,
    marginTop: tokens.spacing.md,
    padding: tokens.spacing.xl,
    ...tokens.shadow.card
  },
  emptyIconWrap: {
    alignItems: "center",
    backgroundColor: tokens.color.greenSoft,
    borderRadius: tokens.radius.pill,
    height: 96,
    justifyContent: "center",
    width: 96
  },
  emptyTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: 20, textAlign: "center" },
  emptyMessage: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.supporting, lineHeight: 20, textAlign: "center" },
  list: { gap: 12 },
  listTablet: { flexDirection: "row", flexWrap: "wrap", gap: 14 },
  card: {
    backgroundColor: tokens.color.card,
    borderLeftColor: tokens.color.green,
    borderLeftWidth: 4,
    borderRadius: tokens.radius.xl,
    marginBottom: 12,
    minHeight: 92,
    overflow: "hidden",
    ...tokens.shadow.card
  },
  cardSelected: {
    backgroundColor: tokens.color.greenSoft,
    borderColor: tokens.color.ink,
    borderWidth: 1.5
  },
  cardMainPress: { gap: 10, padding: 16 },
  cardTablet: { flex: 1 },
  cardPressed: { backgroundColor: tokens.color.sunk },
  cardTop: { alignItems: "center", flexDirection: "row", gap: 12 },
  checkbox: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.faint,
    borderRadius: 7,
    borderWidth: 1.5,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  checkboxChecked: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  cardTitle: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: 17,
    lineHeight: 22,
    marginTop: 3,
    minWidth: 0
  },
  cardTitleRow: { alignItems: "flex-start", flexDirection: "row", gap: tokens.spacing.sm, minWidth: 0 },
  titleIconHit: {
    alignItems: "center",
    justifyContent: "center",
    height: tokens.size.touchTarget,
    width: tokens.size.touchTarget,
    marginVertical: -10,
    marginHorizontal: -10
  },
  titleIconBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    height: 28,
    justifyContent: "center",
    width: 28
  },
  titleIconBtnPressed: { backgroundColor: tokens.color.greenSoft },
  titleSaveBtn: { backgroundColor: tokens.color.green },
  titleSaveBtnPressed: { backgroundColor: tokens.color.greenDark },
  titleEditActions: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, minHeight: 36 },
  titleInput: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.ink,
    borderRadius: tokens.radius.md,
    borderWidth: 1.5,
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.body,
    minHeight: 44,
    minWidth: 0,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: tokens.spacing.xs
  },
  titleEditError: { color: tokens.color.red, fontFamily: tokens.font.semibold, fontSize: tokens.type.caption },
  statusBadge: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 4
  },
  cardThumb: { borderRadius: tokens.radius.icon, overflow: "hidden", width: 54 },
  cardHeading: { flex: 1, gap: 6, minWidth: 0 },
  statusText: { color: tokens.color.muted, fontFamily: tokens.font.semibold, fontSize: 11.5 },
  cardMetaRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", columnGap: 12, rowGap: 4 },
  cardMetaItem: { alignItems: "center", flexDirection: "row", gap: 5 },
  cardMetaText: { color: tokens.color.muted, fontFamily: tokens.font.monoMedium, fontSize: 11.5 },
  cardFooter: {
    alignItems: "center",
    flexWrap: "wrap",
    gap: tokens.spacing.sm,
    borderTopColor: tokens.color.line,
    borderTopWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingTop: 10
  },
  cardBudget: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13 },
  cardOpenHint: { alignItems: "center", flexDirection: "row", gap: 4 },
  cardOpenText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 13 },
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
  errorText: { color: tokens.color.redDark, fontFamily: tokens.font.medium, fontSize: tokens.type.meta }
});
