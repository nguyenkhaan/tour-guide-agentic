import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: 18 },
  hero: { gap: 10 },
  chipRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: {
    alignItems: "center",
    backgroundColor: tokens.color.greenSoft,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    flexShrink: 1,
    gap: 6,
    maxWidth: "100%",
    minHeight: 30,
    paddingHorizontal: 12
  },
  chipText: {
    color: tokens.color.greenDark,
    flexShrink: 1,
    fontFamily: tokens.font.semibold,
    fontSize: 12
  },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: 24,
    letterSpacing: -0.4,
    lineHeight: 30
  },
  caption: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: 13,
    lineHeight: 19
  },
  facts: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 14,
    padding: 18,
    ...tokens.shadow.card
  },
  factRow: { alignItems: "center", flexDirection: "row", gap: 12 },
  factCopy: { flex: 1, gap: 2, minWidth: 0 },
  factLabel: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 10.5,
    letterSpacing: 0.8,
    textTransform: "uppercase"
  },
  factValue: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: 14.5,
    lineHeight: 20
  },
  factUnverified: {
    color: tokens.color.clayDark,
    fontFamily: tokens.font.semibold
  },
  section: { gap: 8 },
  body: {
    color: tokens.color.ink2,
    fontFamily: tokens.font.regular,
    fontSize: 15,
    lineHeight: 23
  },
  more: { alignItems: "center", alignSelf: "flex-start", flexDirection: "row", gap: 6, minHeight: 34 },
  moreText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 13 },
  galleryRow: { gap: 10, paddingRight: 16 },
  galleryItem: { borderRadius: tokens.radius.xl, overflow: "hidden", width: 160 }
});
