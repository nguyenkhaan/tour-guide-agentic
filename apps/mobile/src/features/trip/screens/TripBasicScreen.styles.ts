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
    gap: 10
  },
  sectionTitle: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title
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
