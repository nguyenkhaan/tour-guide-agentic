import { Pressable, Text, View, type StyleProp, type ViewStyle } from "react-native";

import { styles } from "./SegmentedControl.styles";

type SegmentedControlProps<T extends string> = {
  options: ReadonlyArray<{ id: T; label: string; testID?: string }>;
  value: T;
  onChange: (value: T) => void;
  style?: StyleProp<ViewStyle>;
  disabled?: boolean;
};

/** Pill segmented control matching 00-bo-nhan-dien `.seg`. */
export function SegmentedControl<T extends string>({ options, value, onChange, style, disabled }: SegmentedControlProps<T>) {
  return (
    <View accessibilityRole="tablist" style={[styles.bar, style]}>
      {options.map((option) => {
        const active = option.id === value;
        return (
          <Pressable
            accessibilityRole="tab"
            accessibilityState={{ selected: active, disabled }}
            disabled={disabled}
            key={option.id}
            onPress={() => { if (!active) onChange(option.id); }}
            style={[styles.item, active && styles.itemActive]}
            testID={option.testID}
          >
            <Text numberOfLines={1} style={[styles.text, active && styles.textActive]}>{option.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
