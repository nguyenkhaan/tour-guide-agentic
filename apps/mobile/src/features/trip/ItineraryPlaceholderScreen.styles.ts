import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  content: { alignItems: "center", flex: 1, gap: tokens.spacing.md, justifyContent: "center", padding: tokens.spacing.xl }, message: { color: tokens.color.muted, fontSize: 16, lineHeight: 24, textAlign: "center" }, title: { color: tokens.color.text, fontSize: 27, fontWeight: "800", textAlign: "center" }
});
