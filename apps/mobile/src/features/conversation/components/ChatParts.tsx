import { BookOpenText, FlaskConical, Send } from "lucide-react-native";
import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View } from "react-native";

import type { Message } from "../../../api/client/tourGuideApi";
import { IconBadge } from "../../../components/IconBadge";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { isDemoMessage } from "../conversation.demo";
import { citationLabel, formatTime, type ProgressStep, type Suggestion } from "../conversationCopy";
import { styles } from "./ChatParts.styles";

/** One chat message: assistant on the left with an avatar, user on the right. */
export function ChatBubble({ message }: { message: Message }) {
  const user = message.role === "user";
  const time = formatTime(message.created_at);
  const citations = (message.citations_json ?? []).map(citationLabel);
  return (
    <View style={[styles.messageRow, user ? styles.messageRowUser : null]}>
      {!user ? <IconBadge Icon={featureIcons.assistant} size="sm" /> : null}
      <View style={[styles.bubble, user ? styles.userBubble : styles.assistantBubble]}>
        {!user && isDemoMessage(message) ? (
          <View style={styles.demoTag}><FlaskConical color={tokens.color.accentStrong} size={12} /><Text style={styles.demoTagText}>Minh hoạ</Text></View>
        ) : null}
        <Text style={user ? styles.userText : styles.assistantText}>{message.content}</Text>
        {citations.map((label, index) => (
          <View key={`${label}-${index}`} style={styles.citation}>
            <BookOpenText color={tokens.color.primary} size={13} />
            <Text numberOfLines={2} style={styles.citationText}>{label}</Text>
          </View>
        ))}
        {time ? <Text style={user ? styles.timeUser : styles.time}>{time}</Text> : null}
      </View>
    </View>
  );
}

/** Pending assistant reply shown while a message is being answered. */
export function TypingBubble() {
  return (
    <View accessibilityLabel="Trợ lý đang soạn câu trả lời" style={styles.messageRow}>
      <IconBadge Icon={featureIcons.assistant} size="sm" />
      <View style={[styles.bubble, styles.assistantBubble, styles.typing]}>
        <ActivityIndicator color={tokens.color.primary} size="small" />
        <Text style={styles.typingText}>Đang soạn câu trả lời…</Text>
      </View>
    </View>
  );
}

export function SuggestionChips({ suggestions, onSelect, disabled }: { suggestions: Suggestion[]; onSelect: (question: string) => void; disabled?: boolean }) {
  return (
    <ScrollView contentContainerStyle={styles.chips} horizontal keyboardShouldPersistTaps="handled" showsHorizontalScrollIndicator={false}>
      {suggestions.map(({ label, question, Icon }) => (
        <Pressable accessibilityRole="button" disabled={disabled} key={label} onPress={() => onSelect(question)} style={styles.chip}>
          <Icon color={tokens.color.primary} size={16} />
          <Text style={styles.chipText}>{label}</Text>
        </Pressable>
      ))}
    </ScrollView>
  );
}

export function ChatEmpty({ title, message, suggestions, onSelect, disabled }: { title: string; message: string; suggestions?: Suggestion[]; onSelect?: (question: string) => void; disabled?: boolean }) {
  return (
    <View style={styles.empty}>
      <IconBadge Icon={featureIcons.assistant} size="lg" />
      <Text style={styles.emptyTitle}>{title}</Text>
      <Text style={styles.emptyText}>{message}</Text>
      {suggestions && onSelect ? <SuggestionChips disabled={disabled} onSelect={onSelect} suggestions={suggestions} /> : null}
    </View>
  );
}

export function ProgressSteps({ steps }: { steps: ProgressStep[] }) {
  if (!steps.length) return null;
  return (
    <View accessibilityLabel={`Các bước đã thực hiện: ${steps.map((step) => step.label).join(", ")}`} style={styles.steps}>
      {steps.map(({ label, Icon }) => (
        <View key={label} style={styles.step}>
          <Icon color={tokens.color.success} size={13} />
          <Text style={styles.stepText}>{label}</Text>
        </View>
      ))}
    </View>
  );
}

type ChatComposerProps = {
  value: string;
  onChangeText: (value: string) => void;
  onSend: () => void;
  sending: boolean;
  inputLabel: string;
  placeholder: string;
  error?: string | null;
  hint?: string;
  sendTestID?: string;
};

/** Composer pinned under the message list: multiline input and a send button. */
export function ChatComposer({ value, onChangeText, onSend, sending, inputLabel, placeholder, error, hint, sendTestID }: ChatComposerProps) {
  const canSend = value.trim().length > 0 && !sending;
  return (
    <View style={styles.composer}>
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      <View style={styles.composerRow}>
        <TextInput
          accessibilityLabel={inputLabel}
          editable={!sending}
          multiline
          onChangeText={onChangeText}
          placeholder={placeholder}
          placeholderTextColor={tokens.color.muted}
          style={styles.input}
          value={value}
        />
        <Pressable
          accessibilityLabel="Gửi tin nhắn"
          accessibilityRole="button"
          accessibilityState={{ disabled: !canSend, busy: sending }}
          disabled={!canSend}
          hitSlop={6}
          onPress={onSend}
          style={[styles.send, !canSend && styles.sendDisabled]}
          testID={sendTestID}
        >
          {sending ? <ActivityIndicator color={tokens.color.white} size="small" /> : <Send color={tokens.color.white} size={18} />}
          <Text style={styles.sendText}>Gửi</Text>
        </Pressable>
      </View>
      {hint ? <Text style={styles.hint}>{hint}</Text> : null}
    </View>
  );
}
