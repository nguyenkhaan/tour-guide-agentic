import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  indicator: {
    alignItems: "center",
    borderColor: tokens.color.faint,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.8,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  indicatorSelected: {
    backgroundColor: tokens.color.ink,
    borderColor: tokens.color.ink
  },
  label: {
    color: tokens.color.ink,
    flexShrink: 1,
    fontFamily: tokens.font.medium,
    fontSize: 14.5
  },
  option: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    flexDirection: "row",
    gap: 12,
    minHeight: 56,
    paddingHorizontal: 18,
    paddingVertical: 10
  },
  optionSelected: {
    borderColor: tokens.color.ink
  },
  pressed: { opacity: 0.85 }
});

