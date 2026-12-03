import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    minHeight: 56
  },
  checkCircle: {
    alignItems: "center",
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    height: 32,
    justifyContent: "center",
    width: 32
  },
  checkCircleOn: {
    backgroundColor: tokens.color.lime
  },
  container: {
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.listItem,
    borderWidth: 2,
    gap: 8,
    padding: 16,
    ...tokens.shadow.card
  },
  reason: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small,
    lineHeight: 19
  },
  selected: {
    borderColor: tokens.color.ink
  },
  source: {
    color: tokens.color.green,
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
    gap: 4
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 15.5
  },
  unavailable: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: 12.5
  }
});
