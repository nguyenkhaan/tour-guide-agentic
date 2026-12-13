import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: {
    color: tokens.color.cautionAmber,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.meta
  },
  banner: {
    alignItems: "center",
    backgroundColor: tokens.color.cautionWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  message: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.meta,
    lineHeight: 18
  },
  pill: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 4
  },
  pillText: {
    color: tokens.color.cautionAmber,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline
  }
});
