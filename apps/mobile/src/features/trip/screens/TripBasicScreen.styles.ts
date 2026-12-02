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
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    justifyContent: "center",
    minHeight: 36,
    paddingHorizontal: 12,
    paddingVertical: 6
  },
  changeDestText: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: 12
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
    borderRadius: tokens.radius.listItem,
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
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small
  },
  destinationName: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 17
  },
  divider: {
    backgroundColor: tokens.color.line,
    height: 1
  },
  errorBanner: {
    backgroundColor: tokens.color.redSoft,
    borderRadius: tokens.radius.alert,
    padding: 14
  },
  errorBannerText: {
    color: tokens.color.redDark,
    fontFamily: tokens.font.medium,
    fontSize: 13
  },
  fieldContent: { flex: 1 },
  heroHeadline: {
    color: tokens.color.ink,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.display,
    letterSpacing: -0.6,
    lineHeight: 36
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
    borderRadius: tokens.radius.xl,
    gap: 12,
    padding: 18,
    ...tokens.shadow.card
  },
  sectionHeaderRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10
  },
  sectionTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title
  },
  segBar: {
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    padding: 4
  },
  segItem: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    flex: 1,
    flexDirection: "row",
    gap: 5,
    justifyContent: "center",
    minHeight: 40,
    paddingHorizontal: 8,
    paddingVertical: 8
  },
  segItemActive: {
    backgroundColor: tokens.color.card,
    ...tokens.shadow.card
  },
  segText: {
    color: tokens.color.muted,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  segTextActive: {
    color: tokens.color.ink
  },
  stack: { gap: 10 },
  subSectionLabel: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: 13.5,
    marginTop: 4
  },
  subSectionRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6,
    marginTop: 4
  },
  subtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 21,
    marginTop: -8
  },
  successBanner: {
    backgroundColor: tokens.color.greenSoft,
    borderRadius: tokens.radius.alert,
    padding: 14
  },
  successBannerText: {
    color: tokens.color.greenDark,
    fontFamily: tokens.font.semibold,
    fontSize: 13
  }
});
