import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  active: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold
  },
  activeBar: {
    backgroundColor: "transparent",
    borderRadius: 2,
    height: 3,
    width: 16
  },
  activeBarOn: {
    backgroundColor: tokens.color.green
  },
  centerFab: {
    alignItems: "center",
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.pill,
    height: 52,
    justifyContent: "center",
    marginTop: -22,
    width: 52,
    ...tokens.shadow.floating
  },
  centerFabActive: {
    backgroundColor: tokens.color.green,
    transform: [{ scale: 1.04 }]
  },
  centerTab: {
    gap: 3,
    justifyContent: "flex-end",
    paddingBottom: 6
  },
  container: {
    backgroundColor: "rgba(255,255,255,0.96)",
    borderColor: tokens.color.line,
    borderRadius: 26,
    borderWidth: 1,
    flexDirection: "row",
    marginHorizontal: 14,
    marginVertical: 10,
    minHeight: 70,
    paddingHorizontal: 6,
    ...tokens.shadow.floating
  },
  glass: {
    borderRadius: 26,
    bottom: 0,
    left: 0,
    position: "absolute",
    right: 0,
    top: 0
  },
  iconWrap: {
    alignItems: "center",
    height: 26,
    justifyContent: "center",
    width: 40
  },
  label: {
    color: tokens.color.faint,
    fontFamily: tokens.font.semibold,
    fontSize: 10.5
  },
  nativeContainer: {
    backgroundColor: "transparent",
    borderColor: "transparent"
  },
  tab: {
    alignItems: "center",
    flex: 1,
    gap: 3,
    justifyContent: "center",
    minHeight: tokens.size.touchTarget,
    minWidth: 0,
    paddingVertical: 6
  },
  tabPressed: {
    opacity: 0.78,
    transform: [{ scale: 0.96 }]
  }
});
