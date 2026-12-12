import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  indicator: {
    borderColor: tokens.color.slateFaint,
    borderRadius: tokens.radius.pill,
    borderWidth: 2,
    height: 22,
    marginLeft: "auto",
    width: 22
  },
  indicatorSelected: {
    borderColor: tokens.color.lagoon,
    borderWidth: 6
  },
  label: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.semibold,
    fontSize: tokens.type.body,
    lineHeight: 22
  },
  labelSelected: {
    color: tokens.color.lagoonInk
  },
  option: {
    alignItems: "center",
    backgroundColor: tokens.color.skyGround,
    borderColor: "transparent",
    borderRadius: tokens.radius.md,
    borderWidth: 1.5,
    flexDirection: "row",
    gap: tokens.spacing.ms,
    minHeight: 56,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.ms
  },
  optionSelected: {
    backgroundColor: tokens.color.lagoonWash,
    borderColor: tokens.color.lagoon
  },
  pressed: { opacity: 0.88 }
});
