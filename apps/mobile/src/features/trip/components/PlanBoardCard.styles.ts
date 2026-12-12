import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  // Featured full-bleed hero card (PLAN-01 top card)
  heroCard: {
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.sheet,
    height: 270,
    marginBottom: 14,
    overflow: "hidden",
    position: "relative",
    ...tokens.shadow.hero
  },
  heroScrim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: "rgba(15, 23, 42, 0.42)"
  },
  heroBody: {
    flex: 1,
    justifyContent: "space-between",
    padding: 18
  },
  heroTopRow: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between"
  },
  heroStatusPill: {
    alignItems: "center",
    backgroundColor: tokens.color.white,
    borderRadius: tokens.radius.pill,
    height: 28,
    justifyContent: "center",
    paddingHorizontal: 12
  },
  heroStatusText: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 12
  },
  heroMoreBtn: {
    alignItems: "center",
    backgroundColor: "rgba(255, 255, 255, 0.22)",
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    position: "absolute",
    right: 16,
    top: 16,
    width: 44,
    zIndex: 2
  },
  heroBottom: {
    gap: 6
  },
  heroMetaRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6
  },
  heroMetaText: {
    color: tokens.color.white,
    flexShrink: 1,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  heroTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.extrabold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.4,
    lineHeight: 30
  },
  heroBudget: {
    color: "rgba(255, 255, 255, 0.86)",
    fontFamily: tokens.font.medium,
    fontSize: 12
  },

  // Horizontal `.list-row.plan-card` (PLAN-01 & PLAN-02)
  card: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    marginBottom: 12,
    overflow: "hidden",
    position: "relative",
    ...tokens.shadow.card
  },
  cardTablet: { flex: 1 },
  cardSelected: {
    borderColor: tokens.color.roamBlue,
    borderWidth: 2
  },
  cardPressed: { opacity: 0.9 },
  deletedCard: {
    borderStyle: "dashed",
    padding: 16
  },
  rowOuter: {
    alignItems: "center",
    flexDirection: "row",
    paddingRight: 8
  },
  rowInner: {
    alignItems: "center",
    flex: 1,
    flexDirection: "row",
    gap: 12,
    minWidth: 0,
    padding: 12
  },
  thumb: {
    backgroundColor: tokens.color.mist,
    borderRadius: tokens.radius.md,
    height: 76,
    overflow: "hidden",
    width: 76
  },
  thumbCompact: {
    height: 64,
    width: 64
  },
  rowBody: {
    flex: 1,
    gap: 3,
    minWidth: 0
  },
  statusPill: {
    alignSelf: "flex-start",
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 3
  },
  statusPillBlue: { backgroundColor: tokens.color.roamBlueWash },
  statusPillOk: { backgroundColor: tokens.color.verifiedWash },
  statusPillMist: { backgroundColor: tokens.color.mist },
  statusPillText: {
    fontFamily: tokens.font.bold,
    fontSize: 11
  },
  statusPillTextBlue: { color: tokens.color.roamBlueDeep },
  statusPillTextOk: { color: tokens.color.verifiedGreen },
  statusPillTextMist: { color: tokens.color.slateMuted },
  cardTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: 16,
    letterSpacing: -0.2,
    lineHeight: 21
  },
  cardMeta: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: 12,
    lineHeight: 17
  },
  moreButton: {
    alignItems: "center",
    backgroundColor: tokens.color.skyGround,
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  checkbox: {
    alignItems: "center",
    backgroundColor: tokens.color.white,
    borderColor: tokens.color.slateFaint,
    borderRadius: 8,
    borderWidth: 2,
    height: 26,
    justifyContent: "center",
    width: 26
  },
  checkboxChecked: {
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.roamBlue
  },
  editBox: {
    gap: 8,
    padding: 14
  },
  cardTitleRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8
  },
  titleInput: {
    backgroundColor: tokens.color.skyGround,
    borderColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.md,
    borderWidth: 1.5,
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: 15,
    minHeight: 40,
    minWidth: 0,
    paddingHorizontal: tokens.spacing.sm
  },
  titleIconBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.mist,
    borderRadius: 22,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  titleSaveBtn: {
    backgroundColor: tokens.color.roamBlue
  },
  titleEditError: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.semibold,
    fontSize: 12
  }
});
