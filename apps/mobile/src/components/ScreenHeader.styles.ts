import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: {
    alignItems: "center",
    flexDirection: "row",
    gap: tokens.spacing.ms,
    marginBottom: tokens.spacing.md,
    marginTop: 4,
    minHeight: tokens.size.touchTarget
  },
  rowCentered: { marginBottom: tokens.spacing.ms },
  backHit: {
    alignItems: "center",
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget
  },
  back: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    height: 40,
    justifyContent: "center",
    width: 40,
    ...tokens.shadow.hairline
  },
  copy: { flex: 1, minWidth: 0 },
  copyCentered: { alignItems: "center" },
  title: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.subtitle,
    lineHeight: 22
  },
  titleCentered: { fontSize: tokens.type.subtitle, textAlign: "center" },
  subtitle: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16
  },
  right: { flexShrink: 0 },
  spacer: { height: tokens.size.touchTarget, width: tokens.size.touchTarget },
  largeWrap: { marginBottom: tokens.spacing.md, marginTop: tokens.spacing.sm },
  largeRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.ms, justifyContent: "space-between" },
  largeTitle: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.displayBold,
    fontSize: tokens.type.display,
    letterSpacing: -0.3,
    lineHeight: 32
  },
  largeSubtitle: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20,
    marginTop: 2
  }
});
