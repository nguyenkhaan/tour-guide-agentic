import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, marginBottom: tokens.spacing.sm, marginTop: -tokens.spacing.xs, minHeight: 52 },
  back: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.pill, height: 40, justifyContent: "center", width: 40 },
  copy: { flex: 1, minWidth: 0 },
  title: { color: tokens.color.text, fontSize: 20, fontWeight: "800" },
  subtitle: { color: tokens.color.muted, fontSize: 13, marginTop: 2 },
  right: { flexShrink: 0 }
});
