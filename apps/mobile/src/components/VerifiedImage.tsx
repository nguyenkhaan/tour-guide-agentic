import { useEffect, useState } from "react";
import { Image, Text, View, type StyleProp, type ViewStyle } from "react-native";

import type { components } from "../api/generated/schema";
import { poiCategoryMeta } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./VerifiedImage.styles";
import { remoteImageSource } from "./remoteImageSource";

type PoiImage = components["schemas"]["DestinationPoiImageSummary"];

type VerifiedImageProps = {
  image?: PoiImage | null;
  fallbackLabel: string;
  /** POI category; picks the fallback icon so a missing photo still says what the place is. */
  category?: string | null;
  aspectRatio?: number;
  /** Compact fallback shows only the category icon (thumbnails). */
  compact?: boolean;
  showAttribution?: boolean;
  /** Fills a fixed-size photo frame (`.ph`) instead of using `aspectRatio`. */
  fill?: boolean;
  style?: StyleProp<ViewStyle>;
  /** Called once when the remote image fails, so a caller can switch to its next image. */
  onLoadError?: (url: string) => void;
  testID?: string;
};

/**
 * Shows the POI image delivered by the API (primary images come from the reviewed catalog
 * with source and license). Missing or failed images fall back to a category illustration
 * of the same size, so layout never shifts.
 */
export function VerifiedImage({ image, fallbackLabel, category, aspectRatio = 1.55, compact = false, showAttribution = false, fill = false, style, onLoadError, testID }: VerifiedImageProps) {
  const url = image?.image_url ?? null;
  const [failed, setFailed] = useState(false);
  useEffect(() => { setFailed(false); }, [url]);
  const { Icon, label } = poiCategoryMeta(category);

  if (!url || failed) {
    return (
      <View accessibilityLabel={`${label}: ${fallbackLabel}`} style={[styles.fallback, fill ? styles.fill : { aspectRatio }, style]} testID={testID}>
        <Icon color={tokens.color.primary} size={compact ? 26 : 34} strokeWidth={1.8} />
        {compact ? null : <Text numberOfLines={1} style={styles.fallbackText}>{label}</Text>}
      </View>
    );
  }
  const credit = image?.attribution ?? image?.license ?? null;
  return (
    <View style={[styles.frame, fill ? styles.fill : { aspectRatio }, style]} testID={testID}>
      <Image accessibilityLabel={fallbackLabel} onError={() => { setFailed(true); onLoadError?.(url); }} resizeMode="cover" source={remoteImageSource(url)} style={styles.image} />
      {showAttribution && credit ? <Text numberOfLines={1} style={styles.attribution}>© {credit}</Text> : null}
    </View>
  );
}
