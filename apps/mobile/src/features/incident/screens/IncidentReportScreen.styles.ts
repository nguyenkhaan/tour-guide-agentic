import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: tokens.spacing.md, paddingBottom: tokens.spacing.xl },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  typeTile: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, flexBasis: "47%", flexGrow: 1, gap: tokens.spacing.xs, minWidth: 140, padding: tokens.spacing.md },
  typeTileActive: { backgroundColor: tokens.color.primaryGhost, borderColor: tokens.color.primary },
  typeLabel: { color: tokens.color.text, fontSize: 15, fontWeight: "800" },
  typeCaption: { color: tokens.color.muted, fontSize: 12 },
  check: { alignItems: "center", backgroundColor: tokens.color.primary, borderRadius: tokens.radius.pill, height: 20, justifyContent: "center", position: "absolute", right: tokens.spacing.sm, top: tokens.spacing.sm, width: 20 },
  note: { backgroundColor: tokens.color.subtle, borderRadius: tokens.radius.md, color: tokens.color.text, fontSize: 14, minHeight: 80, padding: tokens.spacing.md, textAlignVertical: "top" },
  card: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, gap: tokens.spacing.sm, padding: tokens.spacing.md },
  cardHead: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  cardTitle: { color: tokens.color.text, flex: 1, fontSize: tokens.type.body, fontWeight: "700" },
  slotRow: { alignItems: "flex-start", flexDirection: "row", gap: tokens.spacing.sm, paddingVertical: tokens.spacing.xs },
  slotTime: { color: tokens.color.textSecondary, fontSize: 13, fontWeight: "700", width: 44 },
  slotCopy: { flex: 1, minWidth: 0 },
  slotPlace: { color: tokens.color.text, fontSize: 14, fontWeight: "700" },
  slotNote: { fontSize: 12, marginTop: 2 },
  info: { alignItems: "center", backgroundColor: tokens.color.infoSurface, borderRadius: tokens.radius.md, flexDirection: "row", gap: tokens.spacing.sm, padding: tokens.spacing.sm },
  infoText: { color: tokens.color.infoText, flex: 1, fontSize: 13 },
  option: { backgroundColor: tokens.color.surface, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.lg, borderWidth: 1, gap: tokens.spacing.xs, padding: tokens.spacing.md },
  optionActive: { borderColor: tokens.color.primary, borderWidth: 2 },
  optionIndex: { alignItems: "center", backgroundColor: tokens.color.primarySoft, borderRadius: tokens.radius.pill, height: 28, justifyContent: "center", width: 28 },
  optionIndexActive: { backgroundColor: tokens.color.primary },
  optionIndexText: { color: tokens.color.primary, fontSize: 13, fontWeight: "800" },
  optionIndexTextActive: { color: tokens.color.white },
  factRow: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: 26 },
  factLabel: { color: tokens.color.muted, fontSize: 13, width: 72 },
  factValue: { color: tokens.color.text, flex: 1, fontSize: 13, fontWeight: "600" },
  unverified: { color: tokens.color.warningText },
  warning: { color: tokens.color.warningText, flex: 1, fontSize: 13 },
  done: { alignItems: "center", gap: tokens.spacing.md, paddingVertical: tokens.spacing.xl },
  doneTitle: { color: tokens.color.text, fontSize: tokens.type.heading, fontWeight: "700", textAlign: "center" },
  doneText: { color: tokens.color.muted, fontSize: 14, lineHeight: 21, textAlign: "center" }
});
