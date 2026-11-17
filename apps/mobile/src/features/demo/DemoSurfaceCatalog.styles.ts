import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.sm },
  header: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", minHeight: tokens.size.touchTarget },
  headerCopy: { flex: 1, gap: tokens.spacing.xxs },
  title: { color: tokens.color.text, fontSize: 16, fontWeight: "800" },
  summary: { color: tokens.color.muted, fontSize: 12 },
  list: { gap: tokens.spacing.xs },
  row: { backgroundColor: tokens.color.surface, borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, gap: tokens.spacing.xs, padding: tokens.spacing.sm },
  rowHeader: { alignItems: "flex-start", flexDirection: "row", gap: tokens.spacing.sm },
  number: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, height: 24, justifyContent: "center", width: 24 },
  numberText: { color: tokens.color.primary, fontSize: 12, fontWeight: "800" },
  rowCopy: { flex: 1, gap: tokens.spacing.xxs },
  rowTitle: { color: tokens.color.text, flexShrink: 1, fontSize: 14, fontWeight: "700" },
  route: { color: tokens.color.muted, fontSize: 12 },
  status: { alignSelf: "flex-start", borderRadius: tokens.radius.pill, paddingHorizontal: tokens.spacing.sm, paddingVertical: tokens.spacing.xxs },
  statusApi: { backgroundColor: tokens.color.successSurface },
  statusDemo: { backgroundColor: tokens.color.warningSurface },
  statusText: { fontSize: 11, fontWeight: "700" },
  statusApiText: { color: tokens.color.success },
  statusDemoText: { color: tokens.color.warningText }
});
