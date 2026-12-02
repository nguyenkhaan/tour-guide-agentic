import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  base: {
    borderWidth: 1,
    overflow: "hidden"
  },
  fallbackButton: {
    backgroundColor: "rgba(22,32,27,0.34)",
    borderColor: tokens.color.glassButtonBorder
  },
  fallbackCard: {
    backgroundColor: "rgba(22,32,27,0.38)",
    borderColor: tokens.color.glassBorder
  },
  nativeButton: {
    backgroundColor: tokens.color.glassButtonBg,
    borderColor: tokens.color.glassButtonBorder
  },
  nativeCard: {
    backgroundColor: tokens.color.glassBg,
    borderColor: tokens.color.glassBorder
  },
  nativePill: {
    backgroundColor: tokens.color.glassBg,
    borderColor: tokens.color.glassBorder
  },
  webButton: {
    backgroundColor: tokens.color.glassButtonBg,
    borderColor: tokens.color.glassButtonBorder
  },
  webCard: {
    backgroundColor: tokens.color.glassBg,
    borderColor: tokens.color.glassBorder
  }
});

