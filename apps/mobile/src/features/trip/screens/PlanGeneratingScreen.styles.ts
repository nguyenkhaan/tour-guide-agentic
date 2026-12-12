import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: {
    gap: 10,
    marginTop: "auto",
    paddingBottom: tokens.spacing.md,
    paddingTop: 8
  },
  content: {
    flexGrow: 1,
    gap: 16,
    padding: tokens.spacing.lg
  },
  destinationCard: {
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.lg,
    gap: 4,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  destinationTip: {
    color: tokens.color.roamBlueDeep,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 19
  },
  destinationTitle: {
    color: tokens.color.roamBlueDeep,
    fontFamily: tokens.font.bold,
    fontSize: 13.5
  },
  heroCenter: {
    alignItems: "center",
    gap: 10,
    paddingVertical: 6
  },
  navTitle: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.subtitle
  },
  ringAccentDot: {
    backgroundColor: tokens.color.roamBlueLight,
    borderRadius: tokens.radius.pill,
    height: 18,
    position: "absolute",
    right: 8,
    top: 12,
    width: 18
  },
  ringInner: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.pill,
    height: 86,
    justifyContent: "center",
    width: 86,
    ...tokens.shadow.cta
  },
  ringMiddle: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueTint,
    borderRadius: tokens.radius.pill,
    height: 132,
    justifyContent: "center",
    width: 132
  },
  ringOuter: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.pill,
    height: 176,
    justifyContent: "center",
    marginVertical: 6,
    position: "relative",
    width: 176
  },
  roundBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 7,
    paddingHorizontal: 14,
    paddingVertical: 6,
    ...tokens.shadow.card
  },
  roundBadgeText: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 12
  },
  roundBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.hairline
  },
  roundDot: {
    backgroundColor: tokens.color.roamBlue,
    borderRadius: 4,
    height: 8,
    width: 8
  },
  stageLabel: {
    color: tokens.color.slateMuted,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: 14,
    lineHeight: 20
  },
  stageLabelActive: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold
  },
  stageLabelDone: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold
  },
  stageLabelFailed: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.bold
  },
  stageList: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.sheet,
    gap: 14,
    padding: tokens.spacing.ml,
    ...tokens.shadow.card
  },
  stageRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12
  },
  stageStatusPill: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 11,
    letterSpacing: 0.6,
    textTransform: "uppercase"
  },
  stageStatusRunning: {
    color: tokens.color.roamBlue
  },
  stageText: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.monoMedium,
    fontSize: 12
  },
  stepCircle: {
    alignItems: "center",
    backgroundColor: tokens.color.mist,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    height: 28,
    justifyContent: "center",
    width: 28
  },
  stepCircleDone: {
    backgroundColor: tokens.color.verifiedWash,
    borderColor: tokens.color.verifiedGreen
  },
  stepCircleFailed: {
    backgroundColor: tokens.color.alertWash,
    borderColor: tokens.color.alertRed
  },
  stepCircleRunning: {
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.roamBlue
  },
  subtitle: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: 14,
    lineHeight: 21,
    textAlign: "center"
  },
  tipHeader: { alignItems: "center", flexDirection: "row", gap: 8 },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.4,
    textAlign: "center"
  },
  topBar: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12
  },
  topBarSpacer: {
    height: 44,
    width: 44
  },
  topTitleWrap: {
    alignItems: "center",
    flex: 1,
    gap: 2
  },
  waitingMessage: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: 14,
    lineHeight: 20,
    textAlign: "center"
  }
});
