import { useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { Circle, CircleDot } from "lucide-react-native";
import type { TripSuggestionsResponse } from "../../api/client/tourGuideApi";
import { tokens } from "../../theme/tokens";
import { styles } from "./TripSuggestionCard.styles";

type Props = { suggestion: TripSuggestionsResponse["items"][number]; selected: boolean; disabled?: boolean; onPress(): void };
export function TripSuggestionCard({ suggestion, selected, disabled, onPress }: Props) {
  const [sourceError, setSourceError] = useState(false);
  const Icon = selected ? CircleDot : Circle;
  return <View style={[styles.container, styles.border, selected && styles.selected]}>
    <Pressable accessibilityRole="checkbox" accessibilityLabel={suggestion.name} accessibilityState={{ checked: selected, disabled }} disabled={disabled} onPress={onPress} style={styles.card}>
      <Icon color={selected ? tokens.color.primary : tokens.color.muted} size={23} />
      <View style={styles.text}><Text style={styles.title}>{suggestion.name}</Text><Text style={styles.reason}>{suggestion.reason}</Text></View>
    </Pressable>
    {suggestion.source_url ? <Pressable accessibilityRole="link" accessibilityLabel={`Nguồn: ${suggestion.name}`} onPress={() => { void Linking.openURL(suggestion.source_url!).catch(() => setSourceError(true)); }}><Text style={styles.source}>Xem nguồn thông tin</Text></Pressable> : <Text style={styles.unavailable}>Chưa có nguồn hiển thị</Text>}
    {sourceError ? <Text style={styles.unavailable}>Không mở được nguồn thông tin.</Text> : null}
  </View>;
}
