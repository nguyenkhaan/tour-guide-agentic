import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  // `.top{margin:2px 0 18px;gap:12px}`
  row: { alignItems: "center", flexDirection: "row", gap: 12, marginBottom: 18, marginTop: 2, minHeight: 44 },
  rowCentered: { marginBottom: 14 },
  back: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  copy: { flex: 1, minWidth: 0 },
  copyCentered: { alignItems: "center" },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title,
    letterSpacing: -0.2
  },
  titleCentered: { fontSize: 16, textAlign: "center" },
  subtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 10.5,
    letterSpacing: 1.05,
    textTransform: "uppercase"
  },
  right: { flexShrink: 0 },
  spacer: { height: 44, width: 44 },
  // Tab roots: `font-size:34px;font-weight:800;letter-spacing:-.8px;margin:10px 0 4px` + `.t-muted` (margin-bottom 16)
  largeWrap: { marginBottom: 16, marginTop: 10 },
  largeRow: { alignItems: "center", flexDirection: "row", gap: 12, justifyContent: "space-between" },
  largeTitle: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.extrabold,
    fontSize: 34,
    letterSpacing: -0.8,
    lineHeight: 42
  },
  largeSubtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.supporting,
    lineHeight: 21.7,
    marginTop: 4
  }
});
