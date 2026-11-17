import { Image, Text, View } from "react-native";

import type { components } from "../api/generated/schema";
import { styles } from "./VerifiedImage.styles";

type PoiImage = components["schemas"]["DestinationPoiImageSummary"];

type VerifiedImageProps = {
  image?: PoiImage | null;
  fallbackLabel: string;
  aspectRatio?: number;
  testID?: string;
};

export function VerifiedImage({ image, fallbackLabel, aspectRatio = 1.55, testID }: VerifiedImageProps) {
  const verifiedUrl = image?.image_status === "verified" ? image.image_url : null;
  if (!verifiedUrl) {
    return (
      <View accessibilityLabel={`Ảnh ${fallbackLabel}`} style={[styles.fallback, { aspectRatio }]} testID={testID}>
        <Text style={styles.fallbackText}>{fallbackLabel}</Text>
        <Text style={styles.unavailable}>Ảnh chưa khả dụng</Text>
      </View>
    );
  }
  return (
    <View style={[styles.frame, { aspectRatio }]} testID={testID}>
      <Image accessibilityLabel={fallbackLabel} resizeMode="cover" source={{ uri: verifiedUrl }} style={styles.image} />
      {image?.attribution ? <Text numberOfLines={1} style={styles.attribution}>{image.attribution}</Text> : null}
    </View>
  );
}
