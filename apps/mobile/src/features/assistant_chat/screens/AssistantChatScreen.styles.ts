import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: tokens.color.skyGround
  },
  body: {
    flex: 1
  },
  listContent: {
    paddingHorizontal: tokens.spacing.md,
    paddingTop: tokens.spacing.sm,
    paddingBottom: tokens.spacing.lg,
    gap: tokens.spacing.sm
  },
  emptyWrap: {
    flex: 1,
    padding: tokens.spacing.lg,
    justifyContent: "center",
    gap: tokens.spacing.md
  },
  emptyTitle: {
    fontSize: tokens.type.heading,
    fontWeight: "700",
    color: tokens.color.ink
  },
  emptySubtitle: {
    fontSize: tokens.type.body,
    color: tokens.color.muted,
    lineHeight: 22
  },
  chipsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: tokens.spacing.xs
  },
  chip: {
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.xs,
    borderRadius: tokens.radius.pill,
    backgroundColor: tokens.color.surface,
    borderWidth: 1,
    borderColor: tokens.color.line
  },
  chipPressed: {
    opacity: 0.75
  },
  chipText: {
    fontSize: tokens.type.supporting,
    fontWeight: "600",
    color: tokens.color.ink
  },
  notice: {
    marginHorizontal: tokens.spacing.md,
    marginBottom: tokens.spacing.xs,
    padding: tokens.spacing.sm,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.surface,
    borderWidth: 1,
    borderColor: tokens.color.cautionAmber,
    gap: tokens.spacing.xs
  },
  noticeText: {
    fontSize: tokens.type.supporting,
    color: tokens.color.ink
  },
  userWrap: {
    alignSelf: "flex-end",
    maxWidth: "84%",
    gap: 4
  },
  userBubble: {
    backgroundColor: tokens.color.primary,
    borderRadius: tokens.radius.lg,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm
  },
  pendingBubble: {
    opacity: 0.75
  },
  privateBubble: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: tokens.color.surface,
    borderWidth: 1,
    borderColor: tokens.color.line
  },
  userText: {
    color: tokens.color.white,
    fontSize: tokens.type.body,
    lineHeight: 21
  },
  privateText: {
    color: tokens.color.slate,
    fontSize: tokens.type.supporting,
    fontStyle: "italic"
  },
  metaRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "flex-end",
    gap: 6
  },
  metaText: {
    fontSize: tokens.type.caption,
    color: tokens.color.muted
  },
  assistantWrap: {
    alignSelf: "flex-start",
    maxWidth: "90%",
    gap: 6
  },
  assistantHead: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6
  },
  avatar: {
    width: 22,
    height: 22,
    borderRadius: 11,
    backgroundColor: tokens.color.primary,
    alignItems: "center",
    justifyContent: "center"
  },
  assistantLabel: {
    fontSize: tokens.type.caption,
    fontWeight: "600",
    color: tokens.color.muted
  },
  assistantBubble: {
    backgroundColor: tokens.color.surface,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    borderColor: tokens.color.line,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm,
    gap: tokens.spacing.xs
  },
  answerText: {
    color: tokens.color.ink,
    fontSize: tokens.type.body,
    lineHeight: 22
  },
  stageBanner: {
    marginHorizontal: tokens.spacing.md,
    marginBottom: tokens.spacing.xs,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.xs,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.surface,
    borderWidth: 1,
    borderColor: tokens.color.line
  },
  stageText: {
    fontSize: tokens.type.supporting,
    color: tokens.color.muted
  },
  sourceButton: {
    alignSelf: "flex-start",
    paddingVertical: 2
  },
  link: {
    color: tokens.color.primary,
    fontSize: tokens.type.supporting,
    fontWeight: "600"
  },
  overlay: {
    flex: 1,
    backgroundColor: tokens.color.backdrop,
    justifyContent: "flex-end"
  },
  sheet: {
    maxHeight: "75%",
    backgroundColor: tokens.color.skyGround,
    borderTopLeftRadius: tokens.radius.lg,
    borderTopRightRadius: tokens.radius.lg,
    padding: tokens.spacing.md,
    gap: tokens.spacing.sm
  },
  sheetTitle: {
    fontSize: tokens.type.title,
    fontWeight: "700",
    color: tokens.color.ink
  },
  sourceList: {
    gap: tokens.spacing.sm
  },
  sourceItem: {
    padding: tokens.spacing.sm,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.surface,
    borderWidth: 1,
    borderColor: tokens.color.line,
    gap: 4
  },
  sourceTitle: {
    fontSize: tokens.type.supporting,
    fontWeight: "700",
    color: tokens.color.ink
  },
  sourceMeta: {
    fontSize: tokens.type.caption,
    color: tokens.color.muted
  },
  quote: {
    fontSize: tokens.type.supporting,
    color: tokens.color.ink,
    lineHeight: 20
  },
  closeButton: {
    alignSelf: "flex-end",
    paddingVertical: tokens.spacing.xs,
    paddingHorizontal: tokens.spacing.sm
  },
  selectedTripBanner: {
    marginHorizontal: tokens.spacing.md,
    marginTop: tokens.spacing.xs,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.xs,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.roamBlueWash,
    borderWidth: 1,
    borderColor: tokens.color.roamBlueTint,
    flexDirection: "row",
    alignItems: "center",
    gap: 6
  },
  selectedTripText: {
    flex: 1,
    fontSize: tokens.type.supporting,
    fontWeight: "600",
    color: tokens.color.roamBlueDeep
  },
  choiceList: {
    gap: tokens.spacing.xs,
    marginTop: tokens.spacing.xs
  },
  choiceCard: {
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: tokens.spacing.sm,
    borderRadius: tokens.radius.md,
    backgroundColor: tokens.color.skyGround,
    borderWidth: 1,
    borderColor: tokens.color.line,
    gap: 2
  },
  choiceCardSelected: {
    borderColor: tokens.color.primary,
    backgroundColor: tokens.color.roamBlueWash
  },
  choiceTitle: {
    fontSize: tokens.type.body,
    fontWeight: "700",
    color: tokens.color.ink
  },
  choiceMeta: {
    fontSize: tokens.type.caption,
    color: tokens.color.muted
  },
  loadMoreButton: {
    alignSelf: "flex-start",
    paddingVertical: tokens.spacing.xs
  }
});
