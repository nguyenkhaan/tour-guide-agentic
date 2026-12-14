import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

const heroScrimGradient = {
  experimental_backgroundImage:
    "linear-gradient(to bottom, rgba(15,23,42,0.55) 0%, rgba(15,23,42,0) 35%, rgba(15,23,42,0) 55%, rgba(15,23,42,0.72) 100%)"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  root: {
    backgroundColor: tokens.color.card,
    flex: 1
  },
  keyboard: { flex: 1 },
  scrollContent: {
    flexGrow: 1
  },
  hero: {
    backgroundColor: tokens.color.ink,
    height: 324,
    overflow: "hidden",
    position: "relative"
  },
  heroCompact: {
    height: 264
  },
  heroImage: {
    ...StyleSheet.absoluteFill,
    height: "100%",
    width: "100%"
  },
  heroScrim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: "rgba(15,23,42,0.34)",
    ...heroScrimGradient
  },
  heroSafe: {
    flex: 1,
    justifyContent: "space-between",
    paddingBottom: 44,
    paddingHorizontal: tokens.spacing.lg
  },
  locationRow: {
    alignItems: "flex-end",
    paddingTop: 12
  },
  locationPill: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.20)",
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 5,
    minHeight: 28,
    paddingHorizontal: 12,
    paddingVertical: 5
  },
  locationText: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.6,
    textTransform: "uppercase"
  },
  brandBlock: {
    gap: 4,
    marginTop: "auto"
  },
  brandMark: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.20)",
    borderColor: "rgba(255,255,255,0.30)",
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    height: 48,
    justifyContent: "center",
    marginBottom: 12,
    width: 48
  },
  brandTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.displayBold,
    fontSize: tokens.type.display,
    letterSpacing: -0.3,
    lineHeight: 32
  },
  brandSubtitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  sheet: {
    backgroundColor: tokens.color.card,
    borderTopLeftRadius: tokens.radius.sheet,
    borderTopRightRadius: tokens.radius.sheet,
    flex: 1,
    gap: tokens.spacing.md,
    marginTop: -28,
    paddingBottom: 32,
    paddingHorizontal: tokens.spacing.lg,
    paddingTop: 28
  },
  sheetHeader: {
    gap: 4
  },
  sheetTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.displayBold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.2,
    lineHeight: 28
  },
  sheetSubtitle: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  successBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.verifiedWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    padding: 14
  },
  errorBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.alertWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    padding: 14
  },
  bannerCopy: {
    flex: 1,
    gap: 2
  },
  errorBannerTitle: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  bannerText: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 20
  },
  inputs: {
    gap: 14
  },
  forgotRow: {
    alignItems: "flex-end"
  },
  forgotHit: {
    justifyContent: "center",
    minHeight: 36
  },
  forgotLink: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  switchHit: {
    alignItems: "center",
    justifyContent: "center",
    marginTop: 4,
    minHeight: tokens.size.touchTarget
  },
  switchPrompt: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20,
    textAlign: "center"
  },
  switchAction: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold
  },
  demoAccount: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16,
    textAlign: "center"
  }
});
