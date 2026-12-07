import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  body: { flex: 1, gap: 20 },
  buttonWrap: { marginTop: "auto", paddingTop: 12 },
  heroWrap: {
    alignItems: "center",
    paddingBottom: 6,
    paddingTop: 20
  },
  innerRing: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    height: 80,
    justifyContent: "center",
    width: 80
  },
  itemCopy: { flex: 1, minWidth: 0 },
  itemIcon: {
    alignItems: "center",
    borderRadius: tokens.radius.iconSm,
    height: 38,
    justifyContent: "center",
    width: 38
  },
  itemSubtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small,
    marginTop: 2
  },
  itemTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.body
  },
  list: { gap: 12 },
  listItem: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.listItem,
    flexDirection: "row",
    gap: 14,
    paddingHorizontal: 16,
    paddingVertical: 14,
    ...tokens.shadow.card
  },
  loadingText: {
    color: tokens.color.muted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.body,
    marginTop: 12,
    textAlign: "center"
  },
  loadingWrap: {
    alignItems: "center",
    flex: 1,
    justifyContent: "center",
    paddingVertical: tokens.spacing.xl
  },
  message: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 21,
    marginTop: 6,
    textAlign: "center"
  },
  outerRing: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    height: 130,
    justifyContent: "center",
    width: 130
  },
  screen: { paddingHorizontal: 20 },
  title: {
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.heading,
    letterSpacing: -0.4,
    marginTop: 18,
    textAlign: "center"
  }
});
