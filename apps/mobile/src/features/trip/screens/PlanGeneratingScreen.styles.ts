import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

const orbGradient = {
  experimental_backgroundImage: "radial-gradient(circle at 35% 30%, #60A5FA, #2563EB 60%, #1D4ED8)"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  content: {
    flexGrow: 1,
    gap: 18,
    paddingBottom: 24,
    paddingHorizontal: tokens.spacing.lg,
    paddingTop: 10
  },
  topBar: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between"
  },
  roundBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  topTitleWrap: {
    alignItems: "center",
    flex: 1,
    gap: 2
  },
  navTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 16
  },
  topSubMeta: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.semibold,
    fontSize: 11.5
  },
  topBarSpacer: {
    height: 44,
    width: 44
  },
  // `.gen-orb` matching 03-plan.html PLAN-06
  heroCenter: {
    alignItems: "center",
    gap: 8,
    paddingTop: 4
  },
  orbHaloOuter: {
    alignItems: "center",
    backgroundColor: "rgba(239, 246, 255, 0.7)",
    borderRadius: 94,
    height: 188,
    justifyContent: "center",
    marginBottom: 8,
    width: 188
  },
  orbHaloInner: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: 80,
    height: 160,
    justifyContent: "center",
    width: 160
  },
  orbCore: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlue,
    borderRadius: 66,
    height: 132,
    justifyContent: "center",
    width: 132,
    ...tokens.shadow.cta,
    ...orbGradient
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.4,
    textAlign: "center"
  },
  subtitle: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: 14,
    lineHeight: 21,
    textAlign: "center"
  },
  elapsedText: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.monoMedium,
    fontSize: 12
  },
  // Vertical 5-step `.tl` card matching 03-plan.html PLAN-06
  timelineCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    padding: 20,
    ...tokens.shadow.card
  },
  tlItem: {
    flexDirection: "row",
    gap: 14,
    minHeight: 48
  },
  tlLeftCol: {
    alignItems: "center",
    width: 32
  },
  tlConnector: {
    backgroundColor: tokens.color.mistTrack,
    flex: 1,
    marginVertical: 4,
    width: 2
  },
  tlConnectorDone: {
    backgroundColor: tokens.color.verifiedGreen
  },
  tlDot: {
    alignItems: "center",
    backgroundColor: tokens.color.mist,
    borderRadius: 16,
    height: 32,
    justifyContent: "center",
    width: 32
  },
  tlDotDone: {
    backgroundColor: tokens.color.verifiedGreen
  },
  tlDotRun: {
    backgroundColor: tokens.color.roamBlue,
    ...tokens.shadow.cta
  },
  tlDotFail: {
    backgroundColor: tokens.color.alertRed
  },
  tlRightCol: {
    flex: 1,
    gap: 2,
    paddingBottom: 16,
    paddingTop: 4
  },
  tlRightColLast: {
    paddingBottom: 0
  },
  stageLabel: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    lineHeight: 20
  },
  stageLabelActive: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold
  },
  stageLabelDone: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold
  },
  stageLabelFailed: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.bold
  },
  stageSub: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: 12
  },
  stageSubRun: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.semibold
  },
  stageSubFail: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.semibold
  },
  // `.banner.info` matching 03-plan.html PLAN-06
  infoBanner: {
    alignItems: "flex-start",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  infoBannerCopy: {
    flex: 1,
    gap: 4
  },
  waitingMessage: {
    color: tokens.color.roamBlueDeep,
    fontFamily: tokens.font.semibold,
    fontSize: 13.5,
    lineHeight: 19
  },
  tipText: {
    color: tokens.color.slate,
    fontFamily: tokens.font.regular,
    fontSize: 12.5,
    lineHeight: 18
  },
  dock: {
    backgroundColor: tokens.color.skyGround,
    borderTopColor: tokens.color.mist,
    borderTopWidth: 1,
    gap: 8,
    paddingBottom: 14,
    paddingHorizontal: tokens.spacing.lg,
    paddingTop: 12
  },
  dockTextBtn: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: 42
  },
  dockTextBtnLabel: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: 14.5
  }
});
