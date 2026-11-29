import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: {
    gap: tokens.spacing.sm,
    marginTop: tokens.spacing.sm,
    paddingBottom: tokens.spacing.md
  },
  addInterestBtn: {
    marginBottom: 2
  },
  addInterestField: {
    flex: 1
  },
  addInterestRow: {
    alignItems: "flex-end",
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  changeDestBtn: {
    alignItems: "center",
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    paddingHorizontal: tokens.spacing.xs
  },
  changeDestText: {
    color: tokens.color.primary,
    fontSize: 13,
    fontWeight: "700"
  },
  chips: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.sm
  },
  content: {
    flex: 1,
    gap: tokens.spacing.md
  },
  dateInput: {
    alignItems: "flex-end",
    flexDirection: "row",
    gap: tokens.spacing.sm
  },
  destinationBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 5,
    paddingHorizontal: tokens.spacing.sm,
    paddingVertical: 4
  },
  destinationBadgeText: {
    color: tokens.color.primary,
    fontSize: 12,
    fontWeight: "700"
  },
  destinationCard: {
    backgroundColor: tokens.color.subtle,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    gap: tokens.spacing.xs,
    padding: tokens.spacing.md
  },
  destinationDetail: {
    color: tokens.color.muted,
    fontSize: 13
  },
  destinationName: {
    color: tokens.color.text,
    fontSize: tokens.type.heading,
    fontWeight: "800"
  },
  destinationTopRow: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between"
  },
  errorBanner: {
    backgroundColor: tokens.color.dangerSurface,
    borderColor: tokens.color.dangerBorder,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    padding: tokens.spacing.sm
  },
  errorBannerText: {
    color: tokens.color.danger,
    fontSize: 13
  },
  fieldContent: {
    flex: 1
  },
  header: {
    alignItems: "center",
    flexDirection: "row",
    marginHorizontal: -tokens.spacing.sm,
    marginTop: -tokens.spacing.sm
  },
  headerSpacer: {
    width: tokens.size.touchTarget
  },
  helper: {
    color: tokens.color.muted,
    fontSize: 13
  },
  navTitle: {
    color: tokens.color.text,
    flex: 1,
    fontSize: tokens.type.heading,
    fontWeight: "600",
    textAlign: "center"
  },
  sectionCard: {
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.md
  },
  sectionHeaderRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.xs
  },
  sectionTitle: {
    color: tokens.color.text,
    fontSize: tokens.type.title,
    fontWeight: "800"
  },
  stack: {
    gap: tokens.spacing.sm
  },
  subSectionLabel: {
    color: tokens.color.text,
    fontSize: 14,
    fontWeight: "700",
    marginTop: tokens.spacing.xs
  },
  subSectionRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.xs,
    marginTop: tokens.spacing.xs
  },
  subtitle: {
    color: tokens.color.muted,
    fontSize: 14,
    lineHeight: 20
  },
  successBanner: {
    backgroundColor: tokens.color.successSurface,
    borderColor: tokens.color.successBorder,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    padding: tokens.spacing.sm
  },
  successBannerText: {
    color: tokens.color.success,
    fontSize: 13,
    fontWeight: "600"
  },
  title: {
    color: tokens.color.text,
    fontSize: tokens.type.display,
    fontWeight: "800",
    marginTop: tokens.spacing.sm
  }
});
