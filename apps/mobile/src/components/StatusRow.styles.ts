import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  consequence: { color: tokens.color.muted, fontWeight: "500" },
  label: { flex: 1, fontSize: 13, fontWeight: "700", lineHeight: 18 },
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.xs, minHeight: 24 }
});
