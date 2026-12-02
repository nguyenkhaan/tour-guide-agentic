import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// Mirrors docs/html/31-quyen-rieng-tu.html.
export const styles = StyleSheet.create({
  notice: { marginBottom: 14 },
  card: { marginTop: 10 },
  group: { marginTop: 22 },
  row: { alignItems: "center", flexDirection: "row", gap: 14 },
  copy: { flex: 1, minWidth: 0 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  caption: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 17.5 },
  toggle: { backgroundColor: tokens.color.green, borderRadius: 14, height: 28, width: 48 },
  knob: { backgroundColor: tokens.color.white, borderRadius: 11, height: 22, position: "absolute", right: 3, top: 3, width: 22 },
  divider: { backgroundColor: tokens.color.line, height: 1, marginVertical: 16 },
  note: { alignItems: "center", flexDirection: "row", gap: 8 },
  noteText: { color: tokens.color.muted, flex: 1, fontFamily: tokens.font.regular, fontSize: tokens.type.small },
  kvCard: { paddingHorizontal: 18, paddingVertical: 4 },
  kv: { flexDirection: "row", gap: 12, justifyContent: "space-between", paddingVertical: 13 },
  kvBorder: { borderBottomColor: tokens.color.line, borderBottomWidth: 1 },
  kvKey: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 14 },
  kvValue: { color: tokens.color.ink, flexShrink: 1, fontFamily: tokens.font.semibold, fontSize: 14, textAlign: "right" },
  kvMono: { fontFamily: tokens.font.monoSemibold },
  delete: { marginTop: 20 }
});
