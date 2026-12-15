import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../theme/tokens";

// `.bnav` in docs/design/ui-redesign/assets/ds.css & DESIGN.md:
// 72px white bar, border-radius 40px, 16px horizontal margin, 12px bottom margin,
// active regular tab has 40px #2563EB circle, center FAB is 56px raised above bar with 4px white border.
const fabGradientStyle = {
  experimental_backgroundImage: tokens.gradient.fab
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  wrap: {
    height: 92,
    marginBottom: 12,
    marginHorizontal: tokens.spacing.md
  },
  bar: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.hero,
    borderWidth: 1,
    bottom: 0,
    height: tokens.size.footer,
    left: 0,
    position: "absolute",
    right: 0,
    ...tokens.shadow.nav
  },
  items: {
    alignItems: "center",
    bottom: 0,
    elevation: 9,
    flexDirection: "row",
    height: tokens.size.footer,
    left: 0,
    paddingHorizontal: 6,
    position: "absolute",
    right: 0
  },
  tab: {
    alignItems: "center",
    flex: 1,
    gap: 2,
    height: "100%",
    justifyContent: "center",
    minWidth: 0
  },
  centerTab: {
    height: 92,
    marginTop: -20,
    justifyContent: "flex-end",
    paddingBottom: 9
  },
  tabPressed: { opacity: 0.78 },
  iconWrap: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    height: 40,
    justifyContent: "center",
    marginTop: -4,
    width: 40
  },
  iconWrapActive: {
    backgroundColor: tokens.color.roamBlue,
    shadowColor: tokens.color.roamBlue,
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.45,
    shadowRadius: 12,
    elevation: 4
  },
  label: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 10.5,
    letterSpacing: 0.3,
    lineHeight: 14,
    textTransform: "uppercase"
  },
  active: {
    color: tokens.color.roamBlue
  },
  centerFab: {
    alignItems: "center",
    alignSelf: "center",
    backgroundColor: tokens.color.roamBlueBright,
    borderColor: tokens.color.white,
    borderRadius: tokens.radius.pill,
    borderWidth: 4,
    bottom: 34,
    height: 56,
    justifyContent: "center",
    position: "absolute",
    width: 56,
    ...tokens.shadow.cta,
    elevation: 10
  },
  centerFabGradient: fabGradientStyle,
  centerFabActive: {
    backgroundColor: tokens.color.roamBlue
  },
  centerFabPressed: {
    transform: [{ scale: 0.96 }]
  }
});
