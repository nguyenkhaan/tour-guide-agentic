import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";
import type { BadgeTone } from "./Badge";

export const badgeTextColors: Record<BadgeTone, string> = {
  green: tokens.color.verifiedGreen,
  lime: tokens.color.roamBlueDeep,
  clay: tokens.color.cautionAmber,
  red: tokens.color.alertRed,
  neutral: tokens.color.slate,
  sky: tokens.color.lagoonInk,
  blue: tokens.color.roamBlueDeep,
  lagoon: tokens.color.lagoonInk,
  white: tokens.color.inkSoft,
  ink: tokens.color.white
};

export const badgeToneStyles = StyleSheet.create({
  green: { backgroundColor: tokens.color.verifiedWash },
  lime: { backgroundColor: tokens.color.roamBlueWash },
  clay: { backgroundColor: tokens.color.cautionWash },
  red: { backgroundColor: tokens.color.alertWash },
  neutral: { backgroundColor: tokens.color.mist },
  sky: { backgroundColor: tokens.color.lagoonWash },
  blue: { backgroundColor: tokens.color.roamBlueWash },
  lagoon: { backgroundColor: tokens.color.lagoonWash },
  white: { backgroundColor: tokens.color.card },
  ink: { backgroundColor: tokens.color.roamBlue }
});

export const badgeLabelStyles = StyleSheet.create({
  green: { color: badgeTextColors.green },
  lime: { color: badgeTextColors.lime },
  clay: { color: badgeTextColors.clay },
  red: { color: badgeTextColors.red },
  neutral: { color: badgeTextColors.neutral },
  sky: { color: badgeTextColors.sky },
  blue: { color: badgeTextColors.blue },
  lagoon: { color: badgeTextColors.lagoon },
  white: { color: badgeTextColors.white },
  ink: { color: badgeTextColors.ink }
});

export const styles = StyleSheet.create({
  badge: {
    alignItems: "center",
    alignSelf: "flex-start",
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 4,
    minHeight: 22,
    paddingHorizontal: 10,
    paddingVertical: 4
  },
  label: {
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    lineHeight: 16
  }
});
