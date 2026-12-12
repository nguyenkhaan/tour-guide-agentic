import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// `.group` / `.gi` / `.itile` / `.badge` from docs/design/ui-redesign/assets/ds.css.
export const styles = StyleSheet.create({
  group: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, overflow: "hidden", ...tokens.shadow.card },
  row: { alignItems: "center", flexDirection: "row", gap: 14, minHeight: 64, paddingHorizontal: 16, paddingVertical: 14 },
  divider: { borderTopColor: tokens.color.mist, borderTopWidth: 1 },
  pressed: { backgroundColor: tokens.color.skyGround },
  tile: { alignItems: "center", borderRadius: tokens.radius.sm, height: 44, justifyContent: "center", width: 44 },
  copy: { flex: 1, gap: 2, minWidth: 0 },
  label: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 14, lineHeight: 22 },
  caption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12, lineHeight: 16 },
  badge: { borderRadius: tokens.radius.pill, minHeight: 22, paddingHorizontal: 9, paddingVertical: 3 },
  badgeBlue: { backgroundColor: tokens.color.roamBlueWash },
  badgeWarn: { backgroundColor: tokens.color.cautionWash },
  badgeText: { fontFamily: tokens.font.bold, fontSize: 11 },
  badgeBlueText: { color: tokens.color.roamBlueDeep },
  badgeWarnText: { color: tokens.color.cautionAmber }
});
