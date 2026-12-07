import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    alignItems: "center",
    flexBasis: "46%",
    flexGrow: 1,
    maxWidth: "48%",
    paddingVertical: 6
  },
  cardPressed: { opacity: 0.85 },
  checkBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.lime,
    borderColor: tokens.color.bg,
    borderRadius: tokens.radius.pill,
    borderWidth: 2,
    bottom: 2,
    height: 32,
    justifyContent: "center",
    position: "absolute",
    right: 2,
    width: 32
  },
  circlePhoto: {
    borderRadius: tokens.radius.pill,
    height: 128,
    overflow: "hidden",
    width: 128
  },
  circleRing: {
    alignItems: "center",
    borderColor: "transparent",
    borderRadius: tokens.radius.pill,
    borderWidth: 3,
    justifyContent: "center",
    padding: 4
  },
  circleRingSelected: {
    borderColor: tokens.color.ink
  },
  circleWrap: {
    marginBottom: 10,
    position: "relative"
  },
  destinationDescription: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 10.5,
    letterSpacing: 1,
    marginTop: 3,
    textAlign: "center",
    textTransform: "uppercase"
  },
  destinationName: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 16,
    textAlign: "center"
  }
});
