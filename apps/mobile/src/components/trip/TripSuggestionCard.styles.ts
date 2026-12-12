import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    minHeight: 56
  },
  checkBox: {
    alignItems: "center",
    backgroundColor: tokens.color.white,
    borderColor: tokens.color.slateFaint,
    borderRadius: 8,
    borderWidth: 2,
    height: 24,
    justifyContent: "center",
    width: 24
  },
  checkBoxOn: {
    backgroundColor: tokens.color.lagoon,
    borderColor: tokens.color.lagoon
  },
  container: {
    backgroundColor: tokens.color.skyGround,
    borderColor: "transparent",
    borderRadius: tokens.radius.lg,
    borderWidth: 1.5,
    gap: 8,
    padding: 12
  },
  reason: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: 13,
    lineHeight: 18
  },
  reasonSelected: {
    color: tokens.color.lagoonInk
  },
  selected: {
    backgroundColor: tokens.color.lagoonWash,
    borderColor: tokens.color.lagoon
  },
  source: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  sourceRow: {
    alignItems: "center",
    alignSelf: "flex-start",
    flexDirection: "row",
    gap: 5,
    paddingVertical: 2
  },
  text: {
    flex: 1,
    gap: 3
  },
  title: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 15
  },
  unavailable: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.regular,
    fontSize: 12
  }
});
