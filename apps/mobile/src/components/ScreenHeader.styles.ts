import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  row: { alignItems: "center", flexDirection: "row", gap: 12, marginBottom: 18, minHeight: 44 },
  back: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    height: 44,
    justifyContent: "center",
    width: 44,
    ...tokens.shadow.card
  },
  copy: { flex: 1, minWidth: 0 },
  title: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title,
    letterSpacing: -0.2
  },
  subtitle: {
    color: tokens.color.muted,
    fontFamily: tokens.font.monoSemibold,
    fontSize: 10.5,
    letterSpacing: 1.1,
    marginTop: 2,
    textTransform: "uppercase"
  },
  right: { flexShrink: 0 }
});
