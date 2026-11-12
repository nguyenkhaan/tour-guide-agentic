import { Circle, CircleDot } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../../theme/tokens";
import { styles } from "./SuggestionOptionCard.styles";

type SuggestionOptionCardProps = {
  title: string;
  description: string;
  selected: boolean;
  onPress: () => void;
};

export function SuggestionOptionCard({ title, description, selected, onPress }: SuggestionOptionCardProps) {
  const SelectionIcon = selected ? CircleDot : Circle;
  return (
    <Pressable accessibilityRole="radio" accessibilityState={{ selected }} onPress={onPress} style={({ pressed }) => [styles.card, selected && styles.selected, pressed && styles.pressed]}>
      <SelectionIcon color={selected ? tokens.color.primary : tokens.color.border} size={21} strokeWidth={selected ? 2.2 : 1.5} />
      <View style={styles.content}><Text style={styles.title}>{title}</Text><Text style={styles.description}>{description}</Text></View>
    </Pressable>
  );
}
