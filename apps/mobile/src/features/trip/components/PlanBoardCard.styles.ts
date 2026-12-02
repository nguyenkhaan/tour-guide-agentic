import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  card: { backgroundColor: tokens.color.card, borderLeftWidth: 4, borderRadius: tokens.radius.xl, overflow: "hidden", ...tokens.shadow.card },
  cardSelected: { borderColor: tokens.color.ink, borderWidth: 2, borderLeftWidth: 4 },
  cardPressed: { opacity: 0.9 },
  cardCover: { backgroundColor: tokens.color.photoFallback, height: 150, overflow: "hidden" },
  coverBadge: { left: 12, position: "absolute", top: 12 },
  moreButton: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 22, height: 44, justifyContent: "center", position: "absolute", right: 10, top: 10, width: 44 },
  checkbox: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.ink, borderRadius: 20, borderWidth: 1.5, height: 40, justifyContent: "center", position: "absolute", right: 12, top: 12, width: 40 },
  checkboxChecked: { backgroundColor: tokens.color.ink },
  cardBody: { paddingHorizontal: 18, paddingVertical: 16 },
  cardTitleRow: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  cardTitle: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.bold, fontSize: 19, letterSpacing: -0.3 },
  cardMeta: { marginTop: 6 },
  titleInput: { borderBottomColor: tokens.color.ink, borderBottomWidth: 1.5, color: tokens.color.ink, flex: 1, fontFamily: tokens.font.bold, fontSize: 17, paddingVertical: 4 },
  titleIconBtn: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  titleSaveBtn: { backgroundColor: tokens.color.ink },
  titleEditError: { color: tokens.color.red, fontFamily: tokens.font.semibold, fontSize: tokens.type.caption },
  cardTablet: { flex: 1 },
  chatCardCover: { height: 108 },
  chatTitleRow: { alignItems: "flex-start", flexDirection: "column", gap: 4 },
  chatOpenHint: { alignItems: "center", flexDirection: "row", gap: 4, marginTop: 8 },
  chatOpenText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 13 },
  deletedCard: { borderLeftColor: tokens.color.line, padding: tokens.spacing.md }
});
