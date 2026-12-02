import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

// `.li{background:#fff;border-radius:22px;padding:14px 16px;gap:14px}` · `.li b{15px}` · `.li small{12.5px muted;lh 1.4}`
export const styles = StyleSheet.create({
  row: { alignItems: "center", backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, flexDirection: "row", gap: 14, paddingHorizontal: 16, paddingVertical: 14, ...tokens.shadow.card },
  dark: { backgroundColor: tokens.color.ink },
  pressed: { opacity: 0.86 },
  copy: { flex: 1, minWidth: 0 },
  eyebrow: { fontSize: 9.5 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: tokens.type.body },
  titleDark: { color: tokens.color.white },
  caption: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: tokens.type.small, lineHeight: 17.5, marginTop: 2 },
  captionDark: { color: "rgba(255,255,255,0.7)" },
  danger: { color: tokens.color.red },
  end: { flexShrink: 0, marginLeft: "auto" }
});
