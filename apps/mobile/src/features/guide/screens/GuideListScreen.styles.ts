import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  container: { paddingBottom: 14 },
  listContent: { paddingBottom: tokens.spacing.xl, paddingHorizontal: 20, paddingTop: 10 },
  // `.input` with search icon
  search: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.input, flexDirection: "row", gap: 10, height: 54, paddingHorizontal: 18 },
  searchInput: { color: tokens.color.ink, flex: 1, fontFamily: tokens.font.regular, fontSize: 15, minWidth: 0, paddingVertical: 8 },
  // `.hchips` (bleeds to the screen edge)
  chipScroll: { marginHorizontal: -20, marginTop: 14 },
  chipRow: { gap: 8, paddingHorizontal: 20 },
  chip: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderRadius: tokens.radius.pill, borderWidth: 1.5, flexDirection: "row", gap: 6, height: 40, paddingHorizontal: 16 },
  chipActive: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  chipText: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  chipTextActive: { color: tokens.color.white },
  qaRow: { marginBottom: 2, marginTop: 16 },
  qaIcon: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: tokens.radius.icon, height: 46, justifyContent: "center", width: 46 },
  // `.sec{margin:30px 0 14px}`
  sec: { alignItems: "baseline", flexDirection: "row", justifyContent: "space-between", marginBottom: 0, marginTop: 30 },
  secTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.section, letterSpacing: -0.3 },
  secMeta: { color: tokens.color.muted, fontFamily: tokens.font.semibold, fontSize: 13 },
  gridRow: { gap: 12, marginBottom: 12 },
  // `.ph` photo card: height 200, radius 24, white label docked at the bottom
  card: { backgroundColor: tokens.color.photoFallback, borderRadius: tokens.radius.xl, flex: 1, height: 200, maxWidth: "50%", overflow: "hidden" },
  pressed: { opacity: 0.9 },
  mark: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 16, height: 32, justifyContent: "center", position: "absolute", right: 10, top: 10, width: 32 },
  plabel: { backgroundColor: tokens.color.card, borderRadius: 16, bottom: 8, left: 8, paddingHorizontal: 12, paddingVertical: 10, position: "absolute", right: 8 },
  cardTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14, letterSpacing: -0.2 },
  metaRow: { alignItems: "center", flexDirection: "row", gap: 4, marginTop: 2 },
  meta: { color: tokens.color.muted, flexShrink: 1, fontFamily: tokens.font.regular, fontSize: 12 }
});
