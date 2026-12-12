import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  displayTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.display,
    letterSpacing: -0.75,
    lineHeight: 38,
    marginTop: tokens.spacing.md
  },
  content: {
    gap: tokens.spacing.md,
    marginTop: tokens.spacing.md
  },
  searchField: {
    marginBottom: 4
  },
  destinationList: {
    gap: tokens.spacing.md
  },
  actionArea: {
    gap: 8,
    marginTop: tokens.spacing.lg
  },
  autosave: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16,
    textAlign: "center"
  },
  autosaveDetail: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.caption,
    lineHeight: 16,
    marginBottom: 4,
    textAlign: "center"
  }
});
