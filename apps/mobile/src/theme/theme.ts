import { DefaultTheme } from "@react-navigation/native";

import { tokens } from "./tokens";

export const theme = {
  navigation: {
    ...DefaultTheme,
    colors: {
      ...DefaultTheme.colors,
      background: tokens.color.background,
      card: tokens.color.surface,
      border: tokens.color.border,
      primary: tokens.color.primary,
      text: tokens.color.text
    }
  }
};
