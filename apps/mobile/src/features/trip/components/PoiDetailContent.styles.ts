import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/25-chi-tiet-dia-diem.html.
export const styles = StyleSheet.create({
  // Full-bleed photo: the screen pads 20px horizontally, the photo cancels it.
  hero: { backgroundColor: tokens.color.photoFallback, marginHorizontal: -20, overflow: "hidden" },
  heroBar: { flexDirection: "row", justifyContent: "space-between", left: 20, position: "absolute", right: 20 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  sheet: { backgroundColor: tokens.color.bg, borderTopLeftRadius: 32, borderTopRightRadius: 32, marginHorizontal: -20, marginTop: -32, paddingHorizontal: 20, paddingTop: 22, position: "relative" },
  play: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: 26, height: 52, justifyContent: "center", position: "absolute", right: 24, top: -26, width: 52, zIndex: 2, ...tokens.shadow.card },
  title: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.display, letterSpacing: -0.6, lineHeight: 35.4, marginTop: 6 },
  description: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 20.9, marginTop: 8 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 14 },
  factBadge: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 5, maxWidth: "100%", paddingHorizontal: 10, paddingVertical: 5, ...tokens.shadow.card },
  factBadgeMuted: {},
  factText: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.semibold, fontSize: 11.5 },
  credit: { color: tokens.color.faint, fontFamily: tokens.font.regular, fontSize: 11, marginTop: 8 },
  notice: { marginTop: 16 },
  body: { color: tokens.color.ink2, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21.7 },
  more: { alignItems: "center", alignSelf: "flex-start", flexDirection: "row", gap: 6, minHeight: 34 },
  moreText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 13 },
  bleed: { marginHorizontal: -20 },
  galleryRow: { gap: 12, paddingHorizontal: 20 },
  galleryItem: { borderRadius: 22, height: 120, overflow: "hidden", width: 160 }
});
