import { Pressable, Text, TextInput, View, type TextInputProps } from "react-native";
import { ChevronLeft } from "lucide-react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./FormControls.styles";

type TextFieldProps = TextInputProps & {
  label: string;
  hint?: string;
  error?: string;
};

export function TextField({ label, hint, error, ...inputProps }: TextFieldProps) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={tokens.color.muted}
        style={[styles.input, inputProps.multiline && styles.multiline, error && styles.inputError]}
        {...inputProps}
      />
      {error ? <Text style={styles.error}>{error}</Text> : hint ? <Text style={styles.hint}>{hint}</Text> : null}
    </View>
  );
}
type ChoiceChipProps = { label: string; selected: boolean; onPress: () => void };

export function ChoiceChip({ label, selected, onPress }: ChoiceChipProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.chip, selected && styles.chipSelected, pressed && styles.pressed]}
    >
      <Text style={[styles.chipLabel, selected && styles.chipLabelSelected]}>{label}</Text>
    </Pressable>
  );
}

type BackButtonProps = { onPress: () => void; label?: string };

export function BackButton({ onPress, label = "Quay lại" }: BackButtonProps) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} hitSlop={8} onPress={onPress} style={styles.back}>
      <ChevronLeft color={tokens.color.text} size={28} strokeWidth={2} />
    </Pressable>
  );
}
