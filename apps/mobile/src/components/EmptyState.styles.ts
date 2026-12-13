import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { alignSelf: "stretch", marginTop: tokens.spacing.sm },
  card: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    gap: 10,
    paddingHorizontal: tokens.spacing.ml,
    paddingVertical: 28,
    width: "100%",
    ...tokens.shadow.card
  },
  container: {
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: tokens.spacing.md,
    width: "100%"
  },
  iconTile: {
    alignItems: "center",
    borderRadius: tokens.radius.md,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  message: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20,
    textAlign: "center"
  },
  title: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title,
    lineHeight: 26,
    textAlign: "center"
  }
});
