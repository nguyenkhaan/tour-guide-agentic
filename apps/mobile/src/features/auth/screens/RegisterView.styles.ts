import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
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
  cardTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 20,
    marginBottom: 8
  },
  checkbox: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.22)",
    borderColor: "rgba(255,255,255,0.55)",
    borderRadius: 7,
    borderWidth: 1.5,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  checkboxChecked: {
    backgroundColor: tokens.color.lime,
    borderColor: tokens.color.lime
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
  errorBanner: {
    backgroundColor: "rgba(168,48,48,0.88)",
    borderColor: tokens.color.glassErrorBorder,
    borderRadius: 14,
    borderWidth: 1,
    marginBottom: 10,
    padding: 10
  },
  errorBannerText: {
    color: tokens.color.white,
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    lineHeight: 18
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
    fontSize: tokens.type.display,
    letterSpacing: -0.6,
    lineHeight: 36
  },
  heroTitleBold: {
    fontFamily: tokens.font.extrabold
  },
  heroWrap: {
    marginBottom: 18,
    marginHorizontal: 6,
    marginTop: 22
  },
  inputs: {
    gap: 4
  },
  keyboard: { flex: 1 },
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
  scrollContent: { flexGrow: 1 },
  switchAction: {
    color: tokens.color.lime,
    fontFamily: tokens.font.bold
  },
  switchPrompt: {
    color: "rgba(255,255,255,0.92)",
    fontFamily: tokens.font.regular,
    fontSize: 13,
    textAlign: "center"
  },
  switchWrap: {
    alignItems: "center",
    justifyContent: "center",
    marginTop: 10,
    minHeight: 36
  },
  termsBold: {
    fontFamily: tokens.font.bold
  },
  termsHint: {
    color: tokens.color.glassErrorText,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5,
    marginBottom: 8
  },
  termsRow: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 10,
    marginBottom: 12,
    marginHorizontal: 2,
    marginTop: 12
  },
  termsText: {
    color: "rgba(255,255,255,0.92)",
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: 12.5,
    lineHeight: 18
  },
  topBar: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: 6
  }
});
