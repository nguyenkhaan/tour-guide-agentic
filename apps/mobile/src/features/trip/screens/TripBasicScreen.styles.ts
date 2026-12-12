import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: {
    gap: 10,
    marginTop: tokens.spacing.xs,
    paddingBottom: tokens.spacing.md
  },
  addInterestBtn: { marginBottom: 4 },
  addInterestField: { flex: 1 },
  addInterestRow: {
    alignItems: "flex-end",
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  changeDestBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.lagoonWash,
    borderRadius: tokens.radius.pill,
    justifyContent: "center",
    minHeight: 36,
    paddingHorizontal: 14,
    paddingVertical: 6
  },
  changeDestText: {
    color: tokens.color.lagoonInk,
    fontFamily: tokens.font.bold,
    fontSize: 12.5
  },
  chips: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8
  },
  content: {
    flex: 1,
    gap: 16
  },
  dateInput: {
    alignItems: "flex-end",
    flexDirection: "row",
    gap: 10
  },
  destinationCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexDirection: "row",
    gap: 14,
    paddingHorizontal: 16,
    paddingVertical: 14,
    ...tokens.shadow.card
  },
  destinationCopy: {
    flex: 1,
    gap: 2,
    minWidth: 0
  },
  destinationDetail: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption
  },
  destinationName: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 17
  },
  divider: {
    backgroundColor: tokens.color.mist,
    height: 1
  },
  errorBanner: {
    backgroundColor: tokens.color.alertWash,
    borderRadius: tokens.radius.lg,
    padding: 14
  },
  errorBannerText: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.medium,
    fontSize: 13
  },
  fieldContent: { flex: 1 },
  heroHeadline: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.display,
    letterSpacing: -0.75,
    lineHeight: 38
  },
  heroHeadlineBold: {
    fontFamily: tokens.font.extrabold
  },
  pillStack: {
    gap: 8
  },
  progressWrap: {
    marginBottom: 14
  },
  sectionCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.sheet,
    gap: 12,
    padding: tokens.spacing.ml,
    ...tokens.shadow.card
  },
  sectionHeaderRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8
  },
  sectionTitle: {
    color: tokens.color.slateMuted,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.8,
    textTransform: "uppercase"
  },
  topBar: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 12
  },
  backBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  topSpacer: { width: 44 },
  tripPill: {
    alignItems: "center",
    backgroundColor: tokens.color.lagoonWash,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    height: 34,
    paddingHorizontal: 14
  },
  tripPillText: {
    color: tokens.color.lagoonInk,
    fontFamily: tokens.font.bold,
    fontSize: 13
  },
  dayCountPill: {
    backgroundColor: tokens.color.lagoonWash,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 3
  },
  dayCountPillText: {
    color: tokens.color.lagoonInk,
    fontFamily: tokens.font.bold,
    fontSize: 11.5
  },
  paceRow: {
    alignItems: "center",
    backgroundColor: tokens.color.skyGround,
    borderColor: "transparent",
    borderRadius: tokens.radius.lg,
    borderWidth: 1.5,
    flexDirection: "row",
    justifyContent: "space-between",
    minHeight: 52,
    paddingHorizontal: 16,
    paddingVertical: 12
  },
  paceRowOn: {
    backgroundColor: tokens.color.lagoonWash,
    borderColor: tokens.color.lagoon
  },
  paceText: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: 15
  },
  paceTextOn: {
    color: tokens.color.lagoonInk,
    fontFamily: tokens.font.bold
  },
  paceRadio: {
    alignItems: "center",
    borderColor: tokens.color.slateFaint,
    borderRadius: 11,
    borderWidth: 2,
    height: 22,
    justifyContent: "center",
    width: 22
  },
  paceRadioOn: {
    borderColor: tokens.color.lagoon
  },
  paceRadioDot: {
    backgroundColor: tokens.color.lagoon,
    borderRadius: 6,
    height: 11,
    width: 11
  },
  interestChip: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 6,
    minHeight: 38,
    paddingHorizontal: 14,
    paddingVertical: 7
  },
  interestChipOn: {
    backgroundColor: tokens.color.lagoonWash,
    borderColor: tokens.color.lagoon
  },
  interestChipDashed: {
    borderStyle: "dashed"
  },
  interestChipText: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: 13
  },
  interestChipTextOn: {
    color: tokens.color.lagoonInk,
    fontFamily: tokens.font.bold
  },
  fieldLabel: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: 13.5,
    marginBottom: 4
  },
  budgetInputRow: {
    alignItems: "center",
    backgroundColor: tokens.color.skyGround,
    borderColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    minHeight: 52,
    paddingHorizontal: 16
  },
  budgetInput: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.semibold,
    fontSize: 15,
    paddingVertical: 10
  },
  budgetUnit: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 12.5,
    marginLeft: 8
  },
  budgetHint: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.regular,
    fontSize: 12,
    lineHeight: 17,
    marginTop: 4
  },
  segBar: {
    backgroundColor: "rgba(226,232,240,0.6)",
    borderRadius: tokens.radius.md,
    flexDirection: "row",
    gap: 4,
    padding: 6
  },
  segItem: {
    alignItems: "center",
    borderRadius: tokens.radius.sm,
    flex: 1,
    flexDirection: "row",
    gap: 5,
    justifyContent: "center",
    minHeight: 40,
    paddingHorizontal: 8,
    paddingVertical: 8
  },
  segItemActive: {
    backgroundColor: tokens.color.roamBlue,
    ...tokens.shadow.card
  },
  segText: {
    color: tokens.color.slate,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  segTextActive: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold
  },
  stack: { gap: 10 },
  subSectionLabel: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: 14,
    marginTop: 4
  },
  subSectionRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6,
    marginTop: 4
  },
  subtitle: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20,
    marginTop: -6
  },
  successBanner: {
    backgroundColor: tokens.color.verifiedWash,
    borderRadius: tokens.radius.lg,
    padding: 14
  },
  successBannerText: {
    color: tokens.color.verifiedGreen,
    fontFamily: tokens.font.semibold,
    fontSize: 13
  }
});
