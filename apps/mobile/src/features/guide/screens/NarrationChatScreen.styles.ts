import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// NAR-01 / NAR-02 in docs/design/ui-redesign/06-guide.html (`.ctx`, `.chat`, `.ai-head`, `.composer`, `.sheet`).
export const styles = StyleSheet.create({
  fill: { flex: 1, minHeight: 0 },
  chatLayout: { flex: 1, minHeight: 0, paddingHorizontal: 16, paddingTop: 4, width: "100%", maxWidth: 1000, alignSelf: "center" },
  transcript: { gap: 14, paddingBottom: 16, paddingTop: 12 },
  transcriptSection: { gap: 14 },
  assistantTurn: { gap: 8 },
  aiHead: { alignItems: "center", flexDirection: "row", gap: 8 },
  avatar: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 8, height: 24, justifyContent: "center", width: 24 },
  aiHeadText: { color: tokens.color.slateMuted, fontFamily: tokens.font.semibold, fontSize: 12 },
  // User turn whose text was withheld (UC-07): muted pill instead of the raw placeholder
  privateBubble: { alignItems: "center", backgroundColor: tokens.color.mist, flexDirection: "row", gap: 6 },
  privateText: { color: tokens.color.slate, flexShrink: 1, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 20 },
  proposalActions: { flexDirection: "row", alignItems: "center", gap: 8, borderTopWidth: 1, borderTopColor: tokens.color.mist, marginTop: 6, paddingTop: 8 },
  headerActions: { flexDirection: "row", gap: 6 },
  headerHit: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  // `.icon-btn`
  headerAction: { width: 40, height: 40, alignItems: "center", justifyContent: "center", borderRadius: 20, backgroundColor: tokens.color.card, borderColor: tokens.color.mist, borderWidth: 1, ...tokens.shadow.hairline },
  // `.ctx` pinned context card: 48px photo, overline + title, `.chip.sm.soft` "Đổi"
  context: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, flexDirection: "row", gap: 12, paddingHorizontal: 12, paddingVertical: 10, ...tokens.shadow.card },
  contextPhoto: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.md, height: 48, justifyContent: "center", overflow: "hidden", width: 48 },
  contextCopy: { flex: 1, minWidth: 0 },
  contextEyebrow: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 11, letterSpacing: 0.8, lineHeight: 16 },
  contextText: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 14, lineHeight: 22 },
  contextChange: { backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.pill, justifyContent: "center", minHeight: 32, paddingHorizontal: 12 },
  contextChangeText: { color: tokens.color.roamBlue, fontFamily: tokens.font.semibold, fontSize: 13 },
  // Empty state: centered `.itile.lg` + headline + supporting text
  welcome: { alignItems: "center", gap: 12, paddingTop: 24, paddingBottom: 8 },
  welcomeIcon: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.md, height: 56, justifyContent: "center", width: 56 },
  welcomeTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.headline, letterSpacing: -0.4, lineHeight: 27, textAlign: "center" },
  welcomeText: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20, textAlign: "center" },
  progress: { flexDirection: "row", gap: 10, alignItems: "center", padding: 12 },
  // `.banner.warn`
  archived: { backgroundColor: tokens.color.cautionWash, borderRadius: tokens.radius.lg, flexDirection: "row", gap: 12, padding: 14 },
  archivedCopy: { flex: 1 },
  archivedTitle: { color: tokens.color.cautionAmber, fontFamily: tokens.font.bold, fontSize: 13.5, marginBottom: 2 },
  archivedText: { color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  restore: { marginBottom: 14, marginTop: 8 },
  // `.composer`: white panel, rounded top, chips row + `.box` pill (input, mic, send)
  composerWrap: { backgroundColor: tokens.color.card, borderColor: tokens.color.mist, borderTopLeftRadius: 24, borderTopRightRadius: 24, borderTopWidth: 1, gap: 10, marginHorizontal: -16, paddingHorizontal: 16, paddingTop: 10 },
  quickChips: { gap: 8 },
  quickChip: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.pill, justifyContent: "center", minHeight: 32, paddingHorizontal: 12 },
  quickChipText: { color: tokens.color.roamBlue, fontFamily: tokens.font.semibold, fontSize: 13 },
  composer: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: 8, minHeight: 52, paddingBottom: 6, paddingLeft: 18, paddingRight: 6, paddingTop: 6 },
  send: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 20, height: 40, justifyContent: "center", width: 40 },
  sendDisabled: { opacity: 0.45 },
  citationRow: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 4 },
  citationBadge: { maxWidth: "100%" },
  composerRow: { flexDirection: "row", gap: 10, alignItems: "flex-end" },
  composerInput: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.regular, fontSize: 14, maxHeight: 112, minHeight: 40, minWidth: 0, paddingVertical: 9 },
  // `.sheet` bottom sheet with `.grab`
  composerOptions: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 12 },
  sheetTitle: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26 },
  sheetClose: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderRadius: 22, height: 44, justifyContent: "center", width: 44 },
  overlay: { flex: 1, backgroundColor: tokens.color.backdrop, justifyContent: "flex-end" },
  sheet: { backgroundColor: tokens.color.card, borderTopLeftRadius: 32, borderTopRightRadius: 32, width: "100%", maxHeight: "88%", overflow: "hidden", paddingTop: 12, ...tokens.shadow.nav },
  grab: { alignSelf: "center", backgroundColor: tokens.color.mistTrack, borderRadius: 2, height: 4, marginBottom: 6, width: 40 },
  sheetBody: { gap: 14, paddingBottom: 32, paddingHorizontal: 24, paddingTop: 8 },
  container: { gap: 16, paddingBottom: 24 },
  title: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26 },
  caption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 19 },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  rowCenter: { justifyContent: "center" },
  // `.banner.bad` style panel for errors and retries
  panel: { borderRadius: tokens.radius.lg, padding: 14, gap: 10, backgroundColor: tokens.color.alertWash },
  // `.chip` / `.chip.on`
  option: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.pill, borderWidth: 1, borderColor: tokens.color.mistTrack, paddingHorizontal: 16, paddingVertical: 8, minHeight: 40, justifyContent: "center" },
  selected: { backgroundColor: tokens.color.roamBlueWash, borderColor: tokens.color.roamBlue },
  optionText: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  input: { backgroundColor: tokens.color.skyGround, borderWidth: 1, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.md, minHeight: 52, color: tokens.color.inkSoft, fontFamily: tokens.font.regular, paddingHorizontal: 16, paddingVertical: 12, fontSize: 14 },
  question: { minHeight: 96, textAlignVertical: "top" },
  answer: { color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 22 },
  sources: { gap: 10 },
  source: { borderTopWidth: 1, borderTopColor: tokens.color.mist, paddingTop: 10, gap: 6 },
  link: { color: tokens.color.roamBlue, fontFamily: tokens.font.bold, fontSize: 13 },
  quote: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  error: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 21 },
  // NAR-02 location steps
  locationCenter: { alignItems: "flex-start", gap: 12, paddingVertical: 4 },
  locationIconWrap: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.md, height: 56, justifyContent: "center", width: 56 },
  locationCopy: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 22 },
  locationActions: { gap: 8, marginTop: 8, width: "100%" },
  farNotice: { backgroundColor: tokens.color.cautionWash, borderRadius: tokens.radius.lg, paddingHorizontal: 14, paddingVertical: 12 },
  farNoticeText: { color: tokens.color.inkSoft, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 20 },
  nearbyList: { gap: 8 },
  nearbyItem: { alignItems: "center", backgroundColor: tokens.color.skyGround, borderColor: "transparent", borderRadius: tokens.radius.md, borderWidth: 1.5, flexDirection: "row", gap: 10, justifyContent: "space-between", minHeight: 56, paddingHorizontal: 16, paddingVertical: 12 },
  nearbyItemLeft: { alignItems: "center", flex: 1, flexDirection: "row", gap: 10, minWidth: 0 },
  nearbyItemName: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.semibold, fontSize: 14 },
  nearbyDistance: { color: tokens.color.slateMuted, fontFamily: tokens.font.monoMedium, fontSize: 12.5 }
});
