import { Pressable, StyleSheet, Text, TextInput, View, type TextInputProps } from "react-native";

import { tokens } from "../theme/tokens";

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
      <Text style={styles.backIcon}>‹</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  back: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  backIcon: { color: tokens.color.text, fontSize: 36, fontWeight: "300", lineHeight: 38 },
  chip: { borderColor: tokens.color.border, borderRadius: tokens.radius.pill, borderWidth: 1, paddingHorizontal: tokens.spacing.md, paddingVertical: 10 },
  chipLabel: { color: tokens.color.muted, fontSize: 14 },
  chipLabelSelected: { color: tokens.color.primary, fontWeight: "600" },
  chipSelected: { backgroundColor: tokens.color.primarySoft, borderColor: tokens.color.primarySoft },
  error: { color: tokens.color.danger, fontSize: 13, marginTop: tokens.spacing.xs },
  field: { gap: tokens.spacing.xs },
  hint: { color: tokens.color.muted, fontSize: 13 },
  input: { borderColor: tokens.color.border, borderRadius: tokens.radius.md, borderWidth: 1, color: tokens.color.text, fontSize: 16, minHeight: tokens.size.touchTarget, paddingHorizontal: tokens.spacing.md, paddingVertical: 12 },
  inputError: { borderColor: tokens.color.danger },
  label: { color: tokens.color.text, fontSize: 15, fontWeight: "600" },
  multiline: { minHeight: 112, textAlignVertical: "top" },
  pressed: { opacity: 0.8 }
});
