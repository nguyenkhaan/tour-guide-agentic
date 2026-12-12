import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  consequence: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium
  },
  label: {
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.meta,
    lineHeight: 18
  },
  row: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8,
    minHeight: 24
  }
});
