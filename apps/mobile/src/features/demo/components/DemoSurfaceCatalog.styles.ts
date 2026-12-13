import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Expanded surface list under the "Tính năng đang thử" `.gi` row (PRO-01).
export const styles = StyleSheet.create({
  list: { backgroundColor: tokens.color.skyGround, borderTopColor: tokens.color.mist, borderTopWidth: 1 },
  row: { alignItems: "center", flexDirection: "row", gap: 12, minHeight: 52, paddingHorizontal: 16, paddingVertical: 8 },
  pressed: { backgroundColor: tokens.color.mist },
  rowCopy: { flex: 1, gap: 2, minWidth: 0 },
  rowTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  route: { color: tokens.color.slateMuted, fontFamily: tokens.font.monoMedium, fontSize: 11 },
  chip: { alignItems: "center", borderRadius: tokens.radius.pill, flexDirection: "row", gap: 3, minHeight: 22, paddingHorizontal: 8, paddingVertical: 3 },
  chipApi: { backgroundColor: tokens.color.verifiedWash },
  chipDemo: { backgroundColor: tokens.color.cautionWash },
  chipText: { fontFamily: tokens.font.bold, fontSize: 11 },
  chipApiText: { color: tokens.color.verifiedGreen },
  chipDemoText: { color: tokens.color.cautionAmber }
});
