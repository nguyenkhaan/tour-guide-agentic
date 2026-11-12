import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: "center", padding: tokens.spacing.lg },
  title: { color: tokens.color.danger, fontSize: 20, fontWeight: "700" },
  body: { color: tokens.color.muted, fontSize: 16, marginTop: tokens.spacing.sm }
});
