import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  appleLogo: { tintColor: tokens.color.white },
  backgroundImage: {
    bottom: 0,
    height: "100%",
    left: 0,
    position: "absolute",
    right: 0,
    top: 0,
    width: "100%"
  },
  brandBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    height: 36,
    justifyContent: "center",
    width: 36
  },
  brandLabel: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 15
  },
  brandLockup: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8
  },
  cardSubtitle: {
    color: "rgba(255,255,255,0.85)",
    fontFamily: tokens.font.regular,
    fontSize: 13,
    marginBottom: 10,
    marginTop: 4
  },
  cardTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 20
  },
  column: {
    alignSelf: "center",
    flexGrow: 1,
    maxWidth: 440,
    paddingBottom: 14,
    paddingHorizontal: 14,
    paddingTop: 10,
    width: "100%"
  },
  demoAccountBox: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.12)",
    borderColor: tokens.color.glassDivider,
    borderRadius: 12,
    borderWidth: 1,
    gap: 2,
    marginTop: 14,
    paddingHorizontal: 12,
    paddingVertical: 10
  },
  demoAccountText: {
    color: "rgba(255,255,255,0.92)",
    fontFamily: tokens.font.medium,
    fontSize: 12,
    lineHeight: 18,
    textAlign: "center"
  },
  dividerLine: {
    backgroundColor: tokens.color.glassDivider,
    flex: 1,
    height: 1
  },
  dividerRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10,
    marginBottom: 12,
    marginTop: 14
  },
  dividerText: {
    color: "rgba(255,255,255,0.8)",
    fontFamily: tokens.font.regular,
    fontSize: 12
  },
  errorBanner: {
    backgroundColor: "rgba(168,48,48,0.88)",
    borderColor: tokens.color.glassErrorBorder,
    borderRadius: 14,
    borderWidth: 1,
    marginBottom: 12,
    padding: 10
  },
  errorBannerText: {
    color: tokens.color.white,
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    lineHeight: 18
  },
  forgotLink: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 13
  },
  glassCard: {
    borderRadius: tokens.radius.sheet,
    marginTop: "auto",
    paddingBottom: 18,
    paddingHorizontal: 18,
    paddingTop: 22
  },
  heroTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.hero,
    letterSpacing: -0.6,
    lineHeight: 38
  },
  heroTitleBold: {
    fontFamily: tokens.font.extrabold
  },
  heroWrap: {
    marginBottom: 20,
    marginHorizontal: 6,
    marginTop: 26
  },
  inputs: {
    gap: 6
  },
  keyboard: { flex: 1 },
  linkHit: {
    justifyContent: "center",
    minHeight: 40
  },
  linksRow: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    justifyContent: "space-between",
    marginBottom: 12,
    marginTop: 8,
    paddingHorizontal: 4
  },
  locationPill: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 6
  },
  locationText: {
    color: tokens.color.white,
    fontFamily: tokens.font.semibold,
    fontSize: 12
  },
  root: {
    backgroundColor: tokens.color.photoFallback,
    flex: 1
  },
  safeArea: { flex: 1 },
  scrim: {
    backgroundColor: tokens.color.photoScrim,
    bottom: 0,
    left: 0,
    position: "absolute",
    right: 0,
    top: 0
  },
  scrollContent: {
    flexGrow: 1
  },
  socialButton: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    height: 48,
    justifyContent: "center",
    width: "100%"
  },
  socialLogo: {
    height: 20,
    width: 20
  },
  socialPress: {
    flex: 1
  },
  socialPressed: {
    opacity: 0.85
  },
  socialRow: {
    flexDirection: "row",
    gap: 10
  },
  successBanner: {
    backgroundColor: tokens.color.greenSoft,
    borderRadius: 16,
    marginBottom: 10,
    padding: 12
  },
  successText: {
    color: tokens.color.greenDark,
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    lineHeight: 18
  },
  switchAction: {
    color: tokens.color.lime,
    fontFamily: tokens.font.bold
  },
  switchPrompt: {
    color: "rgba(255,255,255,0.9)",
    fontFamily: tokens.font.regular,
    fontSize: 13
  },
  topBar: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: 6
  }
});
