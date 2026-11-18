import { CircleCheck, MapPin } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import type { components } from "../../api/generated/schema";
import { tokens } from "../../theme/tokens";
import { VerifiedImage } from "../VerifiedImage";
import type { DestinationCover } from "./useDestinationCovers";
import { styles } from "./DestinationCard.styles";

export type DestinationCardDestination = components["schemas"]["DestinationSummary"];

type DestinationCardProps = {
  destination: DestinationCardDestination;
  selected: boolean;
  onPress: () => void;
  /** Representative licensed POI photo; falls back to a category illustration. */
  cover?: DestinationCover;
};

export function DestinationCard({ destination, selected, onPress, cover }: DestinationCardProps) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.card, selected && styles.cardSelected, pressed && styles.cardPressed]}
    >
      <View style={styles.destinationArt}>
        <VerifiedImage aspectRatio={1} category={cover?.category ?? "sightseeing"} compact fallbackLabel={destination.name_vi} image={cover?.image} />
      </View>
      <View style={styles.cardBody}>
        <View style={styles.cardTopLine}>
          <MapPin color={tokens.color.primary} size={13} />
          <Text style={styles.cardEyebrow}>Điểm đến được hỗ trợ</Text>
          {selected ? <CircleCheck color={tokens.color.primary} size={18} /> : null}
        </View>
        <Text style={styles.destinationName}>{destination.name_vi}</Text>
        {destination.name_en !== destination.name_vi ? <Text style={styles.destinationDescription}>{destination.name_en}</Text> : null}
        <Text style={styles.tag}>Sẵn sàng khám phá</Text>
      </View>
    </Pressable>
  );
}
