import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// SES-01 / SES-02 in docs/design/ui-redesign/07-sessions.html.
export const styles = StyleSheet.create({
  // Same padding as AppScreen's scroll, plus room for the floating FAB.
  scrollContent: { flexGrow: 1, paddingBottom: 96, paddingHorizontal: tokens.spacing.lg, paddingTop: tokens.spacing.sm },
  content: { gap: tokens.spacing.md },
  // `.banner.info`
  banner: { alignItems: "flex-start", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.lg, flexDirection: "row", gap: 12, padding: 14 },
  bannerText: { color: tokens.color.roamBlueDeep, flex: 1, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20 },
  hint: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12, marginBottom: -4, textAlign: "center" },
  list: { gap: 12, marginTop: 4 },
  // `.sess`
  card: { alignItems: "flex-start", backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, flexDirection: "row", gap: 12, padding: 14, ...tokens.shadow.card },
  cardArchived: { opacity: 0.75 },
  pressed: { opacity: 0.86 },
  icon: { alignItems: "center", borderRadius: tokens.radius.md, height: 48, justifyContent: "center", width: 48 },
  iconBlue: { backgroundColor: tokens.color.roamBlueWash },
  iconLagoon: { backgroundColor: tokens.color.lagoonWash },
  iconMist: { backgroundColor: tokens.color.mist },
  cardCopy: { flex: 1, minWidth: 0 },
  titleRow: { alignItems: "baseline", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  cardTitle: { color: tokens.color.inkSoft, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: 15, lineHeight: 22 },
  time: { color: tokens.color.slateMuted, fontFamily: tokens.font.semibold, fontSize: 11.5 },
  summary: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 13.5, lineHeight: 19, marginBottom: 6, marginTop: 2 },
  // `.badge.mist`
  place: { alignItems: "center", alignSelf: "flex-start", backgroundColor: tokens.color.mist, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, maxWidth: "100%", minHeight: 22, paddingHorizontal: 9, paddingVertical: 3 },
  placeText: { color: tokens.color.slate, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: 11 },
  // Floating layer above the bottom nav: `.snack` and `.fab-ext`
  overlay: { alignItems: "flex-end", bottom: 0, gap: 12, left: 0, paddingBottom: 16, paddingHorizontal: 16, position: "absolute", right: 0 },
  snack: { alignItems: "center", alignSelf: "stretch", backgroundColor: tokens.color.ink, borderRadius: tokens.radius.md, flexDirection: "row", gap: 12, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.hero },
  snackText: { color: tokens.color.white, flex: 1, fontFamily: tokens.font.medium, fontSize: 14 },
  snackAction: { color: tokens.color.roamBlueLight, fontFamily: tokens.font.bold, fontSize: 14 },
  fab: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 32, flexDirection: "row", gap: 8, height: 56, marginRight: 8, paddingLeft: 18, paddingRight: 22, ...tokens.shadow.cta },
  fabText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 15 },
  // `.sheet`
  sheetOverlay: { backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "flex-end" },
  sheetDismiss: { flex: 1 },
  sheet: { backgroundColor: tokens.color.card, borderTopLeftRadius: 32, borderTopRightRadius: 32, paddingBottom: 32, paddingHorizontal: 24, paddingTop: 12, ...tokens.shadow.nav },
  grab: { alignSelf: "center", backgroundColor: tokens.color.mistTrack, borderRadius: 2, height: 4, marginBottom: 18, width: 40 },
  sheetTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 28 },
  sheetBody: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 15, lineHeight: 22, marginTop: 8 },
  sheetActions: { gap: 8, marginTop: 20 },
  // Long-press action list (`.group` rows with itile)
  menu: { backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.xl, marginTop: 16, overflow: "hidden" },
  menuRow: { alignItems: "center", flexDirection: "row", gap: 14, minHeight: 64, paddingHorizontal: 16, paddingVertical: 12 },
  menuIcon: { alignItems: "center", borderRadius: tokens.radius.sm, height: 40, justifyContent: "center", width: 40 },
  menuTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 15, lineHeight: 22 },
  menuCaption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12.5, lineHeight: 17 },
  menuCancel: { marginTop: 16 },
  // Rename field (`.input`)
  input: { backgroundColor: tokens.color.skyGround, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 16, marginTop: 16, minHeight: 56, paddingHorizontal: 16 },
  counter: { alignSelf: "flex-end", color: tokens.color.slateMuted, fontFamily: tokens.font.monoMedium, fontSize: 12, marginTop: 6 },
  renameError: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13.5, lineHeight: 20, marginTop: 8 }
});
