import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  content: { flex: 1, gap: tokens.spacing.lg },
  destinationCard: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.lg, gap: tokens.spacing.xs, padding: tokens.spacing.md },
  destinationDetail: { color: tokens.color.muted, fontSize: 15, lineHeight: 22 },
  destinationName: { color: tokens.color.text, fontSize: 20, fontWeight: "700" },
  footerAction: { marginTop: "auto" },
  navTitle: { color: tokens.color.text, fontSize: 20, fontWeight: "600", textAlign: "center" },
  placeholder: { alignItems: "center", borderColor: tokens.color.border, borderRadius: tokens.radius.lg, borderStyle: "dashed", borderWidth: 1, justifyContent: "center", minHeight: 180, padding: tokens.spacing.lg },
  placeholderText: { color: tokens.color.muted, fontSize: 16, textAlign: "center" },
  title: { color: tokens.color.text, fontSize: 29, fontWeight: "800", marginTop: tokens.spacing.md }
});
