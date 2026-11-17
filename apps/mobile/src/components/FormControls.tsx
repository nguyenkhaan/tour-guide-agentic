import { useState, type ReactNode } from "react";
import { Pressable, Text, TextInput, View, type StyleProp, type TextInputProps, type ViewStyle } from "react-native";
import { ChevronLeft, Eye, EyeOff, type LucideIcon } from "lucide-react-native";

import { tokens } from "../theme/tokens";
import { styles } from "./FormControls.styles";

type TextFieldProps = TextInputProps & {
  label: string;
  hint?: string;
  error?: string;
  leadingIcon?: ReactNode;
  containerStyle?: StyleProp<ViewStyle>;
};

export function TextField({ label, hint, error, leadingIcon, secureTextEntry, containerStyle, ...inputProps }: TextFieldProps) {
  const [passwordVisible, setPasswordVisible] = useState(false);
  const isPasswordField = secureTextEntry === true;
  return (
    <View style={[styles.field, containerStyle]}>
      <Text style={styles.label}>{label}</Text>
      <View style={[styles.inputContainer, error && styles.inputError]}>
        {leadingIcon ? <View style={styles.leadingIcon}>{leadingIcon}</View> : null}
        <TextInput
          accessibilityLabel={label}
          placeholderTextColor={tokens.color.muted}
          secureTextEntry={isPasswordField ? !passwordVisible : secureTextEntry}
          style={[styles.input, leadingIcon ? styles.inputWithLeadingIcon : undefined, isPasswordField ? styles.passwordInput : undefined, inputProps.multiline ? styles.multiline : undefined]}
          {...inputProps}
        />
        {isPasswordField ? (
          <Pressable
            accessibilityLabel={passwordVisible ? "Ẩn mật khẩu" : "Hiển thị mật khẩu"}
            accessibilityRole="button"
            hitSlop={8}
            onPress={() => setPasswordVisible((visible) => !visible)}
            style={styles.passwordToggle}
          >
            {passwordVisible ? <EyeOff color={tokens.color.muted} size={21} /> : <Eye color={tokens.color.muted} size={21} />}
          </Pressable>
        ) : null}
      </View>
      {error ? <Text style={styles.error}>{error}</Text> : hint ? <Text style={styles.hint}>{hint}</Text> : null}
    </View>
  );
}
type ChoiceChipProps = { label: string; selected: boolean; onPress: () => void; testID?: string; Icon?: LucideIcon };

export function ChoiceChip({ label, selected, onPress, testID, Icon }: ChoiceChipProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [styles.chip, selected && styles.chipSelected, pressed && styles.pressed]}
      testID={testID}
    >
      {Icon ? <Icon color={selected ? tokens.color.primary : tokens.color.muted} size={16} strokeWidth={2.2} /> : null}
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
