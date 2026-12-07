import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  button: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    height: 38,
    justifyContent: "center",
    width: 38
  },
  buttonDisabled: { opacity: 0.35 },
  buttonFilled: {
    backgroundColor: tokens.color.ink
  },
  buttonOutline: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.line,
    borderWidth: 1.5
  },
  container: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    paddingVertical: 6
  },
  controls: {
    alignItems: "center",
    flexDirection: "row",
    gap: 14
  },
  label: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: 15
  },
  value: {
    color: tokens.color.ink,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 17,
    minWidth: 22,
    textAlign: "center"
  }
});
