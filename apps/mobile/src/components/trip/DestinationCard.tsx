import { Pressable, Text, View } from "react-native";

import type { components } from "../../api/generated/schema";
import { styles } from "./DestinationCard.styles";

export type DestinationCardDestination = components["schemas"]["DestinationSummary"];

type DestinationCardProps = {
  destination: DestinationCardDestination;
  selected: boolean;
  onPress: () => void;
};

export function DestinationCard({ destination, selected, onPress }: DestinationCardProps) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.card, selected && styles.cardSelected, pressed && styles.cardPressed]}
    >
      <View style={styles.destinationArt}>
        <Text style={styles.destinationArtText}>{destination.name_vi.split(/\s+/).map((part) => part[0]).join("").slice(0, 3)}</Text>
      </View>
      <View style={styles.cardBody}>
        <View style={styles.cardTopLine}>
          <Text style={styles.cardEyebrow}>Điểm đến được hỗ trợ</Text>
        </View>
        <Text style={styles.destinationName}>{destination.name_vi}</Text>
        {destination.name_en !== destination.name_vi ? <Text style={styles.destinationDescription}>{destination.name_en}</Text> : null}
        <Text style={styles.tag}>Sẵn sàng khám phá</Text>
      </View>
    </Pressable>
  );
}
