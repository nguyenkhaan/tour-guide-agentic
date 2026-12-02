import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  avatar: {
    alignItems: "center",
    backgroundColor: tokens.color.green,
    borderRadius: tokens.radius.pill,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  avatarText: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 16
  },
  container: {
    gap: 20,
    paddingBottom: tokens.spacing.xl,
    paddingTop: 6
  },
  displayHeadline: {
    color: tokens.color.ink,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.display,
    letterSpacing: -0.6,
    lineHeight: 36
  },
  displayHeadlineBold: {
    fontFamily: tokens.font.extrabold
  },
  emptyCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    ...tokens.shadow.card
  },
  filterRow: {
    gap: 8,
    paddingVertical: 2
  },
  greetingCopy: {
    flex: 1,
    minWidth: 0
  },
  greetingRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12
  },
  greetingSubtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small
  },
  greetingTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.body
  },
  hero: {
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.xl,
    gap: 14,
    padding: 16,
    ...tokens.shadow.card
  },
  heroChipGhost: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.12)",
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    minHeight: 36,
    paddingHorizontal: 14,
    paddingVertical: 7
  },
  heroChipGhostText: {
    color: tokens.color.white,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  heroChipLime: {
    alignItems: "center",
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    minHeight: 36,
    paddingHorizontal: 14,
    paddingVertical: 7
  },
  heroChipLimeText: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 12.5
  },
  heroChipPressed: { opacity: 0.85 },
  heroChipsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8
  },
  heroMic: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.14)",
    borderRadius: tokens.radius.pill,
    height: 38,
    justifyContent: "center",
    width: 38
  },
  heroPromptRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12
  },
  heroPromptText: {
    color: "rgba(255,255,255,0.78)",
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: 14.5
  },
  heroSpark: {
    alignItems: "center",
    backgroundColor: tokens.color.lime,
    borderRadius: tokens.radius.pill,
    height: 38,
    justifyContent: "center",
    width: 38
  },
  posterArrow: {
    alignItems: "center",
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.pill,
    height: 38,
    justifyContent: "center",
    width: 38
  },
  posterCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.photo,
    overflow: "hidden",
    ...tokens.shadow.card
  },
  posterCopy: {
    flex: 1,
    minWidth: 0
  },
  posterImageWrap: {
    width: "100%"
  },
  posterLabelCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    flexDirection: "row",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 14
  },
  posterList: {
    gap: 12
  },
  posterSubtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.small,
    marginTop: 2
  },
  posterTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: 17
  },
  pressed: { opacity: 0.88 },
  rowCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.listItem,
    flexDirection: "row",
    gap: 14,
    padding: 14,
    ...tokens.shadow.card
  },
  rowCopy: {
    flex: 1,
    gap: 4,
    minWidth: 0
  },
  rowTitle: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.body
  },
  section: {
    gap: 12
  },
  statusChip: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 5,
    ...tokens.shadow.card
  },
  statusDot: {
    borderRadius: 4,
    height: 7,
    width: 7
  },
  statusText: {
    color: tokens.color.ink,
    fontFamily: tokens.font.semibold,
    fontSize: 11.5
  },
  thumb: {
    borderRadius: tokens.radius.icon,
    overflow: "hidden",
    width: 64
  },
  tileGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 12
  },
  tripBody: {
    gap: 10,
    paddingHorizontal: 18,
    paddingVertical: 16
  },
  tripCard: {
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.xl,
    overflow: "hidden",
    ...tokens.shadow.card
  },
  tripCoverTag: {
    left: 12,
    position: "absolute",
    top: 12
  },
  tripCoverWrap: {
    position: "relative",
    width: "100%"
  },
  tripHeaderRow: {
    alignItems: "baseline",
    flexDirection: "row",
    gap: 8,
    justifyContent: "space-between"
  },
  tripSubRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6
  },
  tripTitle: {
    color: tokens.color.ink,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: 19,
    letterSpacing: -0.2
  }
});
