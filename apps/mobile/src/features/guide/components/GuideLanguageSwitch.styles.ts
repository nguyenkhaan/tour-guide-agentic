import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// `.seg.sm` (VI / EN) from 06-guide.html GD-01.
export const styles = StyleSheet.create({
  group: { alignItems: "center", backgroundColor: "rgba(226, 232, 240, 0.6)", borderRadius: tokens.radius.md, flexDirection: "row", gap: 4, padding: 4 },
  segment: { alignItems: "center", borderRadius: 12, height: 34, justifyContent: "center", minWidth: 40, paddingHorizontal: 10 },
  segmentActive: { backgroundColor: tokens.color.roamBlue, ...tokens.shadow.hairline },
  label: { color: tokens.color.slate, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  labelActive: { color: tokens.color.white, fontFamily: tokens.font.bold }
});
