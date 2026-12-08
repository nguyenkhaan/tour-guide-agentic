import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  row: { borderTopColor: tokens.color.line, borderTopWidth: StyleSheet.hairlineWidth, gap: 6, marginTop: 6, paddingTop: 6 },
  text: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 20.9 },
  error: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  actions: { alignItems: "center", flexDirection: "row", gap: 8 }
});
