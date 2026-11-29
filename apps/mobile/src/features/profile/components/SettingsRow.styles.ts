import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm + tokens.spacing.xs, minHeight: 60, paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.sm },
  pressed: { backgroundColor: tokens.color.subtle },
  copy: { flex: 1, gap: tokens.spacing.xxs, minWidth: 0 },
  label: { color: tokens.color.text, fontSize: tokens.type.body, fontWeight: "600" },
  caption: { color: tokens.color.muted, fontSize: tokens.type.meta, lineHeight: 19 },
  danger: { color: tokens.color.danger }
});
