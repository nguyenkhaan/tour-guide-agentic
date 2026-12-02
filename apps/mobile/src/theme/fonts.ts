import {
  BeVietnamPro_400Regular,
  BeVietnamPro_500Medium,
  BeVietnamPro_500Medium_Italic,
  BeVietnamPro_600SemiBold,
  BeVietnamPro_700Bold,
  BeVietnamPro_800ExtraBold
} from "@expo-google-fonts/be-vietnam-pro";
import {
  JetBrainsMono_500Medium,
  JetBrainsMono_600SemiBold
} from "@expo-google-fonts/jetbrains-mono";
import { useFonts } from "expo-font";

export const appFonts = {
  BeVietnamPro_400Regular,
  BeVietnamPro_500Medium,
  BeVietnamPro_500Medium_Italic,
  BeVietnamPro_600SemiBold,
  BeVietnamPro_700Bold,
  BeVietnamPro_800ExtraBold,
  JetBrainsMono_500Medium,
  JetBrainsMono_600SemiBold
};

export function useAppFonts() {
  return useFonts(appFonts);
}

