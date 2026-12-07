import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { alignSelf: "stretch" },
  container: {
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 6,
    paddingVertical: 32
  },
  // 34-trong / 35-loi: 150px tinted circle, h-lg title, muted copy, full-width ink button
  heroCircle: {
    alignItems: "center",
    borderRadius: 75,
    height: 150,
    justifyContent: "center",
    width: 150
  },
  message: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 21.7,
    marginBottom: 26,
    marginTop: 8,
    textAlign: "center"
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.heading,
    letterSpacing: -0.4,
    lineHeight: 28.8,
    marginTop: 26,
    textAlign: "center"
  }
});
