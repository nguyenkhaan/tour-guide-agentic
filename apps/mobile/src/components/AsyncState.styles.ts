import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { marginTop: 12 },
  container: {
    alignItems: "center",
    flex: 1,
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
  loaderCaption: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: tokens.type.mono,
    letterSpacing: 1.1,
    textAlign: "center",
    textTransform: "uppercase"
  },
  loaderContainer: {
    flex: 1,
    gap: 16,
    paddingHorizontal: 4,
    paddingTop: 10
  },
  loaderFooter: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8,
    justifyContent: "center",
    marginTop: 4
  },
  message: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 22,
    maxWidth: 300,
    textAlign: "center"
  },
  skelBar: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: 14,
    height: 32
  },
  skelBarLg: { width: "74%" },
  skelBarMd: { width: "56%" },
  skelBarSm: { height: 20, marginTop: 4, width: "44%" },
  skelCard: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: tokens.radius.xl,
    height: 104,
    width: "100%"
  },
  skelLargeCard: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: tokens.radius.xl,
    height: 180,
    width: "100%"
  },
  skelPill: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: tokens.radius.pill,
    height: 40
  },
  skelPillShort: { width: 92 },
  skelPillWide: { width: 152 },
  skelTitleWrap: { gap: 8 },
  skelTopRow: {
    flexDirection: "row",
    justifyContent: "space-between"
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.heading,
    letterSpacing: -0.4,
    textAlign: "center"
  }
});
