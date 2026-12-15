import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Matches TRC-01 in docs/design/ui-redesign/05-on-trip.html.
export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  picker: { gap: 12 },
  // `.list-row` trip card: luggage `.itile`, overline + title, "Đổi" link
  tripRow: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexDirection: "row",
    gap: 14,
    marginBottom: 12,
    padding: 12,
    ...tokens.shadow.card
  },
  tripIcon: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.sm,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  tripCopy: { flex: 1, gap: 2, minWidth: 0 },
  tripTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14 },
  tripChange: { justifyContent: "center", minHeight: 44, paddingHorizontal: 6 },
  link: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: 13.5 },
  overline: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 11,
    letterSpacing: 0.8
  },
  chipScroll: { marginBottom: 12, marginHorizontal: -20 },
  chips: { gap: 8, paddingHorizontal: 20 },
  cost: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.monoMedium,
    fontSize: 12.5,
    marginBottom: 10
  },
  // One `.card` per run: header, 3 `.info-tile`s, `.tl` timeline
  runCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    marginBottom: 14,
    padding: 18,
    ...tokens.shadow.card
  },
  runHead: { alignItems: "flex-start", flexDirection: "row", gap: 10, justifyContent: "space-between" },
  runCopy: { flex: 1, gap: 2, minWidth: 0 },
  runTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 15 },
  detailHeroTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 19, lineHeight: 26 },
  detailCost: { borderTopColor: tokens.color.line, borderTopWidth: 1, gap: 4, marginTop: 16, paddingTop: 12 },
  detailTimeline: { marginTop: 4 },
  detailEventCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.lg,
    flex: 1,
    gap: 8,
    minWidth: 0,
    padding: 16,
    ...tokens.shadow.card
  },
  detailEventSpaced: { marginBottom: 14 },
  runMeta: { color: tokens.color.slateMuted, fontFamily: tokens.font.monoMedium, fontSize: 12, lineHeight: 16 },
  infoTiles: { flexDirection: "row", gap: 8, marginTop: 12 },
  infoTile: {
    backgroundColor: tokens.color.bg,
    borderRadius: tokens.radius.lg,
    flex: 1,
    gap: 4,
    minWidth: 0,
    padding: 12
  },
  infoValue: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14, lineHeight: 20 },
  timeline: { marginTop: 16 },
  tlItem: { flexDirection: "row", gap: 12 },
  tlRail: { alignItems: "center", width: 28 },
  tlLine: { backgroundColor: tokens.color.mistTrack, flex: 1, marginVertical: 2, width: 2 },
  dot: {
    alignItems: "center",
    borderRadius: 14,
    height: 28,
    justifyContent: "center",
    width: 28
  },
  dotDone: { backgroundColor: tokens.color.verifiedWash },
  dotWarn: { backgroundColor: tokens.color.cautionWash },
  dotError: { backgroundColor: tokens.color.alertWash },
  step: { flex: 1, minWidth: 0, paddingTop: 3 },
  stepSpaced: { paddingBottom: 18 },
  stepCopy: { gap: 5, minWidth: 0 },
  stepTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 15, lineHeight: 21 },
  stepNode: { color: tokens.color.roamBlue, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 19 },
  eventFacts: { backgroundColor: tokens.color.bg, borderRadius: tokens.radius.sm, gap: 3, marginTop: 5, padding: 10 },
  eventMore: { gap: 3, marginTop: 4 },
  stepDetail: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, marginTop: 2 },
  // `.banner.mist`
  alert: {
    alignItems: "center",
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 10,
    marginTop: 4,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  alertText: {
    color: tokens.color.slate,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 19
  }
});
