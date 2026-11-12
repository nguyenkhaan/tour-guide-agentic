import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  action: { marginTop: "auto" }, content: { flex: 1, gap: tokens.spacing.lg, padding: tokens.spacing.md }, indicator: { backgroundColor: tokens.color.primary, borderRadius: tokens.radius.pill, height: "100%" }, navTitle: { color: tokens.color.text, fontSize: 20, fontWeight: "600", textAlign: "center" }, percent: { color: tokens.color.primary, fontSize: 34, fontWeight: "800" }, progressCard: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.xl, gap: tokens.spacing.md, padding: tokens.spacing.xl }, stage: { alignItems: "center", borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.sm, padding: tokens.spacing.md }, stageActive: { backgroundColor: tokens.color.primarySoft }, stageList: { gap: tokens.spacing.sm }, stageText: { color: tokens.color.text, flex: 1, fontSize: 15, lineHeight: 21 }, subtitle: { color: tokens.color.muted, fontSize: 16, lineHeight: 24, textAlign: "center" }, title: { color: tokens.color.text, fontSize: 26, fontWeight: "800", textAlign: "center" }, track: { backgroundColor: tokens.color.border, borderRadius: tokens.radius.pill, height: 10, overflow: "hidden", width: "100%" }
});
