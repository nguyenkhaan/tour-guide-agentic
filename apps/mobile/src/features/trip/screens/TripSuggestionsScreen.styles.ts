import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: { gap: 10, marginTop: "auto", paddingTop: tokens.spacing.md },
  aiBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    height: 36,
    justifyContent: "center",
    width: 36
  },
  aiCopy: { flex: 1, minWidth: 0 },
  aiHeader: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.listItem,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14,
    ...tokens.shadow.card
  },
  aiHint: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small
  },
  aiName: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 16
  },
  chipsRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  content: { flex: 1, gap: 14 },
  message: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 12,
    padding: 18,
    ...tokens.shadow.card
  },
  messageTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 18,
    letterSpacing: -0.2,
    lineHeight: 25
  },
  notice: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.meta,
    lineHeight: 19
  },
  options: { gap: 12 },
  questionTitle: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8,
    marginTop: 6
  },
  sectionTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.section,
    letterSpacing: -0.3
  }
});
