import { DefaultTheme } from "@react-navigation/native";

import { tokens } from "./tokens";

export const theme = {
  navigation: {
    ...DefaultTheme,
    colors: {
      ...DefaultTheme.colors,
      background: tokens.color.bg,
      card: tokens.color.card,
      border: tokens.color.line,
      primary: tokens.color.green,
      text: tokens.color.ink
    }
  }
};
