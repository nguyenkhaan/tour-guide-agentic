import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";
import type { BadgeTone } from "./Badge";

export const badgeTextColors: Record<BadgeTone, string> = {
  green: tokens.color.greenDark,
  lime: tokens.color.limeInk,
  clay: tokens.color.clay,
  red: tokens.color.red,
  neutral: tokens.color.muted,
  sky: tokens.color.sky,
  white: tokens.color.ink,
  ink: tokens.color.white
};

export const badgeToneStyles = StyleSheet.create({
  green: { backgroundColor: tokens.color.greenSoft },
  lime: { backgroundColor: tokens.color.limeSoft },
  clay: { backgroundColor: tokens.color.claySoft },
  red: { backgroundColor: tokens.color.redSoft },
  neutral: { backgroundColor: tokens.color.sunk },
  sky: { backgroundColor: tokens.color.skySoft },
  white: { backgroundColor: tokens.color.card },
  ink: { backgroundColor: tokens.color.ink }
});

export const badgeLabelStyles = StyleSheet.create({
  green: { color: badgeTextColors.green },
  lime: { color: badgeTextColors.lime },
  clay: { color: badgeTextColors.clay },
  red: { color: badgeTextColors.red },
  neutral: { color: badgeTextColors.neutral },
  sky: { color: badgeTextColors.sky },
  white: { color: badgeTextColors.white },
  ink: { color: badgeTextColors.ink }
});

export const styles = StyleSheet.create({
  badge: {
    alignItems: "center",
    alignSelf: "flex-start",
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 5
  },
  label: {
    fontFamily: tokens.font.semibold,
    fontSize: 11.5
  }
});

