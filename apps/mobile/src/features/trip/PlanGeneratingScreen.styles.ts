import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  action: { gap: tokens.spacing.sm, marginTop: "auto" }, content: { flex: 1, gap: tokens.spacing.lg, padding: tokens.spacing.md }, navTitle: { color: tokens.color.text, fontSize: 20, fontWeight: "600", textAlign: "center" }, progressCard: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.xl, gap: tokens.spacing.md, padding: tokens.spacing.xl }, stageText: { color: tokens.color.text, flex: 1, fontSize: 15, lineHeight: 21 }, subtitle: { color: tokens.color.muted, fontSize: 16, lineHeight: 24, textAlign: "center" }, title: { color: tokens.color.text, fontSize: 26, fontWeight: "800", textAlign: "center" }
});
