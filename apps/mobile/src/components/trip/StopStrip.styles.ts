import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  row: { flexDirection: "row", marginTop: 14 },
  stop: { gap: 6 },
  stopGrow: { flex: 1 },
  last: { flexBasis: "auto", flexGrow: 0, flexShrink: 0 },
  line: { alignItems: "center", flexDirection: "row" },
  dot: { backgroundColor: tokens.color.card, borderColor: tokens.color.ink, borderRadius: 5, borderWidth: 2, height: 10, width: 10 },
  dotOn: { backgroundColor: tokens.color.ink },
  dash: { borderColor: "#B9B5AA", borderStyle: "dotted", borderTopWidth: 1.5, flex: 1 },
  code: { fontSize: 9.5 }
});
