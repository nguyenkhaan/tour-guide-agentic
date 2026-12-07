import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/14-ban-do-lich-trinh.html.
export const styles = StyleSheet.create({
  root: { backgroundColor: tokens.color.bg, flex: 1 },
  map: { backgroundColor: tokens.color.mapSurface, height: "58%", overflow: "hidden" },
  topRow: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", left: 16, position: "absolute", right: 16 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  pill: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 10, paddingHorizontal: 16, paddingVertical: 10, ...tokens.shadow.card },
  pillDivider: { backgroundColor: tokens.color.line, height: 16, width: 1 },
  pillPlace: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14 },
  attribution: { backgroundColor: "rgba(255,255,255,0.85)", borderRadius: 6, bottom: 40, color: tokens.color.ink, fontFamily: tokens.font.regular, fontSize: 9.5, paddingHorizontal: 6, paddingVertical: 2, position: "absolute", right: 10 },
  layerHint: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.pill, color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 12, overflow: "hidden", paddingHorizontal: 12, paddingVertical: 6, position: "absolute", right: 16 },
  sheet: { backgroundColor: tokens.color.bg, borderTopLeftRadius: 30, borderTopRightRadius: 30, flex: 1, marginTop: -30, paddingHorizontal: 20, paddingTop: 12 },
  grab: { alignSelf: "center", backgroundColor: tokens.color.grabber, borderRadius: 99, height: 5, marginBottom: 16, width: 44 },
  sheetHead: { alignItems: "flex-end", flexDirection: "row", justifyContent: "space-between" },
  sheetTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.title, letterSpacing: -0.2 },
  sheetMeta: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small },
  row: { alignItems: "center", borderBottomColor: tokens.color.line, borderBottomWidth: 1, flexDirection: "row", gap: 14, paddingVertical: 13 },
  rowCopy: { flex: 1, minWidth: 0 },
  rowTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  rowTitleActive: { color: tokens.color.green },
  rowTime: { fontSize: 9.5, marginTop: 2 },
  restrictionNotice: { color: tokens.color.red, fontFamily: tokens.font.semibold, fontSize: 11.5, marginTop: 3 },
  done: { alignItems: "center", backgroundColor: tokens.color.greenSoft, borderRadius: 13, height: 26, justifyContent: "center", width: 26 },
  go: { alignItems: "center", backgroundColor: tokens.color.green, borderRadius: 12, height: 38, justifyContent: "center", width: 38 },
  unverified: { color: tokens.color.clayDark, fontFamily: tokens.font.regular, fontSize: 12, marginTop: 10 }
});
