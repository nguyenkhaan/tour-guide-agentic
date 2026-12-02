import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  fill: { flex: 1 },
  transcript: { paddingHorizontal: tokens.spacing.md, paddingVertical: tokens.spacing.md, gap: tokens.spacing.md },
  thinking: { paddingTop: 2 },
  empty: { flex: 1, justifyContent: "flex-end", padding: tokens.spacing.md, gap: tokens.spacing.md },
  emptyTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700" },
  emptyText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.supporting, lineHeight: 20 },
  suggestions: { gap: tokens.spacing.sm, alignItems: "flex-start" },
  skeleton: { padding: tokens.spacing.md, gap: tokens.spacing.md },
  skeletonLine: { height: 44, borderRadius: tokens.radius.md, backgroundColor: tokens.color.sunk },
  skeletonShort: { width: "60%", alignSelf: "flex-end" },
  notice: {
    marginHorizontal: tokens.spacing.md,
    marginBottom: tokens.spacing.sm,
    padding: tokens.spacing.sm,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.dangerSurface,
    gap: tokens.spacing.xs
  },
  noticeText: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 18 },
  olderError: { alignItems: "center", gap: tokens.spacing.xs, paddingVertical: tokens.spacing.sm },
  olderErrorText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18 }
});
