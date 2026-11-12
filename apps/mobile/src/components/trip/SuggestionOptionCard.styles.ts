import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  card: { alignItems: "center", backgroundColor: "#F7F7FB", borderColor: "#F7F7FB", borderRadius: tokens.radius.md, borderWidth: 1, flexDirection: "row", gap: tokens.spacing.md, padding: tokens.spacing.md },
  content: { flex: 1, gap: tokens.spacing.xxs },
  description: { color: tokens.color.muted, fontSize: 12, lineHeight: 17 },
  pressed: { opacity: 0.8 },
  selected: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primary },
  title: { color: tokens.color.text, fontSize: 14, fontWeight: "700" }
});
