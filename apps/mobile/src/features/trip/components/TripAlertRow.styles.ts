import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", backgroundColor: tokens.color.warningSurfacePale, borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.sm, paddingHorizontal: tokens.spacing.sm, paddingVertical: tokens.spacing.sm },
  critical: { backgroundColor: tokens.color.dangerSurfacePale },
  copy: { flex: 1, gap: tokens.spacing.xxs },
  message: { color: tokens.color.text, fontSize: 13, lineHeight: 18 },
  meta: { color: tokens.color.muted, fontSize: 11 },
  action: { alignItems: "center", borderColor: tokens.color.warningBorderStrong, borderRadius: tokens.radius.pill, borderWidth: 1, justifyContent: "center", minHeight: 36, paddingHorizontal: tokens.spacing.sm },
  actionText: { color: tokens.color.warningText, fontSize: 11, fontWeight: "800" },
  resolved: { color: tokens.color.success, fontSize: 11, fontWeight: "700" }
});
