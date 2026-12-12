import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  label: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16,
    marginBottom: tokens.spacing.sm
  },
  segment: {
    backgroundColor: tokens.color.mistTrack,
    borderRadius: tokens.radius.pill,
    flex: 1,
    height: 5
  },
  segmentActive: {
    backgroundColor: tokens.color.roamBlue
  },
  segmentDone: {
    backgroundColor: tokens.color.roamBlueLight
  },
  track: {
    flexDirection: "row",
    gap: 6,
    width: "100%"
  },
  wrapper: { width: "100%" }
});
