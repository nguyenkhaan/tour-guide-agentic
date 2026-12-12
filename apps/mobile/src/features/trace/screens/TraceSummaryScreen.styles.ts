import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Matches TRC-01 in docs/design/ui-redesign/05-on-trip.html.
export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  picker: { gap: 12 },
  tripRow: { paddingBottom: 8, paddingLeft: 8, paddingRight: 12, paddingTop: 8 },
  alert: {
    alignItems: "center",
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 10,
    marginTop: 8,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  alertText: {
    color: tokens.color.slate,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 19
  },
  cost: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.monoMedium,
    fontSize: 12.5,
    marginTop: 6
  },
  // 3-col `.info-tiles` stats strip
  stats: { flexDirection: "row", gap: 8, marginBottom: 14, marginTop: 12 },
  stat: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.lg,
    flex: 1,
    gap: 2,
    paddingVertical: 12,
    paddingHorizontal: 8,
    ...tokens.shadow.card
  },
  statValue: { fontFamily: tokens.font.extrabold, fontSize: 20, letterSpacing: -0.3 },
  statLabel: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 10.5,
    letterSpacing: 0.5,
    textTransform: "uppercase"
  },
  chipScroll: { marginBottom: 14, marginHorizontal: -20 },
  chips: { gap: 8, paddingHorizontal: 20 },
  // `.tl` timeline (no left border on cards)
  timeline: { paddingLeft: 30, position: "relative" },
  dash: {
    backgroundColor: tokens.color.mistTrack,
    bottom: 14,
    left: 11,
    position: "absolute",
    top: 14,
    width: 2
  },
  tlh: { alignItems: "center", flexDirection: "row", gap: 10, marginBottom: 8, marginLeft: -30 },
  dot: {
    alignItems: "center",
    borderRadius: 12,
    height: 24,
    justifyContent: "center",
    width: 24
  },
  dotDone: { backgroundColor: tokens.color.verifiedWash },
  dotWarn: { backgroundColor: tokens.color.cautionWash },
  dotError: { backgroundColor: tokens.color.alertWash },
  tlhLine: { backgroundColor: tokens.color.mist, flex: 1, height: 1 },
  step: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    marginBottom: 14,
    paddingHorizontal: 16,
    paddingVertical: 14,
    ...tokens.shadow.card
  },
  stepCopy: { gap: 2, minWidth: 0 },
  stepTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14.5 },
  stepDetail: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, marginTop: 2 }
});
