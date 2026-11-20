import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { flex: 1, justifyContent: "center", padding: tokens.spacing.lg, backgroundColor: tokens.color.background },
  title: { fontSize: 22, fontWeight: "700", textAlign: "center" },
  message: { color: tokens.color.muted, fontSize: 16, marginTop: tokens.spacing.md, textAlign: "center" },
  button: { marginTop: tokens.spacing.lg }
});
