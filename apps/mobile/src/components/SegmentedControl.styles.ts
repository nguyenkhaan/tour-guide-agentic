import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

// `.seg` in docs/design/ui-redesign/assets/ds.css
export const styles = StyleSheet.create({
  bar: {
    backgroundColor: "rgba(226,232,240,0.6)",
    borderRadius: tokens.radius.md,
    flexDirection: "row",
    gap: 4,
    padding: 6
  },
  item: {
    alignItems: "center",
    borderRadius: tokens.radius.sm,
    flex: 1,
    justifyContent: "center",
    minHeight: 40,
    paddingVertical: 8
  },
  itemActive: {
    backgroundColor: tokens.color.roamBlue,
    shadowColor: tokens.color.ink,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.1,
    shadowRadius: 6,
    elevation: 2
  },
  text: {
    color: tokens.color.slate,
    fontFamily: tokens.font.semibold,
    fontSize: tokens.type.body,
    lineHeight: 20
  },
  textActive: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold
  }
});
