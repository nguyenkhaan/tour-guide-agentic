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
    padding: 20
  },
  destinationCard: {
    backgroundColor: tokens.color.limeSoft,
    borderRadius: tokens.radius.alert,
    gap: 4,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  destinationTip: {
    color: tokens.color.limeInk,
    fontFamily: tokens.font.regular,
    fontSize: 12.5,
    lineHeight: 18
  },
  destinationTitle: {
    color: tokens.color.limeInk,
    fontFamily: tokens.font.bold,
    fontSize: 13
  },
  heroCenter: {
    alignItems: "center",
    gap: 10,
    paddingVertical: 6
  },
  navTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 18
  },
  ringAccentDot: {
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    height: 20,
    position: "absolute",
    right: 6,
    top: 10,
    width: 20
  },
  ringInner: {
    alignItems: "center",
    backgroundColor: tokens.color.green,
    borderRadius: tokens.radius.pill,
    height: 86,
    justifyContent: "center",
    width: 86
  },
  ringMiddle: {
    alignItems: "center",
    backgroundColor: "#CFE0D3",
    borderRadius: tokens.radius.pill,
    height: 132,
    justifyContent: "center",
    width: 132
  },
  ringOuter: {
    alignItems: "center",
    backgroundColor: tokens.color.greenSoft,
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
    paddingHorizontal: 12,
    paddingVertical: 6,
    ...tokens.shadow.card
  },
  roundBadgeText: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: 12
  },
  roundBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  roundDot: {
    backgroundColor: tokens.color.green,
    borderRadius: 4,
    height: 7,
    width: 7
  },
  stageLabel: {
    color: tokens.color.faint,
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: 13.5,
    lineHeight: 19
  },
  stageLabelActive: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold
  },
  stageLabelDone: {
    color: tokens.color.ink,
    fontFamily: tokens.font.medium
  },
  stageLabelFailed: {
    color: tokens.color.red,
    fontFamily: tokens.font.bold
  },
  stageList: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 12,
    padding: 18,
    ...tokens.shadow.card
  },
  stageRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10
  },
  stageStatusPill: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 10.5,
    letterSpacing: 0.6,
    textTransform: "uppercase"
  },
  stageStatusRunning: {
    color: tokens.color.limeInk
  },
  stageText: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 12
  },
  stepCircle: {
    alignItems: "center",
    borderColor: tokens.color.faint,
    borderRadius: tokens.radius.pill,
    borderWidth: 1.5,
    height: 24,
    justifyContent: "center",
    width: 24
  },
  stepCircleDone: {
    backgroundColor: tokens.color.ink,
    borderColor: tokens.color.ink
  },
  stepCircleFailed: {
    backgroundColor: tokens.color.red,
    borderColor: tokens.color.red
  },
  stepCircleRunning: {
    backgroundColor: tokens.color.lime,
    borderColor: tokens.color.lime
  },
  subtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: 13.5,
    lineHeight: 20,
    textAlign: "center"
  },
  tipHeader: { alignItems: "center", flexDirection: "row", gap: 8 },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 18,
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
    color: tokens.color.green,
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    lineHeight: 20,
    textAlign: "center"
  }
});
