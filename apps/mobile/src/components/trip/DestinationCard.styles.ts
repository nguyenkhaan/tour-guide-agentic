import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../theme/tokens";

const scrimGradient = {
  experimental_backgroundImage:
    "linear-gradient(to top, rgba(15,23,42,0.72) 0%, rgba(15,23,42,0.22) 45%, rgba(15,23,42,0) 70%)"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  outer: {
    borderColor: "transparent",
    borderRadius: tokens.radius.sheet + 4,
    borderWidth: 3,
    padding: 2
  },
  outerSelected: {
    borderColor: tokens.color.roamBlue
  },
  pressed: { opacity: 0.92 },
  card: {
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.sheet,
    height: 240,
    overflow: "hidden",
    position: "relative",
    width: "100%",
    ...tokens.shadow.hero
  },
  scrim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: "rgba(15,23,42,0.28)",
    ...scrimGradient
  },
  checkBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.white,
    borderRadius: tokens.radius.pill,
    borderWidth: 2,
    height: 32,
    justifyContent: "center",
    position: "absolute",
    right: 16,
    top: 16,
    width: 32,
    zIndex: 2
  },
  body: {
    ...StyleSheet.absoluteFill,
    justifyContent: "space-between",
    padding: 18
  },
  copy: {
    gap: 2
  },
  destinationName: {
    color: tokens.color.white,
    fontFamily: tokens.font.displayBold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.2,
    lineHeight: 28
  },
  destinationDescription: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 18
  }
});
