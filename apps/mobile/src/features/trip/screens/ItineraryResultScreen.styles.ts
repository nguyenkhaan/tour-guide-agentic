import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/12-ket-qua-lich-trinh.html and 13-luu-lich-trinh-3-nguoi-kiem-tra.html.
export const styles = StyleSheet.create({
  root: { backgroundColor: tokens.color.bg, flex: 1 },
  body: { flex: 1 },
  scrollBody: { flex: 1 },
  scrollContent: { paddingBottom: 28, paddingHorizontal: 20, paddingTop: 10 },
  pressed: { opacity: 0.88 },
  gapTop: { marginTop: 12 },
  // `.top`
  topNav: { alignItems: "center", flexDirection: "row", gap: 12, marginBottom: 18, marginTop: 2 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  navTitles: { flex: 1, minWidth: 0 },
  dateSubtitle: { fontSize: 10.5 },
  titlePress: { justifyContent: "center", minHeight: 44 },
  destinationTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.title, letterSpacing: -0.2 },
  titleEditRow: { alignItems: "center", flexDirection: "row", gap: 6 },
  titleIconButton: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  titleSaveButton: { backgroundColor: tokens.color.ink },
  // Day tabs with an ink underline (full-bleed hairline)
  dayTabs: { borderBottomColor: tokens.color.line, borderBottomWidth: 1, flexDirection: "row", marginBottom: 22, marginHorizontal: -20, paddingHorizontal: 20 },
  dayTab: { alignItems: "center", borderBottomColor: "transparent", borderBottomWidth: 2.5, flex: 1, gap: 2, minHeight: 48, paddingBottom: 12, paddingTop: 10 },
  dayTabActive: { borderBottomColor: tokens.color.ink },
  dayTabLabel: { fontSize: 9.5 },
  dayTabNumber: { color: tokens.color.faint, fontFamily: tokens.font.monoSemibold, fontSize: 21 },
  dayTabNumberActive: { color: tokens.color.ink },
  dayHeaderRow: { alignItems: "center", flexDirection: "row", gap: 12, justifyContent: "space-between", marginBottom: 14 },
  dayHeaderCopy: { flex: 1, minWidth: 0 },
  dayTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.heading, letterSpacing: -0.4, lineHeight: 28.8, marginTop: 4 },
  dayBadges: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 22 },
  shadowBadge: { ...tokens.shadow.card },
  draftCard: { alignItems: "center", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.listItem, flexDirection: "row", gap: 14, marginBottom: 10, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.card },
  draftIcon: { alignItems: "center", backgroundColor: "rgba(255,255,255,0.1)", borderRadius: 12, height: 38, justifyContent: "center", width: 38 },
  draftCopy: { flex: 1, minWidth: 0 },
  draftTitle: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  draftText: { color: "rgba(255,255,255,0.7)", fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 17.5, marginTop: 2 },
  // `.tl`
  timeline: { marginTop: 12, paddingLeft: 26, position: "relative" },
  timelineDash: { borderColor: tokens.color.timelineDash, borderLeftWidth: 1.5, borderStyle: "dashed", bottom: 10, left: 6, position: "absolute", top: 10 },
  tlh: { alignItems: "center", flexDirection: "row", gap: 10, marginBottom: 10, marginLeft: -26 },
  tlDot: { backgroundColor: tokens.color.bg, borderColor: tokens.color.ink, borderRadius: 7, borderWidth: 2, height: 14, width: 14 },
  tlDotOn: { backgroundColor: tokens.color.green, borderColor: tokens.color.green, shadowColor: tokens.color.greenSoft, shadowOffset: { width: 0, height: 0 }, shadowOpacity: 1, shadowRadius: 4 },
  tlLine: { backgroundColor: tokens.color.line, flex: 1, height: 1 },
  tlCheck: { alignItems: "center", borderColor: tokens.color.faint, borderRadius: 11, borderWidth: 1.5, height: 22, justifyContent: "center", width: 22 },
  tlCheckOn: { backgroundColor: tokens.color.green, borderColor: tokens.color.green },
  // Action grid (`.li` cells, two per row)
  actionGrid: { flexDirection: "row", flexWrap: "wrap", gap: 12, marginTop: 22 },
  actionCell: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, flexBasis: "47%", flexDirection: "row", flexGrow: 1, gap: 12, padding: 12, ...tokens.shadow.card },
  actionLabel: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.bold, fontSize: 13.5 },
  deletePlanButton: { alignItems: "center", alignSelf: "center", flexDirection: "row", gap: 6, marginTop: 20, minHeight: 44, paddingHorizontal: 16 },
  deletePlanButtonText: { color: tokens.color.red, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  // Inline lime "Chỉnh sửa" pill in the day header so it never overlaps scrolled cards
  editButton: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 8, minHeight: 44, paddingHorizontal: 16, ...tokens.shadow.card },
  editButtonText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  // 13 · Save
  saveHeadline: { color: tokens.color.ink, fontFamily: tokens.font.medium, fontSize: tokens.type.display, letterSpacing: -0.6, lineHeight: 35.4 },
  saveHeadlineBold: { fontFamily: tokens.font.extrabold },
  saveLead: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21.7, marginBottom: 18, marginTop: 8 },
  statGrid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  statCell: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, flexBasis: "47%", flexGrow: 1, padding: 14, ...tokens.shadow.card },
  statHead: { alignItems: "center", flexDirection: "row", gap: 8 },
  statIcon: { alignItems: "center", borderRadius: 18, height: 36, justifyContent: "center", width: 36 },
  statLabel: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small },
  statValue: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 19, letterSpacing: -0.3, marginTop: 10 },
  findings: { gap: 12, marginTop: 14 },
  ackOption: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderRadius: tokens.radius.pill, borderWidth: 1.5, flexDirection: "row", gap: 12, height: 56, marginTop: 16, paddingHorizontal: 18 },
  ackOptionOn: { borderColor: tokens.color.ink },
  ackRadio: { alignItems: "center", borderColor: tokens.color.faint, borderRadius: 11, borderWidth: 1.8, height: 22, justifyContent: "center", width: 22 },
  ackRadioOn: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  ackText: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.medium, fontSize: 13.5 },
  saveButton: { marginTop: 12 },
  confirmCancelBtn: {
    flex: 1,
    minHeight: 48,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    borderColor: tokens.color.line,
    backgroundColor: tokens.color.card,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 14
  },
  confirmCancelBtnText: {
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    color: tokens.color.ink
  },
  confirmDeleteBtn: {
    flex: 1,
    minHeight: 48,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.red,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 14
  },
  confirmDeleteBtnDisabled: {
    opacity: 0.65
  },
  confirmDeleteBtnText: {
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    color: tokens.color.white
  },
  confirmModalActions: {
    flexDirection: "row",
    gap: 10,
    paddingTop: 4
  },
  confirmModalBackdrop: {
    position: "absolute",
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    zIndex: 1
  },
  confirmModalCard: {
    width: "100%",
    maxWidth: 400,
    backgroundColor: tokens.color.bg,
    borderRadius: tokens.radius.photo,
    padding: 22,
    gap: 12,
    zIndex: 2,
    elevation: 25
  },
  confirmModalMessage: {
    fontFamily: tokens.font.regular,
    fontSize: 14,
    color: tokens.color.muted,
    lineHeight: 20
  },
  confirmModalOverlay: {
    flex: 1,
    width: "100%",
    height: "100%",
    backgroundColor: tokens.color.backdrop,
    justifyContent: "center",
    alignItems: "center",
    padding: 20,
    zIndex: 9999,
    elevation: 24
  },
  confirmModalTitle: {
    fontFamily: tokens.font.extrabold,
    fontSize: 18,
    color: tokens.color.ink
  },
  deleteErrorBanner: {
    backgroundColor: tokens.color.redSoft,
    borderRadius: 14,
    padding: 12
  },
  deleteErrorText: {
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    color: tokens.color.redDark,
    lineHeight: 18
  },
  emptyWrapper: {
    flex: 1,
    paddingBottom: 24
  },
  statePad: { paddingHorizontal: tokens.spacing.md, paddingTop: tokens.spacing.sm },
  quickActions: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  quickAction: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.listItem,
    flexGrow: 1,
    gap: tokens.spacing.xs,
    minHeight: 92,
    minWidth: "45%",
    padding: 14,
    ...tokens.shadow.card
  },
  titleEditError: {
    color: tokens.color.red,
    fontFamily: tokens.font.semibold,
    fontSize: 12,
    marginTop: 2
  },
  titleInput: {
    flex: 1,
    minWidth: 0,
    minHeight: 36,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: tokens.spacing.xs,
    borderRadius: tokens.radius.md,
    borderWidth: 1.5,
    borderColor: tokens.color.ink,
    backgroundColor: tokens.color.card,
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 18
  },
});
