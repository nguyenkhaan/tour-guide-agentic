import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  row: { borderTopColor: tokens.color.mist, borderTopWidth: 1, gap: 8, marginTop: 6, paddingTop: 10 },
  text: { color: tokens.color.slate, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  error: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  actions: { alignItems: "center", flexDirection: "row", gap: 8 }
});
