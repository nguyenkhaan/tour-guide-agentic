import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

// `.navB{left:14px;right:14px;bottom:14px;height:96px}` with a 70px white bar, a notch of depth 38
// and the 58px center button sitting 42px above the bar's bottom edge.
export const styles = StyleSheet.create({
  wrap: { height: 96, marginBottom: 14, marginHorizontal: 14 },
  bar: {
    backgroundColor: tokens.color.card,
    borderRadius: 26,
    bottom: 0,
    height: 70,
    left: 0,
    position: "absolute",
    right: 0,
    shadowColor: tokens.color.ink,
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.14,
    shadowRadius: 18,
    elevation: 6
  },
  notch: {
    alignSelf: "center",
    backgroundColor: tokens.color.bg,
    borderRadius: 38,
    height: 76,
    position: "absolute",
    top: -12,
    width: 76,
    elevation: 7
  },
  items: { alignItems: "center", bottom: 0, flexDirection: "row", height: 70, left: 0, paddingBottom: 6, paddingHorizontal: 4, position: "absolute", right: 0, elevation: 8 },
  tab: { alignItems: "center", flex: 1, gap: 5, height: "100%", justifyContent: "center", minWidth: 0 },
  centerTab: { justifyContent: "flex-end", paddingTop: 30 },
  tabPressed: { opacity: 0.78 },
  label: { color: tokens.color.faint, fontFamily: tokens.font.semibold, fontSize: 10.5 },
  active: { color: tokens.color.ink },
  activeBar: { backgroundColor: "transparent", borderRadius: 2, height: 3, width: 16 },
  activeBarOn: { backgroundColor: tokens.color.green },
  centerFab: {
    alignItems: "center",
    alignSelf: "center",
    backgroundColor: tokens.color.ink,
    borderRadius: 29,
    bottom: 42,
    height: 58,
    justifyContent: "center",
    position: "absolute",
    width: 58,
    shadowColor: tokens.color.ink,
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.28,
    shadowRadius: 16,
    elevation: 9
  },
  centerFabActive: { backgroundColor: tokens.color.green, transform: [{ scale: 1.06 }] }
});
