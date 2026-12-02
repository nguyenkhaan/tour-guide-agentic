import { Check } from "lucide-react-native";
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
      accessibilityState={{ checked: selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.card, pressed && styles.cardPressed]}
    >
      <View style={styles.circleWrap}>
        <View style={[styles.circleRing, selected && styles.circleRingSelected]}>
          <View style={styles.circlePhoto}>
            <VerifiedImage
              aspectRatio={1}
              category={cover?.category ?? "sightseeing"}
              compact
              fallbackLabel={destination.name_vi}
              image={cover?.image}
            />
          </View>
        </View>
        {selected ? (
          <View importantForAccessibility="no" style={styles.checkBadge}>
            <Check color={tokens.color.ink} size={16} strokeWidth={2.5} />
          </View>
        ) : null}
      </View>
      <Text style={styles.destinationName}>{destination.name_vi}</Text>
      {destination.name_en !== destination.name_vi ? (
        <Text style={styles.destinationDescription}>{destination.name_en}</Text>
      ) : (
        <Text style={styles.destinationDescription}>ĐƯỢC HỖ TRỢ</Text>
      )}
    </Pressable>
  );
}
