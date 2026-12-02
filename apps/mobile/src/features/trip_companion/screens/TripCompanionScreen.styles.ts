import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  fill: { flex: 1 },
  header: { paddingHorizontal: 20, paddingTop: 10 },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  // Ink "Tiếp theo" card (23-tro-ly-hanh-trinh)
  next: { alignItems: "center", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.xl, flexDirection: "row", gap: 12, marginBottom: 6, padding: 10, ...tokens.shadow.card },
  nextPhoto: { borderRadius: 16, height: 64, overflow: "hidden", width: 64 },
  nextCopy: { flex: 1, minWidth: 0 },
  nextTitle: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 16, marginTop: 2 },
  nextGo: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: 20, height: 40, justifyContent: "center", width: 40 },
  transcript: { gap: 12, paddingHorizontal: 20, paddingVertical: 12 },
  followUpScroll: { marginHorizontal: -20, marginTop: 4 },
  followUps: { gap: 8, paddingHorizontal: 20 },
  chip: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderRadius: tokens.radius.pill, borderWidth: 1.5, flexDirection: "row", gap: 6, height: 40, paddingHorizontal: 16 },
  chipText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  greeting: { color: tokens.color.ink, fontFamily: tokens.font.medium, fontSize: tokens.type.heading, letterSpacing: -0.4, lineHeight: 28.8, textAlign: "center" },
  greetingAccent: { color: tokens.color.green, fontFamily: tokens.font.mediumItalic },
  greetingBold: { fontFamily: tokens.font.extrabold },
  thinking: { paddingTop: 2 },
  empty: { gap: 18, paddingHorizontal: 20, paddingTop: 10 },
  emptyTitle: { color: tokens.color.text, fontFamily: tokens.font.bold, fontSize: tokens.type.title, fontWeight: "700" },
  emptyText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.supporting, lineHeight: 20 },
  suggestions: { flexDirection: "row", flexWrap: "wrap", gap: 8, justifyContent: "center" },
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
