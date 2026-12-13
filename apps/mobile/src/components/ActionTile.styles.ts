import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  caption: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16,
    marginTop: 2
  },
  copy: {
    marginTop: 14
  },
  label: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.body,
    lineHeight: 22
  },
  pressed: {
    backgroundColor: tokens.color.mist
  },
  tile: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    flexBasis: "47%",
    flexGrow: 1,
    justifyContent: "space-between",
    minHeight: 124,
    minWidth: 140,
    padding: tokens.spacing.md,
    ...tokens.shadow.card
  },
  topRow: {
    alignItems: "flex-start",
    flexDirection: "row",
    justifyContent: "space-between"
  }
});
