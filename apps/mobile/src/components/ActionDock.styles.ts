import { StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

export const styles = StyleSheet.create({
  dock: {
    backgroundColor: tokens.color.skyGround,
    gap: 10,
    paddingBottom: 16,
    paddingHorizontal: 24,
    paddingTop: 16
  },
  white: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderTopLeftRadius: 32,
    borderTopRightRadius: 32,
    borderTopWidth: 1,
    ...tokens.shadow.nav
  }
});
