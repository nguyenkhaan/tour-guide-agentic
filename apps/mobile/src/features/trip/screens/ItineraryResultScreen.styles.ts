import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/12-ket-qua-lich-trinh.html and 13-luu-lich-trinh-3-nguoi-kiem-tra.html.
export const styles = StyleSheet.create({
  root: { backgroundColor: tokens.color.bg, flex: 1 },
  skeletonWrap: { flex: 1, paddingHorizontal: tokens.spacing.lg, paddingTop: tokens.spacing.sm },
  skeletonChips: { flexDirection: "row", gap: 8 },
  body: { flex: 1 },
  scrollBody: { flex: 1 },
  scrollContent: { paddingBottom: 28, paddingHorizontal: 20, paddingTop: 10 },
  scrollContentWithDock: { paddingBottom: 112 },
  pressed: { opacity: 0.88 },
  gapTop: { marginTop: 12 },
  timelineFooterGap: { marginTop: 18 },
  // `.top`
  topNav: { alignItems: "center", flexDirection: "row", gap: 12, marginBottom: 18, marginTop: 2 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  navTitles: { flex: 1, minWidth: 0 },
  dateSubtitle: { fontSize: 10.5 },
  titlePress: { justifyContent: "center", minHeight: 44 },
  titleRowInline: { alignItems: "center", flexDirection: "row", gap: 6 },
  destinationTitle: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.extrabold, fontSize: tokens.type.title, letterSpacing: -0.3 },
  actRowScroll: { marginBottom: 14, marginHorizontal: -20 },
  actRow: { gap: 8, paddingHorizontal: 20 },
  actChip: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 6,
    minHeight: 36,
    paddingHorizontal: 14,
    paddingVertical: 6
  },
  actChipSoft: {
    backgroundColor: tokens.color.roamBlueWash,
    borderColor: "transparent"
  },
  actChipText: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13 },
  actChipTextSoft: { color: tokens.color.roamBlue },
  titleEditRow: { alignItems: "center", flexDirection: "row", gap: 6 },
  titleIconButton: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  titleSaveButton: { backgroundColor: tokens.color.ink },
  // Rounded blue/white day tiles matching `.dtabs` in 04-itinerary.html
  dayTabs: { flexDirection: "row", gap: 8, marginBottom: 20 },
  dayTab: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    flex: 1,
    gap: 2,
    height: 60,
    justifyContent: "center"
  },
  dayTabActive: {
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.roamBlue,
    ...tokens.shadow.cta
  },
  dayTabMap: {
    backgroundColor: tokens.color.roamBlueWash,
    borderColor: "transparent"
  },
  dayTabLabel: { fontSize: 10.5 },
  dayTabNumber: { color: tokens.color.inkSoft, fontFamily: tokens.font.extrabold, fontSize: 20, lineHeight: 24 },
  dayTabNumberActive: { color: tokens.color.white },
  dayHeaderRow: { alignItems: "center", flexDirection: "row", gap: 12, justifyContent: "space-between", marginBottom: 12 },
  dayHeaderCopy: { flex: 1, minWidth: 0 },
  dayTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.headline, letterSpacing: -0.4, lineHeight: 30, marginTop: 4 },
  dayBadges: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 20 },
  shadowBadge: { ...tokens.shadow.card },
  draftCard: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    marginBottom: 12,
    paddingHorizontal: 14,
    paddingVertical: 14
  },
  draftIcon: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueTint,
    borderRadius: tokens.radius.sm,
    height: 40,
    justifyContent: "center",
    width: 40
  },
  draftCopy: { flex: 1, minWidth: 0 },
  draftTitle: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: tokens.type.supporting },
  draftText: { color: tokens.color.inkSoft, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 19, marginTop: 2 },
  // `.tline`
  timeline: { marginTop: 12, paddingLeft: 26, position: "relative" },
  timelineDash: { borderColor: tokens.color.mistTrack, borderLeftWidth: 2, borderStyle: "dashed", bottom: 10, left: 6, position: "absolute", top: 10 },
  tlh: { alignItems: "center", flexDirection: "row", gap: 10, marginBottom: 10, marginLeft: -26 },
  tlDot: { backgroundColor: tokens.color.card, borderColor: tokens.color.slateFaint, borderRadius: 7, borderWidth: 3, height: 14, width: 14 },
  tlDotOn: { backgroundColor: tokens.color.verifiedGreen, borderColor: tokens.color.verifiedWash, borderWidth: 3 },
  tlDotNow: { backgroundColor: tokens.color.roamBlue, borderColor: tokens.color.roamBlueTint, borderWidth: 3 },
  tlLine: { backgroundColor: tokens.color.mistTrack, flex: 1, height: 1 },
  tlCheck: { alignItems: "center", borderColor: tokens.color.slateFaint, borderRadius: 11, borderWidth: 1.8, height: 22, justifyContent: "center", width: 22 },
  tlCheckOn: { backgroundColor: tokens.color.verifiedGreen, borderColor: tokens.color.verifiedGreen },
  draftDock: {
    backgroundColor: tokens.color.skyGround,
    borderTopColor: tokens.color.mist,
    borderTopWidth: 1,
    paddingBottom: 10,
    paddingHorizontal: 20,
    paddingTop: 10
  },
  // Action grid
  actionGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 22 },
  actionCell: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.skyGround, borderRadius: tokens.radius.lg, borderWidth: 1, flexBasis: "47%", flexDirection: "row", flexGrow: 1, gap: 12, padding: 12, ...tokens.shadow.card },
  actionLabel: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.bold, fontSize: 13.5 },
  deletePlanButton: { alignItems: "center", alignSelf: "center", flexDirection: "row", gap: 6, marginTop: 20, minHeight: 48, paddingHorizontal: 16 },
  deletePlanButtonText: { color: tokens.color.alertRed, fontFamily: tokens.font.bold, fontSize: 14 },
  // Ink pill matching `.edit-fab` in ITI-02
  editButton: { alignItems: "center", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 8, minHeight: 44, paddingHorizontal: 18, ...tokens.shadow.hero },
  editButtonText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 14 },
  // ITI-01b Save modal
  saveHeadline: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.display, letterSpacing: -0.75, lineHeight: 38 },
  saveHeadlineSub: { color: tokens.color.slate, fontFamily: tokens.font.medium },
  saveLead: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 20, marginBottom: 18, marginTop: 8 },
  saveDock: {
    backgroundColor: tokens.color.skyGround,
    borderTopColor: tokens.color.mist,
    borderTopWidth: 1,
    gap: 8,
    paddingBottom: 14,
    paddingHorizontal: 20,
    paddingTop: 12
  },
  saveSecondaryBtn: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: 42
  },
  saveSecondaryBtnText: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: 14.5
  },
  statGrid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  statCell: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, flexBasis: "47%", flexGrow: 1, padding: 14, ...tokens.shadow.card },
  statHead: { alignItems: "center", flexDirection: "row", gap: 8 },
  statIcon: { alignItems: "center", borderRadius: tokens.radius.sm, height: 36, justifyContent: "center", width: 36 },
  statLabel: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: tokens.type.caption },
  statValue: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: 20, lineHeight: 24, marginTop: 10 },
  findings: { gap: 12, marginTop: 14 },
  ackOption: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.mist, borderRadius: tokens.radius.xl, borderWidth: 1, flexDirection: "row", gap: 12, minHeight: 56, marginTop: 16, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.card },
  ackOptionOn: { borderColor: tokens.color.roamBlue, borderWidth: 1.5 },
  ackRadio: { alignItems: "center", borderColor: tokens.color.slateFaint, borderRadius: 12, borderWidth: 2, height: 24, justifyContent: "center", width: 24 },
  ackRadioOn: { backgroundColor: tokens.color.roamBlue, borderColor: tokens.color.roamBlue },
  ackText: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.semibold, fontSize: 14.5 },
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
