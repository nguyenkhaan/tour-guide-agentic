import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

// `.seg{background:sunk;border-radius:999px;padding:4px}` · `.seg div{padding:10px 0;13.5px/600}` · `.on{white;shadow}`
export const styles = StyleSheet.create({
  bar: { backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.pill, flexDirection: "row", padding: 4 },
  item: { alignItems: "center", borderRadius: tokens.radius.pill, flex: 1, justifyContent: "center", minHeight: 40, paddingVertical: 10 },
  itemActive: { backgroundColor: tokens.color.card, ...tokens.shadow.card },
  text: { color: tokens.color.muted, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  textActive: { color: tokens.color.ink }
});
