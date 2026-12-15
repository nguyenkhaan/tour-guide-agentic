import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  screen: {
    backgroundColor: tokens.color.skyGround,
    flex: 1
  },
  keyboard: { flex: 1 },
  topbarWrap: {
    paddingHorizontal: tokens.spacing.md
  },
  body: {
    flexGrow: 1,
    gap: 20,
    paddingBottom: 24,
    paddingHorizontal: tokens.spacing.lg,
    paddingTop: 4
  },
  stepperBlock: {
    gap: 8
  },
  stepLabels: {
    flexDirection: "row",
    justifyContent: "space-between"
  },
  stepLabel: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16
  },
  stepLabelActive: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold
  },
  iconTile: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.md,
    height: 56,
    justifyContent: "center",
    width: 56
  },
  headingBlock: {
    gap: 8
  },
  headline: {
    color: tokens.color.ink,
    fontFamily: tokens.font.displayBold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.2,
    lineHeight: 28
  },
  description: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.body,
    lineHeight: 22
  },
  emailBold: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold
  },
  otpContainer: {
    position: "relative"
  },
  otpRow: {
    flexDirection: "row",
    gap: 8
  },
  otpCell: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    flex: 1,
    height: 56,
    justifyContent: "center"
  },
  otpCellActive: {
    borderColor: tokens.color.roamBlue,
    borderWidth: 2
  },
  otpDigit: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 19,
    lineHeight: 26
  },
  otpHiddenInput: {
    ...StyleSheet.absoluteFill,
    opacity: 0.01
  },
  resendRow: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    justifyContent: "space-between"
  },
  resendLeft: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap"
  },
  resendNote: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  link: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  linkDisabled: {
    color: tokens.color.slateFaint
  },
  inputs: {
    gap: 14
  },
  infoBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    padding: 14
  },
  infoBannerText: {
    color: tokens.color.slate,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 13,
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
  dock: {
    gap: 10,
    paddingBottom: 20,
    paddingHorizontal: tokens.spacing.lg,
    paddingTop: 12
  },
  dockHint: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16,
    textAlign: "center"
  },
  idlePrimary: {
    backgroundColor: tokens.color.mistTrack,
    borderColor: tokens.color.mistTrack,
    elevation: 0,
    shadowOpacity: 0
  }
});
