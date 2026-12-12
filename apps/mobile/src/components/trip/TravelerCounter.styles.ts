import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  container: {
    alignItems: "center",
    backgroundColor: tokens.color.skyGround,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    justifyContent: "space-between",
    minHeight: 62,
    paddingHorizontal: 16,
    paddingVertical: 12
  },
  labelCol: {
    flex: 1,
    gap: 2,
    minWidth: 0
  },
  label: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 15
  },
  subtitle: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: 12
  },
  controls: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12
  },
  value: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: 17,
    minWidth: 22,
    textAlign: "center"
  },
  button: {
    alignItems: "center",
    borderRadius: 18,
    height: 36,
    justifyContent: "center",
    width: 36
  },
  buttonOutline: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderWidth: 1.5
  },
  buttonFilled: {
    backgroundColor: tokens.color.lagoon
  },
  buttonDisabled: {
    opacity: 0.4
  }
});
