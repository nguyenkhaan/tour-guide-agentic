import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

const heroScrimGradient = {
  experimental_backgroundImage:
    "linear-gradient(to bottom, rgba(15,23,42,0.55) 0%, rgba(15,23,42,0) 40%, rgba(15,23,42,0.72) 100%)"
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
    height: 196,
    overflow: "hidden",
    position: "relative"
  },
  heroImage: {
    ...StyleSheet.absoluteFill,
    height: "100%",
    width: "100%"
  },
  heroScrim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: "rgba(15,23,42,0.32)",
    ...heroScrimGradient
  },
  heroSafe: {
    paddingHorizontal: tokens.spacing.ms,
    paddingTop: 8
  },
  backHit: {
    alignItems: "center",
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  backCircle: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.18)",
    borderColor: "rgba(255,255,255,0.28)",
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    height: 40,
    justifyContent: "center",
    width: 40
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
  errorBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.alertWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    padding: 14
  },
  errorBannerText: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 20
  },
  inputs: {
    gap: 14
  },
  termsRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    minHeight: tokens.size.touchTarget,
    paddingVertical: 4
  },
  checkbox: {
    alignItems: "center",
    borderColor: tokens.color.slateFaint,
    borderRadius: tokens.radius.xs,
    borderWidth: 2,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  checkboxChecked: {
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.roamBlue
  },
  termsText: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 20
  },
  termsLink: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold
  },
  termsHint: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16,
    marginTop: -8
  },
  switchHit: {
    alignItems: "center",
    justifyContent: "center",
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
  legalBackdrop: {
    flex: 1,
    backgroundColor: "rgba(18, 25, 22, 0.55)",
    justifyContent: "center",
    padding: 20
  },
  legalCard: {
    backgroundColor: tokens.color.white,
    borderRadius: 20,
    padding: 20,
    maxHeight: "80%",
    gap: 14
  },
  legalHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 12
  },
  legalTitle: {
    flex: 1,
    fontSize: 18,
    fontFamily: tokens.font.bold,
    color: tokens.color.ink
  },
  legalScroll: {
    maxHeight: 320
  },
  legalBody: {
    fontSize: 14,
    lineHeight: 21,
    color: tokens.color.inkSoft,
    marginBottom: 10
  }
});
