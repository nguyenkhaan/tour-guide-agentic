import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

// `.dialog` in docs/design/ui-redesign/assets/ds.css.
export const styles = StyleSheet.create({
  backdrop: { alignItems: "center", backgroundColor: tokens.color.backdrop, flex: 1, justifyContent: "center", padding: tokens.spacing.lg },
  card: { alignItems: "flex-start", backgroundColor: tokens.color.card, borderRadius: tokens.radius.sheet, maxWidth: 420, padding: 24, width: "100%", ...tokens.shadow.hero },
  title: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26, marginTop: 16 },
  message: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 22, marginTop: 8 },
  actions: { alignSelf: "stretch", gap: 8, marginTop: 20 }
});
