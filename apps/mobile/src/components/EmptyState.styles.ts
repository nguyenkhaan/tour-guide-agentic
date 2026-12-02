import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { marginTop: 12 },
  container: {
    alignItems: "center",
    gap: 10,
    justifyContent: "center",
    paddingHorizontal: tokens.spacing.lg,
    paddingVertical: tokens.spacing.xl
  },
  heroCircle: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    height: 128,
    justifyContent: "center",
    marginBottom: 8,
    width: 128
  },
  message: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 22,
    maxWidth: 300,
    textAlign: "center"
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.heading,
    letterSpacing: -0.4,
    textAlign: "center"
  }
});
