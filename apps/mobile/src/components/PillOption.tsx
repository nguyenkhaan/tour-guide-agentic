import { Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";

import { styles } from "./PillOption.styles";

type PillOptionProps = {
  label: string;
  selected: boolean;
  onPress: () => void;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/** Selectable option row matching 09-kit.html (`.opt` / `.opt.on` with lagoon selection). */
export function PillOption({ label, selected, onPress, style, testID }: PillOptionProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.option, selected && styles.optionSelected, pressed && styles.pressed, style]}
      testID={testID}
    >
      <Text style={[styles.label, selected && styles.labelSelected]}>{label}</Text>
      <View importantForAccessibility="no" style={[styles.indicator, selected && styles.indicatorSelected]} />
    </Pressable>
  );
}
