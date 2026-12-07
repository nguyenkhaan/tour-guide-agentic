import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { alignSelf: "stretch" },
  container: {
    alignItems: "center",
    flex: 1,
    gap: 10,
    justifyContent: "center",
    paddingHorizontal: tokens.spacing.lg,
    paddingVertical: tokens.spacing.xl
  },
  // 34-trong / 35-loi: 150px tinted circle, h-lg title, muted copy, full-width ink button
  heroCircle: {
    alignItems: "center",
    borderRadius: 75,
    height: 150,
    justifyContent: "center",
    width: 150
  },
  loaderCaption: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: tokens.type.mono,
    letterSpacing: 1.1,
    textAlign: "center",
    textTransform: "uppercase"
  },
  // 33-dang-tai: skeleton that follows the home layout
  loaderContainer: {
    flex: 1,
    paddingTop: 8
  },
  loaderFooter: {
    alignItems: "center",
    marginTop: 18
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
  skelBar: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: 14,
    height: 36,
    maxWidth: "100%"
  },
  skelBarLg: { marginBottom: 8, width: 260 },
  skelBarMd: { marginBottom: 20, width: 200 },
  skelBarSm: { height: 22, marginBottom: 14, marginTop: 30, width: 160 },
  skelCard: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: tokens.radius.xl,
    height: 110,
    width: "100%"
  },
  skelLargeCard: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: tokens.radius.xl,
    height: 240,
    width: "100%"
  },
  skelPill: {
    backgroundColor: tokens.color.skeleton,
    borderRadius: tokens.radius.pill,
    height: 44
  },
  skelPillShort: { width: 90 },
  skelPillWide: { width: 150 },
  skelTitleWrap: {},
  skelTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 18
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
