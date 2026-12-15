import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors the general travel assistant look from NarrationChatScreen (06-guide.html: `.ctx`, `.chat`,
// `.ai-head`, `.composer`, `.sheet`); message bubbles come from ChatParts.styles.
export const styles = StyleSheet.create({
  chatLayout: { flex: 1, minHeight: 0, paddingHorizontal: 16, paddingTop: 4, width: "100%", maxWidth: 1000, alignSelf: "center" },
  fill: { flex: 1, minHeight: 0 },
  transcript: { gap: 14, paddingBottom: 16, paddingTop: 12 },
  transcriptSection: { gap: 14 },
  turn: { gap: 8 },
  // Empty state: centered `.itile.lg` + headline + supporting text + chips
  welcome: { alignItems: "center", gap: 12, paddingTop: 24, paddingBottom: 8 },
  welcomeIcon: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.md, height: 56, justifyContent: "center", width: 56 },
  welcomeTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.headline, letterSpacing: -0.4, lineHeight: 27, textAlign: "center" },
  welcomeText: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20, textAlign: "center" },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  rowCenter: { justifyContent: "center" },
  // `.ai-head`
  aiHead: { alignItems: "center", flexDirection: "row", gap: 8 },
  avatar: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 8, height: 24, justifyContent: "center", width: 24 },
  aiHeadText: { color: tokens.color.slateMuted, fontFamily: tokens.font.semibold, fontSize: 12 },
  pendingBubble: { opacity: 0.75 },
  privateBubble: { alignItems: "center", backgroundColor: tokens.color.mist, flexDirection: "row", gap: 6 },
  privateText: { color: tokens.color.slate, flexShrink: 1, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 20 },
  metaText: { alignSelf: "flex-end", color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12, marginTop: -6 },
  // `.ctx` pinned context card for the selected trip
  context: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, flexDirection: "row", gap: 12, paddingHorizontal: 12, paddingVertical: 10, ...tokens.shadow.card },
  contextPhoto: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.md, height: 48, justifyContent: "center", width: 48 },
  contextCopy: { flex: 1, minWidth: 0 },
  contextAction: { backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.pill, justifyContent: "center", minHeight: 32, paddingHorizontal: 12 },
  contextActionText: { color: tokens.color.roamBlue, fontFamily: tokens.font.semibold, fontSize: 13 },
  contextEyebrow: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 11, letterSpacing: 0.8, lineHeight: 16 },
  contextText: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14, lineHeight: 22 },
  // Trip choices inside an assistant bubble (`.nearby` list rows)
  choiceList: { gap: 8, marginTop: 2 },
  choiceCard: { backgroundColor: tokens.color.skyGround, borderColor: "transparent", borderRadius: tokens.radius.md, borderWidth: 1.5, gap: 2, minHeight: 56, paddingHorizontal: 14, paddingVertical: 10 },
  choiceCardDone: { opacity: 0.55 },
  choiceHead: { alignItems: "center", flexDirection: "row", gap: 8 },
  choiceBadge: { backgroundColor: tokens.color.roamBlue, borderRadius: tokens.radius.pill, color: tokens.color.white, fontFamily: tokens.font.semibold, fontSize: 11, overflow: "hidden", paddingHorizontal: 8, paddingVertical: 2 },
  choiceCardSelected: { backgroundColor: tokens.color.roamBlueWash, borderColor: tokens.color.roamBlue },
  choiceTitle: { flexShrink: 1, color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 14 },
  choiceMeta: { color: tokens.color.slateMuted, fontFamily: tokens.font.monoMedium, fontSize: 12.5 },
  pressed: { opacity: 0.75 },
  loadMoreButton: { alignSelf: "flex-start", paddingVertical: 6 },
  link: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: 13 },
  sourceButton: { alignSelf: "flex-start", paddingVertical: 2 },
  // `.banner.bad` style panel for errors and retries
  panel: { backgroundColor: tokens.color.alertWash, borderRadius: tokens.radius.lg, gap: 10, marginBottom: 10, padding: 14 },
  error: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 21 },
  caption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 19 },
  // `.composer`: white panel, rounded top, `.box` pill (input, mic, send)
  composerWrap: { backgroundColor: tokens.color.card, borderColor: tokens.color.mist, borderTopLeftRadius: 24, borderTopRightRadius: 24, borderTopWidth: 1, gap: 10, marginHorizontal: -16, paddingHorizontal: 16, paddingTop: 10 },
  composer: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: 8, minHeight: 52, paddingBottom: 6, paddingLeft: 18, paddingRight: 6, paddingTop: 6 },
  composerInput: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.regular, fontSize: 14, maxHeight: 112, minHeight: 40, minWidth: 0, paddingVertical: 9 },
  send: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 20, height: 40, justifyContent: "center", width: 40 },
  stop: { backgroundColor: tokens.color.inkSoft },
  sendDisabled: { opacity: 0.45 },
  // `.sheet` bottom sheet with `.grab`
  overlay: { flex: 1, backgroundColor: tokens.color.backdrop, justifyContent: "flex-end" },
  sheet: { backgroundColor: tokens.color.card, borderTopLeftRadius: 32, borderTopRightRadius: 32, maxHeight: "88%", overflow: "hidden", paddingTop: 12, width: "100%", ...tokens.shadow.nav },
  grab: { alignSelf: "center", backgroundColor: tokens.color.mistTrack, borderRadius: 2, height: 4, marginBottom: 6, width: 40 },
  sheetHeader: { alignItems: "center", flexDirection: "row", gap: 12, justifyContent: "space-between", paddingHorizontal: 24, paddingTop: 8 },
  sheetTitle: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26 },
  sheetClose: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  sourceList: { gap: 10, paddingBottom: 32, paddingHorizontal: 24, paddingTop: 8 },
  sourceItem: { borderTopColor: tokens.color.mist, borderTopWidth: 1, gap: 6, paddingTop: 10 },
  sourceTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14, lineHeight: 21 },
  sourceMeta: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12.5 },
  quote: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 }
});
