import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  banner: { alignItems: "center", backgroundColor: tokens.color.surfacePinkSoft, borderColor: tokens.color.accentBorder, borderRadius: tokens.radius.md, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.sm, paddingHorizontal: tokens.spacing.sm, paddingVertical: tokens.spacing.sm },
  pill: { alignItems: "center", backgroundColor: tokens.color.surfacePink, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, paddingHorizontal: tokens.spacing.sm, paddingVertical: 3 },
  pillText: { color: tokens.color.accentStrong, fontSize: 12, fontWeight: "800" },
  message: { color: tokens.color.textSecondary, flex: 1, fontSize: 12, lineHeight: 17 },
  action: { color: tokens.color.primary, fontSize: 13, fontWeight: "800" }
});
