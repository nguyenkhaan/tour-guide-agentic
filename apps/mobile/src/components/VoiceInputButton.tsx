import { Pressable, StyleSheet } from "react-native";
import { Mic, Square } from "lucide-react-native";
import { tokens } from "../theme/tokens";

export function VoiceInputButton({ active, disabled, onPress }: { active: boolean; disabled: boolean; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={active ? "Dừng nhập giọng nói" : "Nhập bằng giọng nói"}
    accessibilityState={{ disabled, selected: active }} disabled={disabled} onPress={onPress}
    style={[styles.button, active && styles.active, disabled && styles.disabled]} testID="voice-input-button">
    {active ? <Square size={18} color={tokens.color.white} /> : <Mic size={22} color={tokens.color.primary} />}
  </Pressable>;
}

const styles = StyleSheet.create({
  button: { width: 48, height: 48, borderRadius: 24, alignItems: "center", justifyContent: "center", backgroundColor: tokens.color.primarySoft },
  active: { backgroundColor: tokens.color.primary }, disabled: { opacity: 0.45 }
});
