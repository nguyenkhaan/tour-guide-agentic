import type { ReactNode } from "react";
import { GlassView, isLiquidGlassAvailable } from "expo-glass-effect";
import { Platform, StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";

import { styles } from "./FrostedSurface.styles";

export type FrostedIntensity = "card" | "pill" | "button";

type FrostedSurfaceProps = {
  children: ReactNode;
  intensity?: FrostedIntensity;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

const webBackdropStyle: ViewStyle | undefined = Platform.OS === "web"
  ? ({
      backdropFilter: "blur(18px) saturate(140%)",
      WebkitBackdropFilter: "blur(18px) saturate(140%)"
    } as unknown as ViewStyle)
  : undefined;

/** Cross-platform frosted glass surface: CSS backdrop-filter on web, Liquid Glass on supported iOS, dark translucent fallback elsewhere. */
export function FrostedSurface({ children, intensity = "card", style, testID }: FrostedSurfaceProps) {
  const nativeGlass = Platform.OS !== "web" && isLiquidGlassAvailable();
  const surfaceStyle =
    intensity === "button"
      ? nativeGlass
        ? styles.nativeButton
        : Platform.OS === "web"
          ? styles.webButton
          : styles.fallbackButton
      : intensity === "pill"
        ? nativeGlass
          ? styles.nativePill
          : Platform.OS === "web"
            ? styles.webCard
            : styles.fallbackCard
        : nativeGlass
          ? styles.nativeCard
          : Platform.OS === "web"
            ? styles.webCard
            : styles.fallbackCard;

  return (
    <View style={[styles.base, surfaceStyle, webBackdropStyle, style]} testID={testID}>
      {nativeGlass ? (
        <GlassView colorScheme="dark" glassEffectStyle="regular" pointerEvents="none" style={StyleSheet.absoluteFill} />
      ) : null}
      {children}
    </View>
  );
}

