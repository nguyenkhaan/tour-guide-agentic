import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { ReactNode } from "react";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../../theme/tokens";
import { styles } from "./TravelerCounter.styles";

type TravelerCounterProps = {
  label: string;
  subtitle?: string;
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max: number;
};

export function TravelerCounter({ label, subtitle, value, onChange, min = 0, max }: TravelerCounterProps) {
  return (
    <View style={styles.container}>
      <View style={styles.labelCol}>
        <Text style={styles.label}>{label}</Text>
        {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
      </View>
      <View style={styles.controls}>
        <CounterButton
          disabled={value <= min}
          icon={<MaterialIcons color={tokens.color.inkSoft} name="remove" size={18} />}
          label={`Giảm ${label}`}
          onPress={() => onChange(value - 1)}
        />
        <Text accessibilityLabel={`${label}: ${value}`} style={styles.value}>
          {value}
        </Text>
        <CounterButton
          disabled={value >= max}
          filled
          icon={<MaterialIcons color={tokens.color.white} name="add" size={18} />}
          label={`Tăng ${label}`}
          onPress={() => onChange(value + 1)}
        />
      </View>
    </View>
  );
}

function CounterButton({
  disabled,
  filled,
  icon,
  label,
  onPress
}: {
  disabled: boolean;
  filled?: boolean;
  icon: ReactNode;
  label: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      accessibilityLabel={label}
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      disabled={disabled}
      hitSlop={6}
      onPress={onPress}
      style={[styles.button, filled ? styles.buttonFilled : styles.buttonOutline, disabled && styles.buttonDisabled]}
    >
      {icon}
    </Pressable>
  );
}
