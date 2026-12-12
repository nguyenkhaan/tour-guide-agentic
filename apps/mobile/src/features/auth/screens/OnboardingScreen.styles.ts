import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

const splashScrimGradient = {
  experimental_backgroundImage:
    "linear-gradient(to bottom, rgba(15,23,42,0.35) 0%, rgba(15,23,42,0.15) 30%, rgba(15,23,42,0.55) 55%, rgba(15,23,42,0.92) 100%)"
} as unknown as ViewStyle;

const artScrimGradient = {
  experimental_backgroundImage:
    "linear-gradient(to top, rgba(15,23,42,0.72) 0%, rgba(15,23,42,0.20) 45%, rgba(15,23,42,0) 70%)"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  root: {
    backgroundColor: tokens.color.skyGround,
    flex: 1
  },
  list: {
    flex: 1
  },
  listContent: {
    flexGrow: 1
  },
  // OB-01 Splash
  splashPage: {
    backgroundColor: tokens.color.ink,
    flex: 1,
    position: "relative"
  },
  splashBg: {
    ...StyleSheet.absoluteFill,
    height: "100%",
    width: "100%"
  },
  splashScrim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: "rgba(15,23,42,0.48)",
    ...splashScrimGradient
  },
  splashSafe: {
    flex: 1,
    justifyContent: "flex-end"
  },
  splashContent: {
    alignItems: "center",
    gap: 14,
    paddingBottom: 32,
    paddingHorizontal: tokens.spacing.lg
  },
  obMark: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.18)",
    borderColor: "rgba(255,255,255,0.30)",
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    height: 64,
    justifyContent: "center",
    width: 64
  },
  obKicker: {
    backgroundColor: tokens.color.roamBlueLight,
    borderRadius: tokens.radius.pill,
    height: 3,
    width: 40
  },
  splashDestinations: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: 16,
    lineHeight: 22
  },
  obBig: {
    color: tokens.color.white,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.splash,
    letterSpacing: -1.2,
    lineHeight: 48,
    textAlign: "center",
    textTransform: "uppercase"
  },
  obBigAccent: {
    color: tokens.color.roamBlueLight
  },
  obTag: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: 15,
    letterSpacing: 3,
    textTransform: "uppercase"
  },
  dotsSpacer: {
    marginTop: 8
  },
  splashCta: {
    marginTop: 8,
    minHeight: 60
  },
  splashLoginHit: {
    minHeight: tokens.size.touchTarget,
    justifyContent: "center"
  },
  splashLoginPrompt: {
    color: tokens.color.white,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  splashLoginAction: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    textDecorationLine: "underline"
  },
  // Pagination dots
  dots: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6,
    justifyContent: "center"
  },
  dot: {
    borderRadius: tokens.radius.pill,
    height: 8,
    width: 8
  },
  dotLight: {
    backgroundColor: "rgba(255,255,255,0.4)"
  },
  dotLightActive: {
    backgroundColor: tokens.color.white,
    width: 28
  },
  dotDark: {
    backgroundColor: "rgba(148,163,184,0.55)"
  },
  dotDarkActive: {
    backgroundColor: tokens.color.roamBlue,
    width: 28
  },
  // OB-02..04 Intro slides
  introSafe: {
    backgroundColor: tokens.color.skyGround,
    flex: 1
  },
  skipRow: {
    alignItems: "flex-end",
    paddingHorizontal: tokens.spacing.md,
    paddingTop: 4
  },
  skipBtn: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: 12
  },
  skipSpacer: {
    height: 24
  },
  skipText: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.button
  },
  introBody: {
    gap: 18,
    paddingBottom: 16,
    paddingHorizontal: tokens.spacing.lg
  },
  obTitle: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.hero,
    letterSpacing: -0.9,
    lineHeight: 44,
    textAlign: "center",
    textTransform: "uppercase"
  },
  obTitleInk: {
    color: tokens.color.ink
  },
  obDesc: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.body,
    lineHeight: 22,
    textAlign: "center"
  },
  obArt: {
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.sheet,
    overflow: "hidden",
    position: "relative",
    width: "100%",
    ...tokens.shadow.hero
  },
  obArtImg: {
    height: "100%",
    width: "100%"
  },
  obArtScrim: {
    ...StyleSheet.absoluteFill,
    ...artScrimGradient
  },
  chipFloat: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    bottom: 14,
    flexDirection: "row",
    gap: 5,
    left: 14,
    minHeight: 28,
    paddingHorizontal: 12,
    paddingVertical: 5,
    position: "absolute"
  },
  chipFloatText: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.6,
    textTransform: "uppercase"
  },
  featuresList: {
    gap: 12
  },
  obFeat: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    flexDirection: "row",
    gap: 14,
    padding: tokens.spacing.md,
    ...tokens.shadow.card
  },
  featTile: {
    alignItems: "center",
    borderRadius: tokens.radius.sm,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  featCopy: {
    flex: 1,
    gap: 4
  },
  featTitle: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.meta,
    letterSpacing: 0.4,
    lineHeight: 18
  },
  featBody: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: 13.5,
    lineHeight: 20
  },
  dock: {
    gap: 12,
    paddingBottom: 20,
    paddingHorizontal: tokens.spacing.lg,
    paddingTop: 12
  }
});
