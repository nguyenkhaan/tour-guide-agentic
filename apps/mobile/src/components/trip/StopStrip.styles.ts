import { StyleSheet } from "react-native";

import { tokens } from "../../theme/tokens";

export const styles = StyleSheet.create({
  row: { flexDirection: "row", marginTop: 14 },
  stop: { flex: 1, gap: 6 },
  last: { flex: 0 },
  line: { alignItems: "center", flexDirection: "row" },
  dot: { backgroundColor: tokens.color.card, borderColor: tokens.color.ink, borderRadius: 5, borderWidth: 2, height: 10, width: 10 },
  dotOn: { backgroundColor: tokens.color.ink },
  dash: { borderColor: "#B9B5AA", borderStyle: "dotted", borderTopWidth: 1.5, flex: 1 },
  code: { fontSize: 9.5 }
});
