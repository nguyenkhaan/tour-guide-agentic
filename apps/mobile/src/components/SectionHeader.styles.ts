import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "baseline", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between" },
  spaced: { marginBottom: tokens.spacing.ms, marginTop: tokens.spacing.lg },
  titleRow: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: tokens.spacing.sm },
  title: {
    color: tokens.color.inkSoft,
    flexShrink: 1,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title,
    lineHeight: 28
  },
  action: { alignItems: "center", flexDirection: "row", justifyContent: "center", minHeight: 24 },
  actionText: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: tokens.type.supporting }
});
