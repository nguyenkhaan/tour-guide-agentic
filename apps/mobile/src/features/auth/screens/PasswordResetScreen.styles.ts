import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  backLoginLink: {
    color: tokens.color.lime,
    fontFamily: tokens.font.bold,
    fontSize: 13
  },
  backLoginWrap: {
    alignItems: "center",
    justifyContent: "center",
    marginTop: 12,
    minHeight: 36
  },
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
  cardIcon: {
    alignItems: "center",
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    height: 48,
    justifyContent: "center",
    marginBottom: 12,
    width: 48
  },
  errorBanner: {
    backgroundColor: "rgba(168,48,48,0.88)",
    borderColor: tokens.color.glassErrorBorder,
    borderRadius: 14,
    borderWidth: 1,
    marginTop: 10,
    padding: 10
  },
  errorBannerText: {
    color: tokens.color.white,
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    lineHeight: 18
  },
  formSection: {
    gap: 14,
    marginTop: 16
  },
  glassBackBtn: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  glassBackWrap: {
    alignSelf: "flex-start",
    marginBottom: 18
  },
  glassCard: {
    borderRadius: tokens.radius.sheet,
    marginTop: "auto",
    paddingBottom: 18,
    paddingHorizontal: 18,
    paddingTop: 22
  },
  glassCardSubtitle: {
    color: "rgba(255,255,255,0.85)",
    fontFamily: tokens.font.regular,
    fontSize: 13,
    marginBottom: 12,
    marginTop: 4
  },
  glassCardTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 20
  },
  glassColumn: {
    alignSelf: "center",
    flexGrow: 1,
    maxWidth: 440,
    paddingBottom: 14,
    paddingHorizontal: 14,
    paddingTop: 10,
    width: "100%"
  },
  glassHeroTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.hero,
    letterSpacing: -0.6,
    lineHeight: 38
  },
  glassHeroTitleBold: {
    fontFamily: tokens.font.extrabold
  },
  glassHeroWrap: {
    marginBottom: 20,
    marginHorizontal: 6,
    marginTop: 24
  },
  glassRoot: {
    backgroundColor: tokens.color.photoFallback,
    flex: 1
  },
  glassSubmit: {
    marginTop: 14
  },
  infoNoteRow: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 10,
    marginTop: 14,
    paddingHorizontal: 4
  },
  infoNoteText: {
    color: "rgba(255,255,255,0.88)",
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: 12.5,
    lineHeight: 18
  },
  ivoryEmailLine: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  ivoryError: {
    color: tokens.color.red,
    fontFamily: tokens.font.semibold,
    fontSize: 13,
    lineHeight: 18
  },
  ivoryScreen: {
    paddingHorizontal: 20,
    paddingTop: 12
  },
  ivoryTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.display,
    letterSpacing: -0.6,
    marginTop: 4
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
  otpCell: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.input,
    borderWidth: 1.5,
    flex: 1,
    height: 58,
    justifyContent: "center"
  },
  otpCellActive: {
    borderColor: tokens.color.ink
  },
  otpContainer: {
    position: "relative"
  },
  otpDigit: {
    color: tokens.color.ink,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 22
  },
  otpHiddenInput: {
    bottom: 0,
    color: "transparent",
    fontSize: 22,
    left: 0,
    opacity: 0.02,
    position: "absolute",
    right: 0,
    top: 0
  },
  otpRow: {
    flexDirection: "row",
    gap: 8
  },
  progressWrap: {
    flex: 1
  },
  resendNote: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small,
    lineHeight: 18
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
  stepsHeader: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
    marginBottom: 22
  },
  topBar: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: 6
  },
  ivoryTitleBold: { fontFamily: tokens.font.extrabold },
  resendRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", marginBottom: 26, marginTop: 12 },
  resendLink: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.small },
  resendLinkDisabled: { color: tokens.color.muted },
  sectionTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.title, letterSpacing: -0.2, marginBottom: 12 },
  submitButton: { marginTop: 12 },
  submitButtonIdle: { backgroundColor: tokens.color.disabled },
  changeEmail: { alignItems: "center", alignSelf: "center", minHeight: 44, justifyContent: "center" },
  changeEmailText: { color: tokens.color.muted, fontFamily: tokens.font.semibold, fontSize: 13 }
});
