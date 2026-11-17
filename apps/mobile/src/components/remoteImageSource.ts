import { Platform, type ImageURISource } from "react-native";

/**
 * Wikimedia (thumb/upload.wikimedia.org) answers 403 to the default Android/iOS HTTP client
 * user agent (e.g. "okhttp/4.x"), so native images stayed on the placeholder. Its user-agent
 * policy asks clients to identify themselves; browsers already send a real UA and must not
 * override it, so the header is added on native platforms only.
 */
export const IMAGE_USER_AGENT = "TourGuideAgent/1.0 (mobile demo; educational project)";

export function remoteImageSource(uri: string): ImageURISource {
  if (Platform.OS === "web") return { uri };
  return { uri, headers: { "User-Agent": IMAGE_USER_AGENT } };
}
