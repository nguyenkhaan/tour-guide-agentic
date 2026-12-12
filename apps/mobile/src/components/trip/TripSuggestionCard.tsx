import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";

import type { TripSuggestionsResponse } from "../../api/client/tourGuideApi";
import { tokens } from "../../theme/tokens";
import { styles } from "./TripSuggestionCard.styles";

type Props = {
  suggestion: TripSuggestionsResponse["items"][number];
  selected: boolean;
  disabled?: boolean;
  onPress(): void;
};

export function TripSuggestionCard({ suggestion, selected, disabled, onPress }: Props) {
  const [sourceError, setSourceError] = useState(false);

  return (
    <View style={[styles.container, selected && styles.selected]}>
      <Pressable
        accessibilityLabel={suggestion.name}
        accessibilityRole="checkbox"
        accessibilityState={{ checked: selected, disabled }}
        disabled={disabled}
        onPress={onPress}
        style={styles.card}
      >
        <View style={styles.text}>
          <Text style={styles.title}>{suggestion.name}</Text>
          <Text style={[styles.reason, selected && styles.reasonSelected]}>{suggestion.reason}</Text>
        </View>
        <View importantForAccessibility="no" style={[styles.checkBox, selected && styles.checkBoxOn]}>
          {selected ? <MaterialIcons color={tokens.color.white} name="check" size={16} /> : null}
        </View>
      </Pressable>

      {suggestion.source_url ? (
        <Pressable
          accessibilityLabel={`Nguồn: ${suggestion.name}`}
          accessibilityRole="link"
          hitSlop={6}
          onPress={() => {
            void Linking.openURL(suggestion.source_url!).catch(() => setSourceError(true));
          }}
          style={styles.sourceRow}
        >
          <MaterialIcons color={tokens.color.roamBlue} name="open-in-new" size={14} />
          <Text style={styles.source}>Xem nguồn thông tin</Text>
        </Pressable>
      ) : (
        <Text style={styles.unavailable}>Chưa có nguồn hiển thị</Text>
      )}
      {sourceError ? <Text style={styles.unavailable}>Không mở được nguồn thông tin.</Text> : null}
    </View>
  );
}
