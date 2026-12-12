import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    overflow: "hidden",
    ...tokens.shadow.card
  },
  cardSelected: { borderColor: tokens.color.roamBlue, borderWidth: 2 },
  cardPressed: { opacity: 0.92 },
  cardCover: { backgroundColor: tokens.color.mist, height: 156, overflow: "hidden" },
  coverBadge: { left: 12, position: "absolute", top: 12 },
  moreButton: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.92)",
    borderRadius: tokens.radius.pill,
    height: 40,
    justifyContent: "center",
    position: "absolute",
    right: 12,
    top: 12,
    width: 40,
    ...tokens.shadow.hairline
  },
  checkbox: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.pill,
    borderWidth: 2,
    height: 36,
    justifyContent: "center",
    position: "absolute",
    right: 12,
    top: 12,
    width: 36
  },
  checkboxChecked: { backgroundColor: tokens.color.roamBlue, borderColor: tokens.color.roamBlue },
  cardBody: { paddingHorizontal: 16, paddingVertical: 14 },
  cardTitleRow: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  cardTitle: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.bold, fontSize: 18, lineHeight: 24 },
  cardMeta: { marginTop: 6 },
  titleInput: { borderBottomColor: tokens.color.roamBlue, borderBottomWidth: 2, color: tokens.color.ink, flex: 1, fontFamily: tokens.font.bold, fontSize: 17, paddingVertical: 4 },
  titleIconBtn: { alignItems: "center", backgroundColor: tokens.color.mist, borderRadius: tokens.radius.pill, height: 40, justifyContent: "center", width: 40 },
  titleSaveBtn: { backgroundColor: tokens.color.roamBlue },
  titleEditError: { color: tokens.color.alertRed, fontFamily: tokens.font.semibold, fontSize: tokens.type.caption },
  cardTablet: { flex: 1 },
  deletedCard: { backgroundColor: tokens.color.mist, padding: tokens.spacing.md }
});
