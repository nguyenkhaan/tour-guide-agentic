import { Platform, StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  action: { gap: tokens.spacing.sm, marginTop: "auto", paddingTop: tokens.spacing.lg }, code: { color: tokens.color.text, fontFamily: Platform.select({ android: "monospace", default: "Menlo" }), fontSize: 12, lineHeight: 18 }, codeBox: { backgroundColor: tokens.color.subtle, borderColor: tokens.color.border, borderRadius: tokens.radius.lg, borderWidth: 1, padding: tokens.spacing.md }, content: { flex: 1, gap: tokens.spacing.md }, header: { alignItems: "center", flexDirection: "row", marginHorizontal: -tokens.spacing.sm, marginTop: -tokens.spacing.sm }, headerSpacer: { width: tokens.size.touchTarget }, navTitle: { color: tokens.color.text, flex: 1, fontSize: 20, fontWeight: "600", textAlign: "center" }, summary: { color: tokens.color.muted, fontSize: 15, lineHeight: 22 }, title: { color: tokens.color.text, fontSize: 29, fontWeight: "800", marginTop: tokens.spacing.md }
});
