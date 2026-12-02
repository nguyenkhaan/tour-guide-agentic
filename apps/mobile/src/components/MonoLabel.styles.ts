import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  label: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: tokens.type.mono,
    letterSpacing: 1.1,
    textTransform: "uppercase"
  }
});

