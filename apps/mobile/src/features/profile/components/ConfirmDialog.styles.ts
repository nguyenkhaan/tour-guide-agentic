import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  backdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.md },
  card: { alignItems: "center", backgroundColor: tokens.color.surface, borderRadius: 28, gap: tokens.spacing.md, maxWidth: 420, padding: tokens.spacing.lg, width: "100%", ...tokens.shadow.floating },
  title: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700", textAlign: "center" },
  message: { color: tokens.color.textSecondary, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21, textAlign: "center" },
  actions: { alignSelf: "stretch", flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  action: { flexBasis: 120, flexGrow: 1 }
});
