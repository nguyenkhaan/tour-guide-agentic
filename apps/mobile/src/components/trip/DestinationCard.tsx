import { Pressable, Text, View } from "react-native";
import { Star } from "lucide-react-native";

import type { components } from "../../api/generated/schema";
import { tokens } from "../../theme/tokens";
import { styles } from "./DestinationCard.styles";

export type DestinationCardDestination = components["schemas"]["DestinationSummary"];

type DestinationCardProps = {
  destination: DestinationCardDestination;
  selected: boolean;
  onPress: () => void;
};

const descriptions: Record<string, string> = {
  "da-lat": "Thành phố sương mù, ngàn hoa",
  "nha-trang": "Vịnh biển xanh, đảo san hô"
};

export function DestinationCard({ destination, selected, onPress }: DestinationCardProps) {
  const isDaLat = destination.destination_id === "da-lat";
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.card, selected && styles.cardSelected, pressed && styles.cardPressed]}
    >
      <View style={[styles.destinationArt, !isDaLat && styles.destinationArtBeach]}>
        <Text style={styles.destinationArtText}>{isDaLat ? "ĐL" : "NT"}</Text>
      </View>
      <View style={styles.cardBody}>
        <View style={styles.cardTopLine}>
          <Text style={styles.cardEyebrow}>Điểm đến nổi bật</Text>
          <View style={styles.rating}>
            <Star color={tokens.color.warning} fill={tokens.color.warning} size={16} strokeWidth={1.5} />
            <Text style={styles.ratingLabel}>4.7</Text>
          </View>
        </View>
        <Text style={styles.destinationName}>{destination.name_vi}</Text>
        <Text style={styles.destinationDescription}>{descriptions[destination.destination_id] ?? destination.name_en}</Text>
        <Text style={styles.tag}>{isDaLat ? "Được yêu thích" : "Phổ biến"}</Text>
      </View>
    </Pressable>
  );
}
