import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between" },
  titleRow: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: tokens.spacing.sm },
  title: { color: tokens.color.text, flexShrink: 1, fontSize: 18, fontWeight: "800" },
  action: { alignItems: "center", flexDirection: "row", gap: 2, minHeight: 32 },
  actionText: { color: tokens.color.primary, fontSize: 13, fontWeight: "700" }
});
