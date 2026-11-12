import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { marginTop: tokens.spacing.lg },
  container: { alignItems: "center", flex: 1, justifyContent: "center", padding: tokens.spacing.xl },
  message: { color: tokens.color.muted, fontSize: 16, lineHeight: 23, marginTop: tokens.spacing.sm, textAlign: "center" },
  title: { color: tokens.color.text, fontSize: 21, fontWeight: "700", textAlign: "center" }
});
