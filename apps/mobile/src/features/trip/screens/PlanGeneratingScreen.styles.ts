import { StyleSheet } from "react-native";
import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: {
    gap: tokens.spacing.sm,
    marginTop: "auto",
    paddingBottom: tokens.spacing.md
  },
  content: {
    flex: 1,
    gap: tokens.spacing.md,
    padding: tokens.spacing.md
  },
  navTitle: {
    color: tokens.color.text,
    fontSize: tokens.type.heading,
    fontWeight: "700",
    textAlign: "center"
  },
  progressCard: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderRadius: tokens.radius.xl,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.lg
  },
  roundBadge: {
    backgroundColor: tokens.color.primarySoft,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 12,
    paddingVertical: 4
  },
  roundBadgeText: {
    color: tokens.color.primary,
    fontSize: 12,
    fontWeight: "700"
  },
  stageText: {
    color: tokens.color.text,
    fontSize: 14,
    fontWeight: "600"
  },
  title: {
    color: tokens.color.text,
    fontSize: tokens.type.heading,
    fontWeight: "800",
    textAlign: "center"
  },
  subtitle: {
    color: tokens.color.muted,
    fontSize: 14,
    lineHeight: 20,
    textAlign: "center"
  },
  stageList: {
    backgroundColor: tokens.color.surface,
    borderColor: tokens.color.border,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    gap: 10,
    padding: tokens.spacing.md
  },
  stageRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10
  },
  stageLabel: {
    color: tokens.color.text,
    flex: 1,
    fontSize: 13
  },
  stageLabelActive: {
    fontWeight: "700"
  },
  stageLabelDone: {
    color: tokens.color.success
  },
  stageLabelFailed: {
    color: tokens.color.danger,
    fontWeight: "700"
  },
  stageStatusPill: {
    color: tokens.color.muted,
    fontSize: tokens.type.caption,
    fontWeight: "600"
  },
  stageDot: {
    backgroundColor: tokens.color.border,
    borderRadius: 5,
    height: 10,
    width: 10
  },
  stageDotRunning: {
    backgroundColor: tokens.color.primary
  },
  stageDotCompleted: {
    backgroundColor: tokens.color.success
  },
  stageDotFailed: {
    backgroundColor: tokens.color.danger
  },
  destinationCard: {
    backgroundColor: tokens.color.infoSurface,
    borderColor: tokens.color.infoBorder,
    borderRadius: tokens.radius.md,
    borderWidth: 1,
    gap: 4,
    padding: 12
  },
  destinationTitle: {
    color: tokens.color.primary,
    fontSize: 13,
    fontWeight: "700"
  },
  destinationTip: {
    color: tokens.color.infoText,
    fontSize: 12,
    lineHeight: 18
  },
  tipHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm }
});
