import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { Pressable, StyleSheet } from "react-native";

import { tokens } from "../theme/tokens";

/** Round mic inside the chat composer (`.composer .mic`): slate icon, blue while listening. */
export function VoiceInputButton({ active, disabled, onPress }: { active: boolean; disabled: boolean; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={active ? "Dừng nhập giọng nói" : "Nhập bằng giọng nói"}
    accessibilityState={{ disabled, selected: active }} disabled={disabled} hitSlop={4} onPress={onPress}
    style={[styles.button, active && styles.active, disabled && styles.disabled]} testID="voice-input-button">
    <MaterialIcons color={active ? tokens.color.white : tokens.color.slate} name={active ? "stop" : "mic"} size={20} />
  </Pressable>;
}

const styles = StyleSheet.create({
  button: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center" },
  active: { backgroundColor: tokens.color.roamBlue }, disabled: { opacity: 0.45 }
});
