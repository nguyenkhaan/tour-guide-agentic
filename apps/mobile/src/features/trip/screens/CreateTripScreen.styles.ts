import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  actionArea: {
    gap: 6,
    marginTop: "auto",
    paddingTop: tokens.spacing.lg
  },
  autosave: {
    color: tokens.color.muted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.small,
    lineHeight: 18,
    textAlign: "center"
  },
  autosaveDetail: {
    color: tokens.color.faint,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small,
    marginBottom: 8,
    textAlign: "center"
  },
  content: {
    flex: 1,
    gap: 16
  },
  destinationGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 16,
    justifyContent: "space-between",
    marginTop: 4
  },
  eyebrow: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting
  },
  progressWrap: { flex: 1 },
  stepsHeader: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    marginBottom: 18
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.display,
    letterSpacing: -0.6,
    marginBottom: 18,
    marginTop: 4
  },
  titleBold: {
    fontFamily: tokens.font.extrabold
  }
});
