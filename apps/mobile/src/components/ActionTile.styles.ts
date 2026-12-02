import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  caption: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small,
    lineHeight: 17,
    marginTop: 2
  },
  copy: {
    marginTop: 14
  },
  label: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.body
  },
  pressed: {
    backgroundColor: tokens.color.sunk
  },
  tile: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexBasis: "47%",
    flexGrow: 1,
    justifyContent: "space-between",
    minHeight: 124,
    minWidth: 140,
    padding: 16,
    ...tokens.shadow.card
  },
  topRow: {
    alignItems: "flex-start",
    flexDirection: "row",
    justifyContent: "space-between"
  }
});
