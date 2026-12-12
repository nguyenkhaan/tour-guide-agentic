import { Platform } from "react-native";

/**
 * The web build has no native Animated module: asking for the native driver there only logs
 * "useNativeDriver is not supported" and falls back to JS. Use it on Android/iOS only.
 */
export const USE_NATIVE_DRIVER = Platform.OS !== "web";
