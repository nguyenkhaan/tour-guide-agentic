import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "baseline", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between" },
  spaced: { marginBottom: 14, marginTop: 30 },
  titleRow: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: tokens.spacing.sm },
  title: {
    color: tokens.color.ink,
    flexShrink: 1,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.section,
    letterSpacing: -0.3
  },
  action: { alignItems: "center", flexDirection: "row", justifyContent: "center", minHeight: 24 },
  actionText: { color: tokens.color.muted, fontFamily: tokens.font.semibold, fontSize: tokens.type.meta }
});
