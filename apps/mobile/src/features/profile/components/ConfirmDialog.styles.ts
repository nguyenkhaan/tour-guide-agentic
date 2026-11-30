import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  backdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  card: { alignItems: "center", backgroundColor: tokens.color.surface, borderRadius: tokens.radius.xl, gap: tokens.spacing.md, maxWidth: 420, padding: tokens.spacing.lg, width: "100%" },
  title: { color: tokens.color.text, fontSize: tokens.type.title, fontWeight: "700", textAlign: "center" },
  message: { color: tokens.color.textSecondary, fontSize: 14, lineHeight: 21, textAlign: "center" },
  actions: { alignSelf: "stretch", flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  action: { flexBasis: 120, flexGrow: 1 }
});
