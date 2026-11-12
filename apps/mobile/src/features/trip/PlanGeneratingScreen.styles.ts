import { StyleSheet } from "react-native";
import { tokens } from "../../theme/tokens";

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
    fontSize: 20,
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
  stageText: {
    color: tokens.color.text,
    fontSize: 14,
    fontWeight: "600"
  },
  title: {
    color: tokens.color.text,
    fontSize: 22,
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
    gap: 8,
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
  stageDot: {
    backgroundColor: tokens.color.primary,
    borderRadius: 4,
    height: 8,
    width: 8
  },
  destinationCard: {
    backgroundColor: "#F0F4FF",
    borderColor: "#D9E2FF",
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
    color: "#334155",
    fontSize: 12,
    lineHeight: 18
  }
});
