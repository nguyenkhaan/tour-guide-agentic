import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "baseline", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between" },
  titleRow: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: tokens.spacing.sm },
  title: {
    color: tokens.color.ink,
    flexShrink: 1,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.section,
    letterSpacing: -0.3
  },
  action: { alignItems: "center", flexDirection: "row", gap: 2, minHeight: tokens.size.touchTarget },
  actionText: { color: tokens.color.muted, fontFamily: tokens.font.semibold, fontSize: tokens.type.meta }
});
