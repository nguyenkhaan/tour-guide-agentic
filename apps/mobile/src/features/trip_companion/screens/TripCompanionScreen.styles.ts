import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  fill: { flex: 1 },
  transcript: { paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.md, gap: tokens.spacing.md },
  thinking: { paddingTop: 2 },
  empty: { flex: 1, justifyContent: "flex-end", padding: tokens.spacing.md, gap: tokens.spacing.md },
  emptyTitle: { color: tokens.color.text, fontSize: tokens.type.title, fontWeight: "700" },
  emptyText: { color: tokens.color.muted, fontSize: tokens.type.supporting, lineHeight: 20 },
  suggestions: { gap: tokens.spacing.sm, alignItems: "flex-start" },
  skeleton: { padding: tokens.spacing.md, gap: tokens.spacing.md },
  skeletonLine: { height: 44, borderRadius: 16, backgroundColor: tokens.color.subtle },
  skeletonShort: { width: "60%", alignSelf: "flex-end" },
  notice: {
    marginHorizontal: tokens.spacing.md,
    marginBottom: tokens.spacing.sm,
    padding: tokens.spacing.sm,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.dangerSurface,
    gap: tokens.spacing.xs
  },
  noticeText: { color: tokens.color.danger, fontSize: 13, lineHeight: 18 },
  olderError: { alignItems: "center", gap: tokens.spacing.xs, paddingVertical: tokens.spacing.sm },
  olderErrorText: { color: tokens.color.muted, fontSize: 13, lineHeight: 18 },
  hint: { flexDirection: "row", alignItems: "center", gap: 4, paddingHorizontal: tokens.spacing.md, minHeight: 32 },
  hintText: { fontSize: 12, color: tokens.color.muted },
  hintLink: { fontSize: 12, fontWeight: "700", color: tokens.color.primary }
});
