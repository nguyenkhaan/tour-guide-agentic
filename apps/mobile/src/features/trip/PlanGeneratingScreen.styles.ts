import { StyleSheet } from "react-native";
import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  action: { marginTop: "auto" },
  content: {
    flex: 1,
    gap: tokens.spacing.md,
    padding: tokens.spacing.md
  },
  indicator: {
    backgroundColor: tokens.color.primary,
    borderRadius: tokens.radius.pill,
    height: "100%"
  },
  navTitle: {
    color: tokens.color.text,
    fontSize: 20,
    fontWeight: "700",
    textAlign: "center"
  },
  percent: {
    color: tokens.color.primary,
    fontSize: 34,
    fontWeight: "800"
  },
  progressCard: {
    alignItems: "center",
    backgroundColor: tokens.color.subtle,
    borderRadius: tokens.radius.xl,
    gap: tokens.spacing.sm,
    padding: tokens.spacing.lg
  },
  stage: {
    alignItems: "center",
    borderRadius: tokens.radius.md,
    flexDirection: "row",
    gap: tokens.spacing.sm,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: 10
  },
  stageActive: {
    backgroundColor: tokens.color.primarySoft
  },
  stageList: {
    gap: 4
  },
  stageText: {
    color: tokens.color.text,
    flex: 1,
    fontSize: 14,
    lineHeight: 20
  },
  stageTextActive: {
    fontWeight: "700",
    color: tokens.color.primary
  },
  subtitle: {
    color: tokens.color.muted,
    fontSize: 14,
    lineHeight: 20,
    textAlign: "center"
  },
  title: {
    color: tokens.color.text,
    fontSize: 22,
    fontWeight: "800",
    textAlign: "center"
  },
  track: {
    backgroundColor: tokens.color.border,
    borderRadius: tokens.radius.pill,
    height: 8,
    overflow: "hidden",
    width: "100%"
  },
  tipBox: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    backgroundColor: "#FFFBEB",
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: "#FDE68A",
    marginTop: 6
  },
  tipTextCol: {
    flex: 1,
    gap: 2
  },
  tipTitle: {
    fontSize: 12,
    fontWeight: "700",
    color: "#B45309"
  },
  tipContent: {
    fontSize: 12,
    color: "#92400E",
    lineHeight: 18
  }
});
