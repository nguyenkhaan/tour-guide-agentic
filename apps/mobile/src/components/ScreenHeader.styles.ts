import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, marginBottom: tokens.spacing.sm, marginTop: -tokens.spacing.xs, minHeight: 52 },
  back: { alignItems: "center", backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.pill, height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  copy: { flex: 1, minWidth: 0 },
  title: { color: tokens.color.text, fontSize: tokens.type.heading, fontWeight: "700" },
  subtitle: { color: tokens.color.muted, fontSize: tokens.type.meta, marginTop: 2 },
  right: { flexShrink: 0 }
});
