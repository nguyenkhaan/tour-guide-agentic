import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { marginTop: tokens.spacing.md },
  container: { alignItems: "center", flex: 1, gap: tokens.spacing.sm, justifyContent: "center", padding: tokens.spacing.lg },
  message: { color: tokens.color.muted, fontSize: 14, lineHeight: 21, textAlign: "center" },
  title: { color: tokens.color.text, fontSize: 18, fontWeight: "800", marginTop: tokens.spacing.xs, textAlign: "center" }
});
