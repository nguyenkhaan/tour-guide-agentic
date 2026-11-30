import { useState } from "react";
import { ActivityIndicator, Pressable, Text, TextInput, View } from "react-native";
import { ArrowUp, Square } from "lucide-react-native";

import { VoiceInputButton } from "../../../components/VoiceInputButton";
import { useVoiceInput } from "../../../components/useVoiceInput";

import { tokens } from "../../../theme/tokens";
import type { CompanionPhase } from "../useCompanionRun";
import { INPUT_MAX_HEIGHT, INPUT_MIN_HEIGHT, styles } from "./CompanionComposer.styles";

const MAX_LENGTH = 1000;
const COUNTER_FROM = 900;

/**
 * Fixed bottom composer (D-27). While a reply runs, the send button becomes Stop in the same
 * 44px spot; the user can keep typing the next question but cannot send it yet.
 */
export function CompanionComposer({ value, onChangeText, onSend, onStop, phase, disabled = false, bottomInset = 0 }: {
  value: string;
  onChangeText: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  phase: CompanionPhase;
  disabled?: boolean;
  bottomInset?: number;
}) {
  const [height, setHeight] = useState(INPUT_MIN_HEIGHT);
  const busy = phase !== "idle";
  const voice = useVoiceInput({ value, onChange: onChangeText, maxLength: MAX_LENGTH, disabled: disabled || busy });
  const canSend = !voice.active && !busy && !disabled && value.trim().length > 0;

  const button = phase === "stopping"
    ? <Pressable accessibilityRole="button" accessibilityLabel="Đang dừng" accessibilityState={{ disabled: true }} disabled
      style={[styles.button, styles.stopping]} testID="companion-stop">
      <ActivityIndicator color={tokens.color.white} size="small" />
    </Pressable>
    : busy
      ? <Pressable accessibilityRole="button" accessibilityLabel="Dừng trả lời" onPress={onStop}
        style={({ pressed }) => [styles.button, styles.stop, pressed && styles.pressed]} testID="companion-stop">
        <Square color={tokens.color.white} fill={tokens.color.white} size={14} />
      </Pressable>
      : <Pressable accessibilityRole="button" accessibilityLabel="Gửi" accessibilityState={{ disabled: !canSend }} disabled={!canSend}
        onPress={onSend} style={({ pressed }) => [styles.button, canSend ? styles.send : styles.sendDisabled, pressed && styles.pressed]}
        testID="companion-send">
        <ArrowUp color={tokens.color.white} size={20} strokeWidth={2.5} />
      </Pressable>;

  return <View style={[styles.wrap, { paddingBottom: Math.max(bottomInset, 8) }]} testID="companion-composer">
    <View style={styles.row}>
      <TextInput
        accessibilityLabel="Hỏi trợ lý về chuyến đi"
        editable={!disabled && !voice.active}
        maxLength={MAX_LENGTH}
        multiline
        onChangeText={onChangeText}
        onContentSizeChange={(event) => setHeight(Math.min(INPUT_MAX_HEIGHT, Math.max(INPUT_MIN_HEIGHT, event.nativeEvent.contentSize.height + 24)))}
        placeholder="Hỏi trợ lý về chuyến đi…"
        placeholderTextColor={tokens.color.muted}
        scrollEnabled={height >= INPUT_MAX_HEIGHT}
        style={[styles.input, { height }]}
        testID="companion-input"
        value={value}
      />
      <VoiceInputButton active={voice.active} disabled={disabled || busy} onPress={() => void voice.toggle()} />
      {button}
    </View>
    {voice.active ? <Text accessibilityLiveRegion="polite" style={styles.counter}>Đang nghe… Bấm micro để dừng rồi kiểm tra nội dung trước khi gửi.</Text> : null}
    {voice.error ? <Text accessibilityRole="alert" style={styles.counter}>{voice.error}</Text> : null}
    {value.length > COUNTER_FROM ? <Text style={styles.counter}>{value.length}/{MAX_LENGTH}</Text> : null}
  </View>;
}
