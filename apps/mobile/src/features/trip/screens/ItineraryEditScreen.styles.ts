import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Matches ITI-05 and ITI-06 in docs/design/ui-redesign/04-itinerary.html.
export const styles = StyleSheet.create({
  modeSwitch: { marginBottom: tokens.spacing.md },
  block: { gap: 10, marginBottom: 20 },
  chipsRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 10 },
  sectionGap: { marginTop: 24 },
  slotPickerList: { gap: 10 },
  slotPickerItem: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    flexDirection: "row",
    gap: 14,
    paddingHorizontal: 16,
    paddingVertical: 12,
    ...tokens.shadow.card
  },
  slotPickerItemSelected: {
    borderColor: tokens.color.roamBlue,
    borderWidth: 2
  },
  slotPickerCopy: { flex: 1, minWidth: 0 },
  slotPickerTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  slotPickerMeta: { fontSize: 11, marginTop: 2 },
  // `.loc-pick`
  stopInfoCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 12,
    marginTop: 10,
    padding: 10
  },
  stopThumb: { borderRadius: tokens.radius.md, height: 56, width: 56 },
  stopIconFallback: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.md,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  stopInfoBody: { flex: 1, minWidth: 0 },
  stopInfoName: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  stopInfoChangeHint: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: tokens.type.caption, marginTop: 2 },
  // `.tm`
  timeRow: { flexDirection: "row", gap: 10, marginTop: 10 },
  timeCard: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flex: 1,
    padding: 14
  },
  timeInput: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 16, marginTop: 4, padding: 0 },
  noteInput: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    color: tokens.color.ink,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.body,
    lineHeight: 22,
    marginTop: 10,
    minHeight: 96,
    paddingHorizontal: 16,
    paddingTop: 14,
    textAlignVertical: "top"
  },
  counter: { marginTop: 6, textAlign: "right" },
  quickLabel: { marginTop: 18 },
  findingsCard: {
    backgroundColor: tokens.color.cautionWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    marginTop: 18,
    paddingHorizontal: 14,
    paddingVertical: 14
  },
  findingsCopy: { flex: 1 },
  findingsTitle: { color: tokens.color.cautionAmber, fontFamily: tokens.font.bold, fontSize: 13.5, marginBottom: 2 },
  finding: { color: tokens.color.inkSoft, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 19 },
  actionRow: { flexDirection: "row", gap: 10, marginTop: 20 },
  cancelButton: { flex: 1 },
  saveButton: { flex: 1.6 },
  removeButton: { alignItems: "center", alignSelf: "center", flexDirection: "row", gap: 6, marginTop: 14, minHeight: tokens.size.touchTarget, paddingHorizontal: 16 },
  removeButtonText: { color: tokens.color.alertRed, fontFamily: tokens.font.bold, fontSize: 13.5 },
  disabledNotice: { backgroundColor: tokens.color.cautionWash, borderRadius: tokens.radius.lg, marginBottom: 16, paddingHorizontal: 14, paddingVertical: 14 },
  disabledNoticeText: { color: tokens.color.inkSoft, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 19 },
  emptyText: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13.5 },
  errorText: { color: tokens.color.alertRed, fontFamily: tokens.font.semibold, fontSize: 13, lineHeight: 18, marginTop: 14 },
  secHeaderRow: { alignItems: "center", flexDirection: "row", gap: 6 },
  timeCardInvalid: { borderColor: tokens.color.alertRed, borderWidth: 1.5 },
  timeErrorText: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5,
    lineHeight: 18,
    marginTop: 8
  },
  // Replan `.sec` & `.banner.info`
  aiOptimizeBanner: {
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    marginBottom: 16,
    paddingHorizontal: 14,
    paddingVertical: 14
  },
  aiOptimizeBannerTextCol: { flex: 1, gap: 2 },
  aiOptimizeTitle: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 13.5 },
  aiOptimizeDesc: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 19 },
  sectionCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.sheet,
    gap: 10,
    marginBottom: 14,
    padding: tokens.spacing.ml,
    ...tokens.shadow.card
  },
  sectionLabel: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.8,
    textTransform: "uppercase"
  },
  preferenceHelper: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: tokens.type.caption, lineHeight: 17 },
  modeRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 }
});
