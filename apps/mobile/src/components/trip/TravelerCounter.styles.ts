import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  button: { alignItems: "center", backgroundColor: tokens.color.white, borderColor: tokens.color.primary, borderRadius: tokens.radius.pill, borderWidth: 1, height: 40, justifyContent: "center", width: 40 },
  buttonDisabled: { opacity: 0.35 },
  container: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.lg, flexDirection: "row", justifyContent: "space-between", padding: tokens.spacing.md },
  controls: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.md },
  label: { color: tokens.color.text, fontSize: 16, fontWeight: "600" },
  value: { color: tokens.color.text, fontSize: 20, fontWeight: "700", minWidth: 20, textAlign: "center" }
});
