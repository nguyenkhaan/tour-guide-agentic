import { Pressable, StyleSheet } from "react-native";
import { Mic, Square } from "lucide-react-native";
import { tokens } from "../theme/tokens";

/** Lime round mic inside the chat composer (`.composer .round.lime`). */
export function VoiceInputButton({ active, disabled, onPress }: { active: boolean; disabled: boolean; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={active ? "Dừng nhập giọng nói" : "Nhập bằng giọng nói"}
    accessibilityState={{ disabled, selected: active }} disabled={disabled} onPress={onPress}
    style={[styles.button, active && styles.active, disabled && styles.disabled]} testID="voice-input-button">
    {active ? <Square size={18} color={tokens.color.white} /> : <Mic size={22} strokeWidth={1.9} color={tokens.color.ink} />}
  </Pressable>;
}

const styles = StyleSheet.create({
  button: { width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center", backgroundColor: tokens.color.lime },
  active: { backgroundColor: tokens.color.green }, disabled: { opacity: 0.45 }
});
