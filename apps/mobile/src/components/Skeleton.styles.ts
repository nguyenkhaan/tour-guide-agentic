import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

// `.sk` placeholders from docs/design/ui-redesign/assets/ds.css.
export const styles = StyleSheet.create({
  group: { gap: 12 },
  block: { backgroundColor: tokens.color.mist },
  list: { gap: 12 },
  card: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, flexDirection: "row", gap: 12, padding: 14, ...tokens.shadow.card },
  textCard: { alignItems: "flex-start", flexDirection: "column", gap: 8, paddingHorizontal: 16 },
  cardCopy: { flex: 1, gap: 8, minWidth: 0 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  gridCell: { backgroundColor: tokens.color.mist, borderRadius: tokens.radius.xl, flexBasis: "47%", flexGrow: 1, justifyContent: "flex-end", overflow: "hidden", padding: 8 },
  gridCaption: { backgroundColor: tokens.color.card, borderRadius: 16, gap: 6, paddingHorizontal: 12, paddingVertical: 10 }
});
