import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: 14, paddingBottom: tokens.spacing.xl },
  // `.steps`: back · progress · `1 / 3`
  steps: { alignItems: "center", flexDirection: "row", gap: 12, marginBottom: 8 },
  backButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", width: 44, ...tokens.shadow.card },
  progress: { flex: 1 },
  lead: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21.7, marginBottom: -12 },
  headline: { color: tokens.color.ink, fontFamily: tokens.font.medium, fontSize: tokens.type.display, letterSpacing: -0.6, lineHeight: 35.4, marginBottom: 4 },
  headlineBold: { fontFamily: tokens.font.extrabold },
  typeIcon: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: 12, height: 38, justifyContent: "center", width: 38 },
  typeIconActive: { backgroundColor: tokens.color.lime },
  dayGroup: { gap: 10, marginTop: -4 },
  // `.opt` rows for affected stops
  slotOption: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: "transparent", borderRadius: tokens.radius.pill, borderWidth: 1.5, flexDirection: "row", gap: 12, height: 56, paddingHorizontal: 18 },
  slotOptionOn: { borderColor: tokens.color.ink },
  slotOptionDone: { opacity: 0.55 },
  radio: { alignItems: "center", borderColor: tokens.color.faint, borderRadius: 11, borderWidth: 1.8, height: 22, justifyContent: "center", width: 22 },
  radioOn: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  radioDone: { backgroundColor: tokens.color.greenSoft, borderColor: tokens.color.greenSoft },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  typeTile: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexBasis: "47%",
    flexGrow: 1,
    gap: 14,
    minWidth: 140,
    padding: 16,
    ...tokens.shadow.card
  },
  typeTileActive: {
    backgroundColor: tokens.color.ink
  },
  typeLabel: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14.5 },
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
  note: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 18 },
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
  removedSlot: { opacity: 0.45 },
  removedText: { textDecorationLine: "line-through" },
  addedText: { color: tokens.color.green },
  slotTime: { color: tokens.color.muted, fontFamily: tokens.font.monoSemibold, fontSize: 12, width: 46 },
  slotCopy: { flex: 1, minWidth: 0 },
  slotPlace: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.medium, fontSize: 14.5 },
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
