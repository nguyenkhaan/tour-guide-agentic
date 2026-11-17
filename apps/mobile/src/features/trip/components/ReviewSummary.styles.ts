import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { backgroundColor: tokens.color.surfaceCool, borderRadius: tokens.radius.md, gap: tokens.spacing.xs, padding: tokens.spacing.sm },
  header: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  title: { color: tokens.color.text, fontSize: 14, fontWeight: "800" },
  meta: { color: tokens.color.muted, fontSize: 11 },
  finding: { color: tokens.color.textSecondary, fontSize: 12, lineHeight: 18 },
  high: { color: tokens.color.danger, fontWeight: "700" },
  pending: { color: tokens.color.warningText, fontSize: 12, lineHeight: 18 }
});
