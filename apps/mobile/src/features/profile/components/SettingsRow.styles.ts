import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm + tokens.spacing.xs, minHeight: 62, paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.sm + 2 },
  pressed: { backgroundColor: tokens.color.sunk },
  copy: { flex: 1, gap: tokens.spacing.xxs, minWidth: 0 },
  label: { color: tokens.color.text, fontFamily: tokens.font.semibold, fontSize: tokens.type.body, fontWeight: "600" },
  caption: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.meta, lineHeight: 19 },
  danger: { color: tokens.color.red }
});
