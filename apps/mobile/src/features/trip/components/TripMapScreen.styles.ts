import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Matches ITI-04 in docs/design/ui-redesign/04-itinerary.html.
export const styles = StyleSheet.create({
  root: { backgroundColor: tokens.color.mist, flex: 1 },
  map: { backgroundColor: tokens.color.mapSurface, height: "58%", overflow: "hidden" },
  topRow: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", left: 16, position: "absolute", right: 16 },
  iconButton: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.hairline
  },
  pill: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexDirection: "row",
    gap: 10,
    height: 44,
    paddingHorizontal: 18,
    ...tokens.shadow.card
  },
  pillDivider: { backgroundColor: tokens.color.mistTrack, height: 16, width: 1 },
  pillPlace: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 13.5 },
  attribution: {
    backgroundColor: "rgba(255,255,255,0.88)",
    borderRadius: tokens.radius.xs,
    bottom: 40,
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.medium,
    fontSize: 11,
    paddingHorizontal: 8,
    paddingVertical: 3,
    position: "absolute",
    right: 10
  },
  layerHint: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: 12,
    overflow: "hidden",
    paddingHorizontal: 12,
    paddingVertical: 6,
    position: "absolute",
    right: 16
  },
  sheet: {
    backgroundColor: tokens.color.skyGround,
    borderTopLeftRadius: tokens.radius.sheet,
    borderTopRightRadius: tokens.radius.sheet,
    flex: 1,
    marginTop: -30,
    paddingHorizontal: 20,
    paddingTop: 12,
    ...tokens.shadow.nav
  },
  grab: {
    alignSelf: "center",
    backgroundColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    height: 4,
    marginBottom: 16,
    width: 40
  },
  sheetHead: { alignItems: "flex-end", flexDirection: "row", justifyContent: "space-between" },
  sheetTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26 },
  sheetMeta: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: tokens.type.caption },
  row: { alignItems: "center", borderBottomColor: tokens.color.mistTrack, borderBottomWidth: 1, flexDirection: "row", gap: 12, paddingVertical: 12 },
  rowCopy: { flex: 1, minWidth: 0 },
  rowTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.subtitle },
  rowTitleActive: { color: tokens.color.roamBlue },
  rowTime: { fontSize: 11, marginTop: 2 },
  restrictionNotice: { color: tokens.color.alertRed, fontFamily: tokens.font.semibold, fontSize: 12, marginTop: 3 },
  done: { alignItems: "center", backgroundColor: tokens.color.verifiedWash, borderRadius: tokens.radius.pill, height: 30, justifyContent: "center", width: 30 },
  go: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: tokens.radius.md, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.cta },
  unverified: { color: tokens.color.cautionAmber, fontFamily: tokens.font.medium, fontSize: 12, marginTop: 10 }
});
