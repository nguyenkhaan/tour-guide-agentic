import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  header: {
    alignItems: "center",
    borderBottomColor: tokens.color.border,
    borderBottomWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.md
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
  content: {
    flex: 1,
    gap: tokens.spacing.md,
    padding: tokens.spacing.md
  },
  toolbar: {
    gap: tokens.spacing.xs
  },
  toolbarRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.xs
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
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    minHeight: 88,
    overflow: "hidden"
  },
  cardMainPress: {
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  cardTablet: {
    flexBasis: "48%",
    flexGrow: 1
  },
  cardPressed: {
    backgroundColor: tokens.color.subtle
  },
  cardTop: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: tokens.spacing.sm,
    justifyContent: "space-between"
  },
  cardTitle: {
    color: tokens.color.text,
    flex: 1,
    fontSize: 16,
    fontWeight: "700"
  },
  statusBadge: {
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4
  },
  statusBadgePlanned: {
    backgroundColor: "#E8F7EF"
  },
  statusText: {
    color: tokens.color.primary,
    fontSize: 12,
    fontWeight: "700"
  },
  statusTextPlanned: {
    color: tokens.color.success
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
    borderTopColor: tokens.color.border,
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
  cardActionsBar: {
    alignItems: "flex-end",
    borderTopColor: tokens.color.border,
    borderTopWidth: 1,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.xs
  },
  cardDeleteBtn: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    minWidth: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.sm
  },
  cardDeleteBtnText: {
    color: tokens.color.danger,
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
    opacity: 0.65
  },
  deleteConfirmBtnText: {
    color: tokens.color.white,
    fontSize: 14,
    fontWeight: "700"
  },
  modalBackdrop: {
    backgroundColor: "rgba(15, 23, 42, 0.45)",
    flex: 1,
    justifyContent: "flex-end"
  },
  modalBackdropTablet: {
    alignItems: "center",
    justifyContent: "center",
    padding: tokens.spacing.lg
  },
  modalSheet: {
    backgroundColor: tokens.color.background,
    borderTopLeftRadius: tokens.radius.xl,
    borderTopRightRadius: tokens.radius.xl,
    maxHeight: "92%",
    width: "100%"
  },
  modalSheetTablet: {
    borderRadius: tokens.radius.xl,
    maxHeight: "88%",
    maxWidth: 620
  },
  modalHeader: {
    alignItems: "center",
    borderBottomColor: tokens.color.border,
    borderBottomWidth: 1,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.md
  },
  modalTitle: {
    color: tokens.color.text,
    fontSize: 18,
    fontWeight: "800"
  },
  modalCloseBtn: {
    alignItems: "center",
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  modalScrollContent: {
    gap: tokens.spacing.md,
    padding: tokens.spacing.md
  },
  sectionLabel: {
    color: tokens.color.text,
    fontSize: 15,
    fontWeight: "700"
  },
  sectionHint: {
    color: tokens.color.muted,
    fontSize: 13,
    lineHeight: 18
  },
  destGrid: {
    gap: tokens.spacing.sm
  },
  destCard: {
    alignItems: "center",
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    justifyContent: "space-between",
    minHeight: tokens.size.touchTarget,
    padding: tokens.spacing.md
  },
  destCardSelected: {
    backgroundColor: tokens.color.primarySoft,
    borderColor: tokens.color.primary,
    borderWidth: 1.5
  },
  destInfo: {
    flex: 1,
    gap: 2
  },
  destName: {
    color: tokens.color.text,
    fontSize: 15,
    fontWeight: "700"
  },
  destSub: {
    color: tokens.color.muted,
    fontSize: 12
  },
  profileSection: {
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    gap: tokens.spacing.md,
    padding: tokens.spacing.md
  },
  fieldLabel: {
    color: tokens.color.text,
    fontSize: 13,
    fontWeight: "700"
  },
  chips: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.sm
  },
  switchRow: {
    alignItems: "center",
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.md,
    justifyContent: "space-between",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm
  },
  switchTextWrap: {
    flex: 1,
    gap: 2
  },
  switchTitle: {
    color: tokens.color.text,
    fontSize: 14,
    fontWeight: "700"
  },
  switchSubtitle: {
    color: tokens.color.muted,
    fontSize: 12,
    lineHeight: 16
  },
  switchTrack: {
    backgroundColor: tokens.color.border,
    borderRadius: tokens.radius.pill,
    height: 28,
    justifyContent: "center",
    paddingHorizontal: 3,
    width: 50
  },
  switchTrackActive: {
    backgroundColor: tokens.color.primary
  },
  switchThumb: {
    backgroundColor: tokens.color.white,
    borderRadius: tokens.radius.pill,
    height: 22,
    width: 22
  },
  switchThumbActive: {
    alignSelf: "flex-end"
  },
  errorBanner: {
    backgroundColor: "#FEF3F2",
    borderColor: "#FECDCA",
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    padding: tokens.spacing.sm
  },
  errorText: {
    color: tokens.color.danger,
    fontSize: 13,
    fontWeight: "600",
    lineHeight: 18
  },
  modalFooter: {
    borderTopColor: tokens.color.border,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  modalFooterBtn: {
    flex: 1
  }
});
