import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    alignSelf: "flex-start",
    backgroundColor: tokens.color.skyGround,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    gap: 8,
    marginTop: 8,
    maxWidth: "92%",
    padding: 12
  },
  prompt: {
    color: tokens.color.ink,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 20
  },
  meta: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: 12,
    lineHeight: 17
  },
  sensitiveBadge: {
    color: tokens.color.cautionAmber,
    fontFamily: tokens.font.semibold,
    fontSize: 12,
    lineHeight: 17
  },
  statusText: {
    color: tokens.color.slate,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 19
  },
  error: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.medium,
    fontSize: 12,
    lineHeight: 18
  },
  actions: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8,
    marginTop: 2
  }
});
