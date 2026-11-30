import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: { gap: tokens.spacing.sm, marginTop: "auto", paddingTop: tokens.spacing.lg }, addButton: { alignSelf: "flex-end", marginBottom: 2 }, addInterest: { alignItems: "flex-end", flexDirection: "row", gap: tokens.spacing.sm }, addInterestField: { flex: 1 }, budgetHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, marginTop: tokens.spacing.sm }, chips: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm }, content: { flex: 1, gap: tokens.spacing.md }, header: { alignItems: "center", flexDirection: "row", marginHorizontal: -tokens.spacing.sm, marginTop: -tokens.spacing.sm }, headerSpacer: { width: tokens.size.touchTarget }, navTitle: { color: tokens.color.text, flex: 1, fontSize: 20, fontWeight: "600", textAlign: "center" }, saved: { alignSelf: "flex-start", backgroundColor: tokens.color.successSurface, borderRadius: tokens.radius.pill, color: tokens.color.success, fontSize: 12, fontWeight: "700", overflow: "hidden", paddingHorizontal: tokens.spacing.sm, paddingVertical: tokens.spacing.xs }, sectionTitle: { color: tokens.color.text, fontSize: tokens.type.heading, fontWeight: "700" }, title: { color: tokens.color.text, fontSize: tokens.type.display, fontWeight: "700", marginTop: tokens.spacing.md }
});
