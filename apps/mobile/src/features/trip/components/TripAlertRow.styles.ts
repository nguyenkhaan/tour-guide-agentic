import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", backgroundColor: tokens.color.warningSurface, borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.sm, paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.sm },
  critical: { backgroundColor: tokens.color.dangerSurfacePale },
  copy: { flex: 1, gap: 2, minWidth: 0 },
  message: { fontSize: 13.5, fontWeight: "700" },
  meta: { color: tokens.color.muted, fontSize: 12 },
  action: { alignItems: "center", backgroundColor: tokens.color.white, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, minHeight: 36, paddingHorizontal: tokens.spacing.sm },
  actionText: { color: tokens.color.primary, fontSize: 12, fontWeight: "700" },
  resolvedRow: { alignItems: "center", flexDirection: "row", gap: 4 },
  resolved: { color: tokens.color.success, fontSize: 12, fontWeight: "700" }
});
