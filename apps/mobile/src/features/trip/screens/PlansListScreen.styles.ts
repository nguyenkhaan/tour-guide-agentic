import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  header: {
    alignItems: "center",
    borderBottomColor: tokens.color.border,
    borderBottomWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingBottom: tokens.spacing.md
  },
  headerTextGroup: {
    flex: 1,
    gap: 2,
    paddingRight: tokens.spacing.sm
  },
  navTitle: {
    color: tokens.color.text,
    fontSize: 22,
    fontWeight: "800"
  },
  navSubtitle: {
    color: tokens.color.muted,
    fontSize: 13
  },
  headerCreateButton: {
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md
  },
  selectionHeader: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    minHeight: 52,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: tokens.spacing.xs
  },
  selectionLeft: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  selectionRight: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.xs
  },
  selectionActionBtn: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    minWidth: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  selectionCancelText: {
    color: tokens.color.muted,
    fontSize: 14,
    fontWeight: "700"
  },
  selectionCount: {
    color: tokens.color.text,
    fontSize: 15,
    fontWeight: "800"
  },
  selectionSelectAllText: {
    color: tokens.color.primary,
    fontSize: 14,
    fontWeight: "700"
  },
  selectionDeleteBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.danger,
    borderRadius: tokens.radius.md,
    flexDirection: "row",
    gap: 4,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md
  },
  selectionDeleteBtnDisabled: {
    opacity: 0.45
  },
  selectionDeleteText: {
    color: tokens.color.white,
    fontSize: 14,
    fontWeight: "700"
  },
  content: {
    gap: tokens.spacing.md,
    paddingBottom: tokens.spacing.md
  },
  listContent: {
    padding: tokens.spacing.md,
    paddingBottom: tokens.spacing.xl
  },
  columnWrapper: {
    gap: tokens.spacing.md
  },
  listFooter: {
    alignItems: "center",
    gap: tokens.spacing.sm,
    minHeight: tokens.spacing.xl,
    paddingVertical: tokens.spacing.md
  },
  loadMoreRetry: {
    minHeight: tokens.size.touchTarget,
    justifyContent: "center"
  },
  listEnd: {
    color: tokens.color.muted,
    fontSize: 12
  },
  searchBar: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md
  },
  searchInput: {
    color: tokens.color.text,
    flex: 1,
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
  filterPillGroup: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6
  },
  filterPill: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    justifyContent: "center",
    minHeight: 36,
    paddingHorizontal: 12
  },
  filterPillSelected: {
    backgroundColor: tokens.color.primarySoft,
    borderColor: tokens.color.primary
  },
  filterPillText: {
    color: tokens.color.text,
    fontSize: 13,
    fontWeight: "600"
  },
  filterPillTextSelected: {
    color: tokens.color.primary,
    fontWeight: "700"
  },
  sortToggleBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 5,
    justifyContent: "center",
    minHeight: 36,
    paddingHorizontal: 12
  },
  sortToggleText: {
    color: tokens.color.text,
    fontSize: 13,
    fontWeight: "700"
  },
  emptyCard: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    gap: tokens.spacing.md,
    marginTop: tokens.spacing.md,
    padding: tokens.spacing.xl
  },
  emptyIconWrap: {
    alignItems: "center",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.pill,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  emptyTitle: {
    color: tokens.color.text,
    fontSize: 18,
    fontWeight: "700",
    textAlign: "center"
  },
  emptyMessage: {
    color: tokens.color.muted,
    fontSize: 14,
    lineHeight: 20,
    textAlign: "center"
  },
  list: {
    gap: tokens.spacing.sm
  },
  listTablet: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.md
  },
  card: {
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.borderSubtle,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    marginBottom: tokens.spacing.sm,
    minHeight: 88,
    overflow: "hidden"
  },
  cardSelected: {
    backgroundColor: tokens.color.surfacePink,
    borderColor: tokens.color.primary
  },
  cardMainPress: {
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  cardTablet: {
    flex: 1
  },
  cardPressed: {
    backgroundColor: tokens.color.subtle
  },
  cardTop: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.md
  },
  checkbox: {
    alignItems: "center",
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.muted,
    borderRadius: 6,
    borderWidth: 1.5,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  checkboxChecked: {
    backgroundColor: tokens.color.primary,
    borderColor: tokens.color.primary
  },
  cardTitle: {
    color: tokens.color.text,
    flex: 1,
    fontSize: 16,
    fontWeight: "700",
    lineHeight: 22,
    // Centres the first title line on the 28px rename button.
    marginTop: 3,
    minWidth: 0
  },
  cardTitleRow: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: tokens.spacing.sm,
    minWidth: 0
  },
  // Full-size touch target (web ignores hitSlop); negative margins keep it from
  // pushing the title row taller than the 28px visual circle inside it.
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
    backgroundColor: tokens.color.subtle,
    borderRadius: tokens.radius.pill,
    height: 28,
    justifyContent: "center",
    width: 28
  },
  titleIconBtnPressed: {
    backgroundColor: tokens.color.primarySoft
  },
  titleSaveBtn: {
    backgroundColor: tokens.color.primary
  },
  titleSaveBtnPressed: {
    backgroundColor: tokens.color.primaryPressed
  },
  titleEditActions: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.xs,
    minHeight: 36
  },
  titleInput: {
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.primary,
    borderRadius: tokens.radius.sm,
    borderWidth: 1,
    color: tokens.color.text,
    flex: 1,
    fontSize: 16,
    fontWeight: "700",
    minHeight: 36,
    minWidth: 0,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: tokens.spacing.xs
  },
  titleEditError: {
    color: tokens.color.danger,
    fontSize: 12,
    fontWeight: "600"
  },
  statusBadge: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: tokens.color.warningSurface,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 3
  },
  cardThumb: {
    width: 64
  },
  cardHeading: {
    flex: 1,
    gap: 6,
    minWidth: 0
  },
  statusText: {
    color: tokens.color.warningText,
    fontSize: 12,
    fontWeight: "700"
  },
  cardMetaRow: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.md
  },
  cardMetaItem: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6
  },
  cardMetaText: {
    color: tokens.color.muted,
    fontSize: 13
  },
  cardFooter: {
    alignItems: "center",
    flexWrap: "wrap",
    gap: tokens.spacing.sm,
    borderTopColor: tokens.color.borderSubtle,
    borderTopWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingTop: tokens.spacing.sm
  },
  cardBudget: {
    color: tokens.color.text,
    fontSize: 13,
    fontWeight: "600"
  },
  cardOpenHint: {
    alignItems: "center",
    flexDirection: "row",
    gap: 4
  },
  cardOpenText: {
    color: tokens.color.primary,
    fontSize: 13,
    fontWeight: "700"
  },
  deleteModalOverlay: {
    alignItems: "center",
    backgroundColor: "rgba(15, 23, 42, 0.55)",
    flex: 1,
    justifyContent: "center",
    padding: tokens.spacing.lg
  },
  deleteModalBackdrop: {
    bottom: 0,
    left: 0,
    position: "absolute",
    right: 0,
    top: 0
  },
  deleteModalCard: {
    backgroundColor: tokens.color.background,
    borderRadius: tokens.radius.xl,
    gap: tokens.spacing.md,
    maxWidth: 400,
    padding: tokens.spacing.lg,
    width: "100%"
  },
  deleteModalTitle: {
    color: tokens.color.text,
    fontSize: 17,
    fontWeight: "800"
  },
  deleteModalMessage: {
    color: tokens.color.muted,
    fontSize: 14,
    lineHeight: 20
  },
  deleteModalActions: {
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  deleteCancelBtn: {
    alignItems: "center",
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flex: 1,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  deleteCancelBtnText: {
    color: tokens.color.text,
    fontSize: 14,
    fontWeight: "700"
  },
  deleteConfirmBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.danger,
    borderRadius: tokens.radius.md,
    flex: 1,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  deleteConfirmBtnDisabled: {
    opacity: 0.6
  },
  deleteConfirmBtnText: {
    color: tokens.color.white,
    fontSize: 14,
    fontWeight: "700"
  },
  errorBanner: {
    backgroundColor: tokens.color.dangerSurface,
    borderColor: tokens.color.dangerBorder,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    padding: tokens.spacing.sm
  },
  errorText: {
    color: tokens.color.danger,
    fontSize: 13
  }
});
