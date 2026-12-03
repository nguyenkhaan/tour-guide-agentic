import { Check } from "lucide-react-native";
import { Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./PillOption.styles";

type PillOptionProps = {
  label: string;
  selected: boolean;
  onPress: () => void;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/** Full-pill selectable option row with radio/check indicator matching 00-bo-nhan-dien (.opt / .opt.on). */
export function PillOption({ label, selected, onPress, style, testID }: PillOptionProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.option, selected && styles.optionSelected, pressed && styles.pressed, style]}
      testID={testID}
    >
      <View importantForAccessibility="no" style={[styles.indicator, selected && styles.indicatorSelected]}>
        {selected ? <Check color={tokens.color.lime} size={14} strokeWidth={2.5} /> : null}
      </View>
      <Text style={styles.label}>{label}</Text>
    </Pressable>
  );
}

