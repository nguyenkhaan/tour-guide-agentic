import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  cardMain: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  cardCopy: { flex: 1, gap: 4, minWidth: 0 },
  cardTitle: { color: tokens.color.text, fontSize: 15, fontWeight: "700" },
  createHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  createClose: { alignItems: "center", borderRadius: tokens.radius.pill, height: 44, justifyContent: "center", width: 44 },
  createClosePressed: { backgroundColor: tokens.color.subtle },
  createCloseDisabled: { opacity: 0.45 },
  createFooter: { borderTopColor: tokens.color.borderSubtle, borderTopWidth: StyleSheet.hairlineWidth, marginTop: tokens.spacing.sm, paddingTop: tokens.spacing.md },
  metaRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 4 },
  meta: { color: tokens.color.muted, fontSize: 12 },
  sensitive: { alignItems: "center", backgroundColor: tokens.color.warningSurface, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 3, marginRight: 4, paddingHorizontal: 6, paddingVertical: 2 },
  sensitiveText: { color: tokens.color.warningText, fontSize: 11, fontWeight: "700" },
  detail: { borderTopColor: tokens.color.borderSubtle, borderTopWidth: StyleSheet.hairlineWidth, gap: tokens.spacing.xs, paddingTop: tokens.spacing.sm },
  detailRow: { alignItems: "flex-start", flexDirection: "row", gap: tokens.spacing.sm },
  detailLabel: { color: tokens.color.muted, fontSize: 13, width: 84 },
  detailValue: { color: tokens.color.text, flex: 1, fontSize: 13 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  input: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, color: tokens.color.text, fontSize: 14, minHeight: 44, paddingHorizontal: tokens.spacing.md },
  errorText: { color: tokens.color.danger, fontSize: 13 }
});
