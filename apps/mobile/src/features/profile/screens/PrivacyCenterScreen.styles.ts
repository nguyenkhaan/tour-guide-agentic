import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// PRO-04 in docs/design/ui-redesign/08-profile.html.
export const styles = StyleSheet.create({
  content: { gap: 16, marginTop: 8 },
  // `.sec`
  section: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.sheet, padding: 20, ...tokens.shadow.card },
  sectionHead: { alignItems: "center", flexDirection: "row", gap: 8, marginBottom: 14 },
  overline: { color: tokens.color.slateMuted, flex: 1, fontFamily: tokens.font.bold, fontSize: 11, letterSpacing: 0.8, lineHeight: 16, textTransform: "uppercase" },
  row: { alignItems: "center", flexDirection: "row", gap: 12 },
  copy: { flex: 1, minWidth: 0 },
  title: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 15, lineHeight: 22 },
  caption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12, lineHeight: 16, marginTop: 4 },
  // `.badge.ok`
  badgeOk: { backgroundColor: tokens.color.verifiedWash, borderRadius: tokens.radius.pill, paddingHorizontal: 9, paddingVertical: 3 },
  badgeOkText: { color: tokens.color.verifiedGreen, fontFamily: tokens.font.bold, fontSize: 11 },
  // `.banner.mist`
  banner: { alignItems: "flex-start", backgroundColor: tokens.color.mist, borderRadius: tokens.radius.lg, flexDirection: "row", gap: 10, marginTop: 12, paddingHorizontal: 12, paddingVertical: 10 },
  bannerText: { color: tokens.color.slate, flex: 1, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  // `.info-tiles` (2 columns)
  tiles: { flexDirection: "row", gap: 8 },
  tile: { backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.lg, flex: 1, gap: 4, padding: 12 },
  tileValue: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 15, lineHeight: 20 },
  kv: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginTop: 12 },
  kvKey: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13.5 },
  kvValue: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 15 },
  delete: { marginTop: 16 }
});
