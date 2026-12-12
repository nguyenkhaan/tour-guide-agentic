import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Matches INC-01..INC-04 in docs/design/ui-redesign/05-on-trip.html.
export const styles = StyleSheet.create({
  container: { gap: 14, paddingBottom: tokens.spacing.xl },
  steps: { alignItems: "center", flexDirection: "row", gap: 12, marginBottom: 4 },
  backButton: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  progress: { flex: 1 },
  lead: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    marginBottom: -8
  },
  headline: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.display,
    letterSpacing: -0.75,
    lineHeight: 38
  },
  headlineBold: { fontFamily: tokens.font.extrabold },
  // 2-col `.inc-type` grid (INC-01)
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  typeTile: {
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.xl,
    borderWidth: 1.5,
    flexBasis: "47%",
    flexGrow: 1,
    gap: 8,
    minWidth: 140,
    padding: 16,
    ...tokens.shadow.card
  },
  typeTileFull: {
    alignItems: "center",
    flexBasis: "100%",
    flexDirection: "row",
    gap: 12
  },
  typeTileActive: {
    backgroundColor: tokens.color.lagoonWash,
    borderColor: tokens.color.lagoon
  },
  typeIcon: {
    alignItems: "center",
    borderRadius: 14,
    height: 42,
    justifyContent: "center",
    width: 42
  },
  typeCopy: { flex: 1, gap: 2 },
  typeLabel: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 15 },
  typeLabelActive: { color: tokens.color.lagoonInk },
  typeCaption: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: 12.5, lineHeight: 17 },
  typeCaptionActive: { color: tokens.color.lagoonInk },
  // Day chips (INC-02)
  dayChipsRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  dayChip: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 6,
    minHeight: 38,
    paddingHorizontal: 14,
    paddingVertical: 6
  },
  dayChipOn: {
    backgroundColor: tokens.color.lagoonWash,
    borderColor: tokens.color.lagoon
  },
  dayChipText: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  dayChipTextOn: { color: tokens.color.lagoonInk, fontFamily: tokens.font.bold },
  dayGroup: { gap: 8 },
  // `.opt` rows for affected stops (INC-02)
  slotOption: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.lg,
    borderWidth: 1.5,
    flexDirection: "row",
    gap: 12,
    minHeight: 60,
    paddingHorizontal: 16,
    paddingVertical: 12,
    ...tokens.shadow.card
  },
  slotOptionOn: {
    backgroundColor: tokens.color.lagoonWash,
    borderColor: tokens.color.lagoon
  },
  slotOptionDone: {
    backgroundColor: tokens.color.mist,
    opacity: 0.72
  },
  checkBox: {
    alignItems: "center",
    backgroundColor: tokens.color.white,
    borderColor: tokens.color.slateFaint,
    borderRadius: 7,
    borderWidth: 2,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  checkBoxOn: {
    backgroundColor: tokens.color.lagoon,
    borderColor: tokens.color.lagoon
  },
  infoBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  infoBannerText: {
    color: tokens.color.roamBlueDeep,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 19
  },
  note: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 18 },
  card: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 10,
    padding: 18,
    ...tokens.shadow.card
  },
  cardHead: { alignItems: "center", flexDirection: "row", gap: 10, justifyContent: "space-between" },
  cardTitle: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.bold, fontSize: 16 },
  // `.alt` cards (INC-03)
  option: {
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.xl,
    borderWidth: 1.5,
    gap: 8,
    padding: 16,
    ...tokens.shadow.card
  },
  optionActive: {
    borderColor: tokens.color.lagoon,
    borderWidth: 2
  },
  slotRow: { alignItems: "flex-start", flexDirection: "row", gap: 8, paddingVertical: 5 },
  removedSlot: { opacity: 0.65 },
  removedText: { color: tokens.color.alertRed, textDecorationLine: "line-through" },
  addedText: { color: tokens.color.verifiedGreen, fontFamily: tokens.font.semibold },
  slotTime: { color: tokens.color.slateMuted, fontFamily: tokens.font.monoMedium, fontSize: 12, marginTop: 2, width: 44 },
  slotCopy: { flex: 1, minWidth: 0 },
  slotPlace: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 14.5 },
  factRow: { alignItems: "center", flexDirection: "row", gap: 8, minHeight: 26 },
  factValue: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  warning: { color: tokens.color.cautionAmber, flex: 1, fontFamily: tokens.font.medium, fontSize: 13 },
  // Done state (INC-04)
  done: { alignItems: "center", gap: 12, paddingVertical: tokens.spacing.lg },
  doneIconTile: {
    alignItems: "center",
    backgroundColor: tokens.color.verifiedWash,
    borderRadius: tokens.radius.lg,
    height: 60,
    justifyContent: "center",
    width: 60
  },
  doneTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.headline, textAlign: "center" },
  doneText: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21, textAlign: "center" },
  doneTimelineCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 10,
    padding: 18,
    width: "100%",
    ...tokens.shadow.card
  },
  doneTimelineOverline: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 11,
    letterSpacing: 0.8,
    textTransform: "uppercase"
  },
  doneStepRow: { alignItems: "center", flexDirection: "row", gap: 12 },
  doneStepDot: {
    alignItems: "center",
    backgroundColor: tokens.color.verifiedGreen,
    borderRadius: 12,
    height: 24,
    justifyContent: "center",
    width: 24
  },
  doneStepLabel: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  doneActions: { gap: 10, marginTop: 8, width: "100%" }
});
