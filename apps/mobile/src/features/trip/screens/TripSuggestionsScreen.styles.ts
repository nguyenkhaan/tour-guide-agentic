import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: { gap: 10, marginTop: "auto", paddingTop: tokens.spacing.md },
  aiBadge: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.sm,
    height: 36,
    justifyContent: "center",
    width: 36
  },
  aiCopy: { flex: 1, minWidth: 0 },
  aiHeader: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14,
    ...tokens.shadow.card
  },
  aiHint: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption
  },
  aiName: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 16
  },
  chipsRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  content: { flex: 1, gap: 14 },
  message: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.sheet,
    gap: 12,
    padding: tokens.spacing.ml,
    ...tokens.shadow.card
  },
  messageTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 18,
    lineHeight: 25
  },
  notice: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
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
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.4
  }
});
