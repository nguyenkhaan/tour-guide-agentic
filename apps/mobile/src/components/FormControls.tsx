import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useState, type ReactNode } from "react";
import {
  Platform,
  Pressable,
  Text,
  TextInput,
  View,
  type StyleProp,
  type TextInputProps,
  type TextStyle,
  type ViewStyle
} from "react-native";

import type { AppIcon } from "../theme/icons";
import { tokens } from "../theme/tokens";
import { styles } from "./FormControls.styles";

type TextFieldProps = TextInputProps & {
  label: string;
  hint?: string;
  error?: string;
  leadingIcon?: ReactNode;
  containerStyle?: StyleProp<ViewStyle>;
  hideLabel?: boolean;
  surface?: "default" | "glass";
};

const webInputReset: TextStyle | undefined = Platform.OS === "web"
  ? ({ outlineStyle: "none", outlineWidth: 0 } as unknown as TextStyle)
  : undefined;

export function TextField({
  label,
  hint,
  error,
  leadingIcon,
  secureTextEntry,
  containerStyle,
  hideLabel = false,
  surface = "default",
  onFocus,
  onBlur,
  ...inputProps
}: TextFieldProps) {
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [focused, setFocused] = useState(false);
  const isPasswordField = secureTextEntry === true;
  const isGlass = surface === "glass";

  const fieldControl = (
    <View
      style={[
        styles.inputContainer,
        isGlass ? styles.inputContainerGlass : styles.inputContainerDefault,
        !isGlass && focused && styles.inputFocused,
        !isGlass && error ? styles.inputError : undefined
      ]}
    >
      {leadingIcon ? <View style={styles.leadingIcon}>{leadingIcon}</View> : null}
      <TextInput
        accessibilityLabel={label}
        onBlur={(event) => {
          setFocused(false);
          onBlur?.(event);
        }}
        onFocus={(event) => {
          setFocused(true);
          onFocus?.(event);
        }}
        placeholderTextColor={tokens.color.slateMuted}
        secureTextEntry={isPasswordField ? !passwordVisible : secureTextEntry}
        style={[
          styles.input,
          leadingIcon ? styles.inputWithLeadingIcon : undefined,
          isPasswordField ? styles.passwordInput : undefined,
          inputProps.multiline ? styles.multiline : undefined,
          webInputReset
        ]}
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
          <MaterialIcons
            color={tokens.color.slateMuted}
            name={passwordVisible ? "visibility-off" : "visibility"}
            size={20}
          />
        </Pressable>
      ) : null}
    </View>
  );

  return (
    <View style={[styles.field, containerStyle]}>
      {!hideLabel ? <Text style={styles.label}>{label}</Text> : null}
      {isGlass ? (
        <View
          style={[
            styles.glassRing,
            error ? styles.glassRingError : focused ? styles.glassRingFocused : undefined
          ]}
        >
          {fieldControl}
        </View>
      ) : (
        fieldControl
      )}
      {error ? (
        <View style={styles.errorRow}>
          <MaterialIcons color={isGlass ? tokens.color.glassErrorText : tokens.color.alertRed} name="error" size={14} />
          <Text style={[styles.error, isGlass && styles.errorGlass]}>{error}</Text>
        </View>
      ) : hint ? (
        <Text style={[styles.hint, isGlass && styles.hintGlass]}>{hint}</Text>
      ) : null}
    </View>
  );
}

type ChoiceChipProps = { label: string; selected: boolean; onPress: () => void; testID?: string; Icon?: AppIcon; disabled?: boolean };

export function ChoiceChip({ label, selected, onPress, testID, Icon, disabled = false }: ChoiceChipProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected, disabled }}
      disabled={disabled}
      hitSlop={4}
      onPress={onPress}
      style={({ pressed }) => [styles.chip, selected && styles.chipSelected, pressed && styles.pressed, disabled && styles.chipDisabled]}
      testID={testID}
    >
      {Icon ? (
        <View importantForAccessibility="no">
          <Icon color={selected ? tokens.color.white : tokens.color.inkSoft} size={16} strokeWidth={2} />
        </View>
      ) : null}
      <Text style={[styles.chipLabel, selected && styles.chipLabelSelected]}>{label}</Text>
    </Pressable>
  );
}

type BackButtonProps = { onPress: () => void; label?: string };

export function BackButton({ onPress, label = "Quay lại" }: BackButtonProps) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} hitSlop={4} onPress={onPress} style={styles.backHit}>
      <View style={styles.back}>
        <MaterialIcons color={tokens.color.inkSoft} name="arrow-back-ios-new" size={18} />
      </View>
    </Pressable>
  );
}
