import { StyleSheet } from "react-native";
import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  container: { borderRadius: tokens.radius.lg, backgroundColor: tokens.color.subtle, padding: tokens.spacing.md, gap: tokens.spacing.sm },
  selected: { borderColor: tokens.color.primary },
  card: { flexDirection: "row", alignItems: "center", gap: tokens.spacing.sm, minHeight: 60 },
  border: { borderWidth: 2, borderColor: "transparent" },
  text: { flex: 1, gap: tokens.spacing.xs },
  title: { color: tokens.color.text, fontSize: 16, fontWeight: "700" },
  reason: { color: tokens.color.muted, fontSize: 14, lineHeight: 21 },
  source: { color: tokens.color.primary, fontSize: 13, paddingVertical: tokens.spacing.sm },
  unavailable: { color: tokens.color.muted, fontSize: 13 }
});
