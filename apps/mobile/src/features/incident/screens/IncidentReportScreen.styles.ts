import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: 14, paddingBottom: tokens.spacing.xl },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  typeTile: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexBasis: "47%",
    flexGrow: 1,
    gap: 8,
    minWidth: 140,
    padding: 16,
    ...tokens.shadow.card
  },
  typeTileActive: {
    backgroundColor: tokens.color.ink
  },
  typeLabel: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 15 },
  typeLabelActive: { color: tokens.color.white },
  typeCaption: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 12 },
  typeCaptionActive: { color: "rgba(255,255,255,0.75)" },
  check: {
    alignItems: "center",
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    height: 22,
    justifyContent: "center",
    position: "absolute",
    right: 12,
    top: 12,
    width: 22
  },
  note: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.input,
    color: tokens.color.ink,
    fontFamily: tokens.font.regular,
    fontSize: 14,
    minHeight: 88,
    padding: 16,
    textAlignVertical: "top"
  },
  card: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    gap: 10,
    padding: 18,
    ...tokens.shadow.card
  },
  cardHead: { alignItems: "center", flexDirection: "row", gap: 10 },
  cardTitle: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.bold, fontSize: 16 },
  slotRow: { alignItems: "center", flexDirection: "row", gap: 10, paddingVertical: 8 },
  slotTime: { color: tokens.color.muted, fontFamily: tokens.font.monoSemibold, fontSize: 12, width: 46 },
  slotCopy: { flex: 1, minWidth: 0 },
  slotPlace: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14 },
  slotNote: { fontFamily: tokens.font.regular, fontSize: 12, marginTop: 2 },
  info: { alignItems: "center", backgroundColor: tokens.color.skySoft, borderRadius: tokens.radius.alert, flexDirection: "row", gap: 10, padding: 14 },
  infoText: { color: tokens.color.skyDark, flex: 1, fontFamily: tokens.font.regular, fontSize: 13 },
  option: {
    backgroundColor: tokens.color.card,
    borderColor: "transparent",
    borderRadius: tokens.radius.xl,
    borderWidth: 1.5,
    gap: 8,
    padding: 18,
    ...tokens.shadow.card
  },
  optionActive: { borderColor: tokens.color.ink, borderWidth: 2 },
  optionIndex: { alignItems: "center", backgroundColor: tokens.color.greenSoft, borderRadius: tokens.radius.pill, height: 28, justifyContent: "center", width: 28 },
  optionIndexActive: { backgroundColor: tokens.color.ink },
  optionIndexText: { color: tokens.color.green, fontFamily: tokens.font.monoSemibold, fontSize: 12 },
  optionIndexTextActive: { color: tokens.color.lime },
  factRow: { alignItems: "center", flexDirection: "row", gap: 8, minHeight: 26 },
  factLabel: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, width: 72 },
  factValue: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  unverified: { color: tokens.color.clayDark },
  warning: { color: tokens.color.clayDark, flex: 1, fontFamily: tokens.font.medium, fontSize: 13 },
  done: { alignItems: "center", gap: 14, paddingVertical: tokens.spacing.xl },
  doneTitle: { color: tokens.color.ink, fontFamily: tokens.font.extrabold, fontSize: tokens.type.heading, textAlign: "center" },
  doneText: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21, textAlign: "center" }
});
