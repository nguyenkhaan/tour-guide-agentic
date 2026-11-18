import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.sm },
  highBanner: { alignItems: "center", backgroundColor: tokens.color.dangerSurfacePale, borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.sm, padding: tokens.spacing.sm },
  highText: { color: tokens.color.danger, flex: 1, fontSize: 13, fontWeight: "700" },
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.md, borderWidth: 1, gap: tokens.spacing.xs, padding: tokens.spacing.sm },
  cardHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  cardTitle: { color: tokens.color.text, flex: 1, fontSize: 14, fontWeight: "800" },
  status: { alignItems: "center", flexDirection: "row", gap: 4 },
  statusText: { fontSize: 12, fontWeight: "700" },
  finding: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: 36, paddingLeft: tokens.spacing.xs },
  findingText: { color: tokens.color.textSecondary, flex: 1, fontSize: 13 }
});
