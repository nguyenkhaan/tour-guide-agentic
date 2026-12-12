import { DefaultTheme } from "@react-navigation/native";

import { tokens } from "./tokens";

export const theme = {
  navigation: {
    ...DefaultTheme,
    colors: {
      ...DefaultTheme.colors,
      background: tokens.color.skyGround,
      card: tokens.color.card,
      border: tokens.color.mist,
      primary: tokens.color.roamBlue,
      text: tokens.color.ink
    }
  }
};
