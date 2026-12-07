import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  content: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  // Header action: `.round.p` 46×46, radius 14, green
  newButton: { alignItems: "center", backgroundColor: tokens.color.green, borderRadius: 14, height: 46, justifyContent: "center", width: 46 },
  undo: { alignItems: "center", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.lg, flexDirection: "row", gap: tokens.spacing.sm, justifyContent: "space-between", padding: 12, ...tokens.shadow.card },
  undoText: { color: tokens.color.white, flex: 1, fontFamily: tokens.font.medium, fontSize: 13 },
  undoAction: { color: tokens.color.lime, fontFamily: tokens.font.bold, fontSize: 13 },
  hint: { color: tokens.color.faint, fontFamily: tokens.font.regular, fontSize: 12, marginBottom: -4, textAlign: "center" },
  list: { gap: 12 },
  // `.li`
  card: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, flexDirection: "row", gap: 14, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.card },
  pressed: { opacity: 0.86 },
  cardCopy: { flex: 1, minWidth: 0 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  cardTitle: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  time: { fontSize: 9.5 },
  summary: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 17.5, marginTop: 2 },
  place: { fontSize: 9.5 }
});
