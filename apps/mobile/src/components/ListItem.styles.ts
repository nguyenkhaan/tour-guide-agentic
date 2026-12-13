import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    flexDirection: "row",
    gap: 14,
    minHeight: 64,
    paddingHorizontal: tokens.spacing.md,
    paddingVertical: 14,
    ...tokens.shadow.card
  },
  dark: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  pressed: { opacity: 0.88 },
  copy: { flex: 1, minWidth: 0 },
  eyebrow: { fontSize: tokens.type.overline },
  title: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.subtitle, lineHeight: 22 },
  titleDark: { color: tokens.color.white },
  caption: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: tokens.type.meta, lineHeight: 18, marginTop: 2 },
  captionDark: { color: "rgba(255,255,255,0.75)" },
  danger: { color: tokens.color.alertRed },
  end: { flexShrink: 0, marginLeft: "auto" }
});
