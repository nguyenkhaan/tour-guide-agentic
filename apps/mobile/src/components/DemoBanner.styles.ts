import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: {
    color: tokens.color.green,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.meta
  },
  banner: {
    alignItems: "center",
    backgroundColor: tokens.color.claySoft,
    borderColor: tokens.color.warningBorder,
    borderRadius: tokens.radius.alert,
    borderWidth: 1,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  message: {
    color: tokens.color.clayDark,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.small,
    lineHeight: 17
  },
  pill: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 4,
    paddingHorizontal: 9,
    paddingVertical: 4
  },
  pillText: {
    color: tokens.color.clay,
    fontFamily: tokens.font.bold,
    fontSize: 11.5
  }
});
