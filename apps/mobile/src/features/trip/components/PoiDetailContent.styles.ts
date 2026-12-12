import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

// `.ph .scrim.top` (D-UI-3 background image).
const topScrim = {
  experimental_backgroundImage: "linear-gradient(to bottom, rgba(15,23,42,0.55), rgba(15,23,42,0) 35%, rgba(15,23,42,0) 55%, rgba(15,23,42,0.6))"
} as unknown as ViewStyle;

// Mirrors GD-02 in docs/design/ui-redesign/06-guide.html.
export const styles = StyleSheet.create({
  // Full-bleed photo: the screen pads horizontally, the photo cancels it.
  hero: { backgroundColor: tokens.color.mist, marginHorizontal: -24, position: "relative" },
  heroScrim: { bottom: 0, left: 0, position: "absolute", right: 0, top: 0, ...topScrim },
  heroBar: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", left: 12, position: "absolute", right: 12 },
  iconHit: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  // `.icon-btn.glass`
  glassButton: { alignItems: "center", backgroundColor: "rgba(255, 255, 255, 0.18)", borderColor: "rgba(255, 255, 255, 0.28)", borderRadius: 20, borderWidth: 1, height: 40, justifyContent: "center", width: 40 },
  glassSwitch: { backgroundColor: "rgba(255, 255, 255, 0.85)", borderRadius: tokens.radius.md },
  // `.poi-hero .play`: 64px blue FAB, 4px ground ring, overlaps the photo edge by 28px
  play: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderColor: tokens.color.skyGround, borderRadius: 32, borderWidth: 4, bottom: -28, height: 64, justifyContent: "center", position: "absolute", right: 24, width: 64, zIndex: 3, ...tokens.shadow.cta },
  body: { gap: 12, paddingTop: 24 },
  overline: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 11, letterSpacing: 0.8, lineHeight: 16 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.display, letterSpacing: -0.75, lineHeight: 38 },
  description: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 15, lineHeight: 22 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  factBadge: { alignItems: "center", borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, maxWidth: "100%", minHeight: 22, paddingHorizontal: 9, paddingVertical: 3 },
  factBadgeOk: { backgroundColor: tokens.color.verifiedWash },
  factBadgeMuted: { backgroundColor: tokens.color.mist },
  factText: { flexShrink: 1, fontFamily: tokens.font.bold, fontSize: 11 },
  factTextOk: { color: tokens.color.verifiedGreen },
  factTextMuted: { color: tokens.color.slate },
  credit: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: 11 },
  notice: { marginTop: 4 },
  section: { gap: 6, marginTop: 8 },
  sectionTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 28 },
  corpusText: { color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 15, lineHeight: 22 },
  more: { alignItems: "center", alignSelf: "flex-start", flexDirection: "row", gap: 4, minHeight: 34 },
  moreText: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: 13.5 }
});
