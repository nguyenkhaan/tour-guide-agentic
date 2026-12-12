import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { Pressable, Text, View } from "react-native";

import type { components } from "../../api/generated/schema";
import { tokens } from "../../theme/tokens";
import { VerifiedImage } from "../VerifiedImage";
import { styles } from "./DestinationCard.styles";
import type { DestinationCover } from "./useDestinationCovers";

export type DestinationCardDestination = components["schemas"]["DestinationSummary"];

type DestinationCardProps = {
  destination: DestinationCardDestination;
  selected: boolean;
  onPress: () => void;
  /** Representative licensed POI photo; falls back to a category illustration. */
  cover?: DestinationCover;
};

/** Full-width 240px destination photo card matching `.cat-card` in EXP-04 (02-explore.html). */
export function DestinationCard({ destination, selected, onPress, cover }: DestinationCardProps) {
  return (
    <Pressable
      accessibilityLabel={destination.name_vi}
      accessibilityRole="radio"
      accessibilityState={{ checked: selected }}
      onPress={onPress}
      style={({ pressed }) => [
        styles.outer,
        selected && styles.outerSelected,
        pressed && styles.pressed
      ]}
    >
      <View style={styles.card}>
        <VerifiedImage
          category={cover?.category ?? "sightseeing"}
          fallbackLabel={destination.name_vi}
          fill
          image={cover?.image}
        />
        <View pointerEvents="none" style={styles.scrim} />

        {selected ? (
          <View importantForAccessibility="no" style={styles.checkBadge}>
            <MaterialIcons color={tokens.color.white} name="check" size={18} />
          </View>
        ) : null}

        <View style={styles.body}>
          <View />
          <View style={styles.copy}>
            <Text numberOfLines={1} style={styles.destinationName}>{destination.name_vi}</Text>
            <Text numberOfLines={1} style={styles.destinationDescription}>
              {destination.name_en !== destination.name_vi ? destination.name_en : "Điểm đến được hỗ trợ"}
            </Text>
          </View>
        </View>
      </View>
    </Pressable>
  );
}
