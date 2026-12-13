import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

// `.ask-card` linear-gradient(135deg, blue, blue-deep) (D-UI-3).
const askGradient = {
  experimental_backgroundImage: "linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%)"
} as unknown as ViewStyle;

// Matches GD-01 in docs/design/ui-redesign/06-guide.html.
export const styles = StyleSheet.create({
  container: { paddingBottom: 12 },
  listContent: { paddingBottom: tokens.spacing.xl, paddingHorizontal: 24, paddingTop: 4 },
  // `.search`: 52px pill, white, mist border, card shadow; `.mic` slot holds `tune`
  search: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    height: 52,
    marginTop: 4,
    paddingLeft: 20,
    paddingRight: 6,
    ...tokens.shadow.card
  },
  searchInput: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.regular, fontSize: 14, minWidth: 0, paddingVertical: 8 },
  searchClear: { alignItems: "center", height: 40, justifyContent: "center", width: 32 },
  searchTune: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: 20, height: 40, justifyContent: "center", width: 40 },
  searchTuneOn: { backgroundColor: tokens.color.roamBlue },
  // `.chips.nowrap` bleeding to the screen edge
  chipScroll: { marginHorizontal: -24, marginTop: 16 },
  chipRow: { gap: 8, paddingHorizontal: 24 },
  // `.ask-card`
  askCard: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.sheet,
    flexDirection: "row",
    gap: 14,
    marginTop: 20,
    padding: 18,
    ...askGradient,
    ...tokens.shadow.cta
  },
  askIcon: { alignItems: "center", backgroundColor: "rgba(255, 255, 255, 0.2)", borderRadius: tokens.radius.sm, height: 44, justifyContent: "center", width: 44 },
  askCopy: { flex: 1, minWidth: 0 },
  askTitle: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 15, lineHeight: 22 },
  askCaption: { color: tokens.color.white, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19, marginTop: 2 },
  sec: { alignItems: "center", flexDirection: "row", justifyContent: "space-between", marginTop: 24 },
  secTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26 },
  secMeta: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 12 },
  skeleton: { marginTop: 24 },
  gridRow: { gap: 12, marginBottom: 12 },
  // `.feat`: 210px photo card, radius 24, white caption box docked at the bottom
  card: { backgroundColor: tokens.color.mist, borderRadius: tokens.radius.xl, flex: 1, height: 210, maxWidth: "50%", overflow: "hidden", ...tokens.shadow.card },
  pressed: { opacity: 0.9 },
  mark: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: 17, height: 34, justifyContent: "center", position: "absolute", right: 10, top: 10, width: 34 },
  plabel: { backgroundColor: tokens.color.card, borderRadius: 16, bottom: 8, left: 8, paddingHorizontal: 12, paddingVertical: 10, position: "absolute", right: 8 },
  cardTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 13.5, lineHeight: 18 },
  metaRow: { alignItems: "center", flexDirection: "row", gap: 4, marginTop: 2 },
  meta: { color: tokens.color.slateMuted, flexShrink: 1, fontFamily: tokens.font.medium, fontSize: 12, lineHeight: 16 }
});
