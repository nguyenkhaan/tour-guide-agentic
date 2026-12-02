import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/32-minh-bach-he-thong.html.
export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  picker: { gap: 12 },
  tripRow: { paddingBottom: 8, paddingLeft: 8, paddingRight: 12, paddingTop: 8 },
  // `.alert.s`
  alert: { backgroundColor: tokens.color.skySoft, borderRadius: tokens.radius.alert, flexDirection: "row", gap: 12, marginTop: 12, paddingHorizontal: 16, paddingVertical: 14 },
  alertText: { color: tokens.color.skyDark, flex: 1, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18.9 },
  cost: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, marginTop: 10 },
  stats: { flexDirection: "row", gap: 10, marginBottom: 20, marginTop: 16 },
  stat: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, flex: 1, padding: 12, ...tokens.shadow.card },
  statValue: { fontFamily: tokens.font.monoSemibold, fontSize: 22, letterSpacing: -0.3 },
  statLabel: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 11.5 },
  chipScroll: { marginBottom: 16, marginHorizontal: -20 },
  chips: { gap: 8, paddingHorizontal: 20 },
  // `.tl` timeline with dashed rail
  timeline: { paddingLeft: 26, position: "relative" },
  dash: { borderColor: tokens.color.timelineDash, borderLeftWidth: 1.5, borderStyle: "dashed", bottom: 10, left: 6, position: "absolute", top: 10 },
  tlh: { alignItems: "center", flexDirection: "row", gap: 10, marginBottom: 10, marginLeft: -26 },
  dot: { backgroundColor: tokens.color.bg, borderColor: tokens.color.ink, borderRadius: 7, borderWidth: 2, height: 14, width: 14 },
  dotInk: { backgroundColor: tokens.color.ink },
  tlhLine: { backgroundColor: tokens.color.line, flex: 1, height: 1 },
  step: { backgroundColor: tokens.color.card, borderLeftWidth: 4, borderRadius: tokens.radius.xl, marginBottom: 14, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.card },
  stepCopy: { gap: 2, minWidth: 0 },
  stepTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14.5 },
  stepDetail: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, marginTop: 2 }
});
