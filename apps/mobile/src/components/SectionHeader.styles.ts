import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between" },
  titleRow: { alignItems: "center", flexDirection: "row", flexShrink: 1, gap: tokens.spacing.sm },
  title: { color: tokens.color.text, flexShrink: 1, fontSize: tokens.type.title, fontWeight: "700" },
  action: { alignItems: "center", flexDirection: "row", gap: 2, minHeight: tokens.size.touchTarget },
  actionText: { color: tokens.color.primary, fontSize: tokens.type.meta, fontWeight: "700" }
});
