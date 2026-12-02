import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  action: { gap: 10, marginTop: "auto", paddingTop: tokens.spacing.sm },
  content: { flex: 1, gap: 14 },
  destinationDates: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small,
    marginTop: 2
  },
  destinationName: {
    color: tokens.color.ink,
    flexShrink: 1,
    fontFamily: tokens.font.extrabold,
    fontSize: 20
  },
  heroCard: {
    backgroundColor: tokens.color.green,
    borderRadius: tokens.radius.photo,
    gap: 14,
    padding: 14,
    ...tokens.shadow.card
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
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: 12
  },
  heroTopRow: { flexDirection: "row", justifyContent: "space-between" },
  noticeText: {
    color: tokens.color.greenDark,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20
  },
  pendingNotice: {
    alignItems: "center",
    backgroundColor: tokens.color.claySoft,
    borderRadius: tokens.radius.alert,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  pendingNoticeText: {
    color: tokens.color.clayDark
  },
  readyNotice: {
    alignItems: "center",
    backgroundColor: tokens.color.greenSoft,
    borderRadius: tokens.radius.alert,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  row: {
    alignItems: "flex-start",
    borderBottomColor: tokens.color.line,
    borderBottomWidth: StyleSheet.hairlineWidth,
    flexDirection: "row",
    gap: 12,
    paddingVertical: 13
  },
  rowCopy: { flex: 1, gap: 2, minWidth: 0 },
  rowLabel: {
    color: tokens.color.muted,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  rowUnverified: { color: tokens.color.clayDark },
  rowValue: {
    color: tokens.color.ink,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.body,
    lineHeight: 21
  },
  rows: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    paddingHorizontal: 18,
    paddingVertical: 4,
    ...tokens.shadow.card
  },
  statCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.listItem,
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
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small
  },
  statTop: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8
  },
  statValue: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 16,
    letterSpacing: -0.2
  }
});
