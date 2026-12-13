import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { alignSelf: "stretch", marginTop: tokens.spacing.sm },
  card: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    gap: 10,
    paddingHorizontal: tokens.spacing.ml,
    paddingVertical: 28,
    width: "100%",
    ...tokens.shadow.card
  },
  container: {
    alignItems: "center",
    flex: 1,
    justifyContent: "center",
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.lg
  },
  iconTile: {
    alignItems: "center",
    borderRadius: tokens.radius.md,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  loaderCaption: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.8,
    textAlign: "center",
    textTransform: "uppercase"
  },
  loaderContainer: {
    flex: 1,
    paddingTop: tokens.spacing.sm
  },
  loaderFooter: {
    alignItems: "center",
    marginTop: 18
  },
  message: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20,
    textAlign: "center"
  },
  skelBar: {
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.sm,
    height: 32,
    maxWidth: "100%"
  },
  skelBarLg: { marginBottom: 8, width: 260 },
  skelBarMd: { marginBottom: 20, width: 200 },
  skelBarSm: { height: 20, marginBottom: 12, marginTop: 24, width: 160 },
  skelCard: {
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.xl,
    height: 88,
    width: "100%"
  },
  skelLargeCard: {
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.xl,
    height: 220,
    width: "100%"
  },
  skelPill: {
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    height: 40
  },
  skelPillShort: { width: 90 },
  skelPillWide: { width: 150 },
  skelTitleWrap: {},
  skelTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 16
  },
  title: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title,
    lineHeight: 26,
    textAlign: "center"
  }
});
