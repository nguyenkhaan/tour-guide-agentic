import { Minus, Plus } from "lucide-react-native";
import type { ReactNode } from "react";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../../theme/tokens";
import { styles } from "./TravelerCounter.styles";

type TravelerCounterProps = { label: string; value: number; onChange: (value: number) => void; min?: number; max: number };

export function TravelerCounter({ label, value, onChange, min = 0, max }: TravelerCounterProps) {
  return (
    <View style={styles.container}>
      <Text style={styles.label}>{label}</Text>
      <View style={styles.controls}>
        <CounterButton disabled={value <= min} icon={<Minus color={tokens.color.primary} size={18} />} label={`Giảm ${label}`} onPress={() => onChange(value - 1)} />
        <Text accessibilityLabel={`${label}: ${value}`} style={styles.value}>{value}</Text>
        <CounterButton disabled={value >= max} icon={<Plus color={tokens.color.primary} size={18} />} label={`Tăng ${label}`} onPress={() => onChange(value + 1)} />
      </View>
    </View>
  );
}

function CounterButton({ disabled, icon, label, onPress }: { disabled: boolean; icon: ReactNode; label: string; onPress: () => void }) {
  return <Pressable accessibilityLabel={label} accessibilityRole="button" accessibilityState={{ disabled }} disabled={disabled} onPress={onPress} style={[styles.button, disabled && styles.buttonDisabled]}>{icon}</Pressable>;
}
