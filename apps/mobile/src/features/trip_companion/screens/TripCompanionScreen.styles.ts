import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

// `.scrim` linear-gradient(to right, …) from CMP-01 (D-UI-3: RN 0.88 background image).
const scrimGradient = {
  experimental_backgroundImage: "linear-gradient(to right, rgba(15, 23, 42, 0.82), rgba(15, 23, 42, 0.3))"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  fill: { flex: 1 },
  header: { paddingHorizontal: 20, paddingTop: 10 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  // 120px full-bleed rounded-32px `.next-stop` hero card (05-on-trip.html CMP-01)
  next: {
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.sheet,
    height: 120,
    marginBottom: 8,
    overflow: "hidden",
    position: "relative",
    ...tokens.shadow.hero
  },
  nextScrim: {
    bottom: 0,
    left: 0,
    position: "absolute",
    right: 0,
    top: 0,
    ...scrimGradient
  },
  nextBody: {
    alignItems: "center",
    bottom: 0,
    flexDirection: "row",
    gap: 12,
    left: 0,
    paddingHorizontal: 18,
    position: "absolute",
    right: 0,
    top: 0
  },
  nextCopy: { flex: 1, minWidth: 0 },
  nextTitle: { color: tokens.color.white, fontFamily: tokens.font.extrabold, fontSize: 18, marginTop: 2 },
  nextGo: {
    alignItems: "center",
    backgroundColor: "rgba(255, 255, 255, 0.22)",
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  transcript: { gap: 12, paddingHorizontal: 20, paddingVertical: 12 },
  followUpScroll: { marginHorizontal: -20, marginTop: 4 },
  followUps: { gap: 8, paddingHorizontal: 20 },
  chip: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    height: 38,
    paddingHorizontal: 14
  },
  chipText: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: 13 },
  greeting: { color: tokens.color.ink, fontFamily: tokens.font.medium, fontSize: tokens.type.heading, letterSpacing: -0.4, lineHeight: 28.8, textAlign: "center" },
  greetingAccent: { color: tokens.color.roamBlue, fontFamily: tokens.font.extrabold },
  greetingBold: { fontFamily: tokens.font.extrabold },
  thinking: { paddingTop: 2 },
  empty: { gap: 18, paddingHorizontal: 20, paddingTop: 10 },
  emptyTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700" },
  emptyText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.supporting, lineHeight: 20 },
  suggestions: { flexDirection: "row", flexWrap: "wrap", gap: 8, justifyContent: "center" },
  skeleton: { padding: tokens.spacing.md, gap: tokens.spacing.md },
  skeletonLine: { height: 44, borderRadius: tokens.radius.md, backgroundColor: tokens.color.sunk },
  skeletonShort: { width: "60%", alignSelf: "flex-end" },
  notice: {
    marginHorizontal: tokens.spacing.md,
    marginBottom: tokens.spacing.sm,
    padding: tokens.spacing.sm,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.dangerSurface,
    gap: tokens.spacing.xs
  },
  noticeText: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 18 },
  olderError: { alignItems: "center", gap: tokens.spacing.xs, paddingVertical: tokens.spacing.sm },
  olderErrorText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18 }
});
