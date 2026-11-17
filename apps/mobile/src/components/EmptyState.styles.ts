import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  action: { marginTop: tokens.spacing.lg },
  container: { alignItems: "center", justifyContent: "center", padding: tokens.spacing.xl },
  message: { color: tokens.color.muted, fontSize: 15, lineHeight: 22, marginTop: tokens.spacing.sm, textAlign: "center" },
  title: { color: tokens.color.text, fontSize: 20, fontWeight: "800", textAlign: "center" }
});
