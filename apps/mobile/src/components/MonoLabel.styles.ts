import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  label: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.8,
    lineHeight: 16,
    textTransform: "uppercase"
  }
});
