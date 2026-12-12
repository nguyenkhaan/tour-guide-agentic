import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

const heroGradient = {
  experimental_backgroundImage: "linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%)"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  action: { gap: 10, marginTop: "auto", paddingTop: tokens.spacing.sm },
  content: { flex: 1, gap: 14 },
  destinationDates: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    marginTop: 2
  },
  destinationName: {
    color: tokens.color.ink,
    flexShrink: 1,
    fontFamily: tokens.font.extrabold,
    fontSize: 20
  },
  heroCard: {
    backgroundColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.sheet,
    gap: 14,
    padding: 16,
    ...tokens.shadow.cta,
    ...heroGradient
  },
  heroCopy: { flex: 1, minWidth: 0 },
  heroLabelCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  heroTag: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 6
  },
  heroTagText: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 12
  },
  heroTopRow: { flexDirection: "row", justifyContent: "space-between" },
  noticeText: {
    color: tokens.color.verifiedGreen,
    flex: 1,
    fontFamily: tokens.font.semibold,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  pendingNotice: {
    alignItems: "center",
    backgroundColor: tokens.color.cautionWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  pendingNoticeText: {
    color: tokens.color.cautionAmber
  },
  readyNotice: {
    alignItems: "center",
    backgroundColor: tokens.color.verifiedWash,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  row: {
    alignItems: "flex-start",
    borderBottomColor: tokens.color.mist,
    borderBottomWidth: 1,
    flexDirection: "row",
    gap: 12,
    paddingVertical: 13
  },
  rowCopy: { flex: 1, gap: 2, minWidth: 0 },
  rowLabel: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  rowUnverified: { color: tokens.color.cautionAmber },
  rowValue: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: tokens.type.body,
    lineHeight: 21
  },
  rows: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.sheet,
    paddingHorizontal: 20,
    paddingVertical: 6,
    ...tokens.shadow.card
  },
  statCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    flexBasis: "47%",
    flexGrow: 1,
    gap: 8,
    padding: 14,
    ...tokens.shadow.card
  },
  statGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10
  },
  statLabel: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption
  },
  statTop: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8
  },
  statValue: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 16
  }
});
