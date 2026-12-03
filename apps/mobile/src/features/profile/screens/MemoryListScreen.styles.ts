import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { gap: 12, marginTop: 16, paddingBottom: tokens.spacing.md },
  addButton: { alignItems: "center", backgroundColor: tokens.color.green, borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  addButtonDisabled: { opacity: 0.5 },
  // `.alert.l`
  alert: { backgroundColor: tokens.color.limeSoft, borderRadius: tokens.radius.alert, flexDirection: "row", gap: 12, paddingHorizontal: 16, paddingVertical: 14 },
  alertText: { color: tokens.color.limeInk, flex: 1, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 18.9 },
  chipScroll: { marginHorizontal: -20, marginTop: 16 },
  chipRow: { gap: 8, paddingHorizontal: 20 },
  card: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, padding: 16, ...tokens.shadow.card },
  cardSensitive: { borderLeftColor: tokens.color.red, borderLeftWidth: 4 },
  cardHead: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  cardTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 16, marginBottom: 6, marginTop: 8 },
  metaMono: { fontFamily: tokens.font.monoMedium },
  createHeader: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm },
  createClose: { alignItems: "center", borderRadius: tokens.radius.pill, height: 44, justifyContent: "center", width: 44 },
  createClosePressed: { backgroundColor: tokens.color.sunk },
  createCloseDisabled: { opacity: 0.45 },
  createFooter: { borderTopColor: tokens.color.borderSubtle, borderTopWidth: StyleSheet.hairlineWidth, marginTop: tokens.spacing.sm, paddingTop: tokens.spacing.md },
  meta: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small },
  detail: { marginTop: 12, borderTopColor: tokens.color.borderSubtle, borderTopWidth: StyleSheet.hairlineWidth, gap: tokens.spacing.xs, paddingTop: tokens.spacing.sm },
  detailRow: { alignItems: "flex-start", flexDirection: "row", gap: tokens.spacing.sm },
  detailLabel: { color: tokens.color.muted, fontFamily: tokens.font.medium, fontSize: 13, width: 84 },
  detailValue: { color: tokens.color.text, flex: 1, fontFamily: tokens.font.regular, fontSize: 13 },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: tokens.spacing.sm },
  input: { backgroundColor: tokens.color.bg, borderColor: tokens.color.borderSubtle, borderRadius: tokens.radius.input, borderWidth: 1, color: tokens.color.text, fontFamily: tokens.font.regular, fontSize: 14, minHeight: 46, paddingHorizontal: tokens.spacing.md },
  errorText: { color: tokens.color.red, fontFamily: tokens.font.medium, fontSize: 13 }
});
