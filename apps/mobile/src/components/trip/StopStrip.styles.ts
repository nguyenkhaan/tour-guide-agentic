import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  row: { flexDirection: "row", marginTop: 10 },
  stop: { gap: 4 },
  stopGrow: { flex: 1 },
  last: { flexBasis: "auto", flexGrow: 0, flexShrink: 0 },
  line: { alignItems: "center", flexDirection: "row" },
  dot: { backgroundColor: tokens.color.card, borderColor: tokens.color.roamBlue, borderRadius: 5, borderWidth: 2, height: 10, width: 10 },
  dotOn: { backgroundColor: tokens.color.roamBlue },
  dash: { backgroundColor: tokens.color.mistTrack, flex: 1, height: 2 },
  code: { color: tokens.color.slateMuted, fontSize: 10.5 }
});
