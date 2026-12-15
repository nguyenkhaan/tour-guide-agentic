import type { ReactNode } from "react";
import { FlaskConical, Send } from "lucide-react-native";
import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View } from "react-native";

import type { Message } from "../../../api/client/tourGuideApi";
import { Badge } from "../../../components/Badge";
import { IconBadge } from "../../../components/IconBadge";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { isDemoMessage } from "../conversation.demo";
import { citationLabel, type ProgressStep, type Suggestion } from "../conversationCopy";
import { styles } from "./ChatParts.styles";
import { RichChatText } from "./RichChatText";

/** One chat bubble (`.bub.me` ink on the right, `.bub.ai` white on the left) with source badges. */
export function ChatBubble({ message, rich = false }: { message: Message; rich?: boolean }) {
  const user = message.role === "user";
  const citations = (message.citations_json ?? []).map(citationLabel);
  return (
    <View style={[styles.bubble, user ? styles.userBubble : styles.assistantBubble]}>
      {!user && isDemoMessage(message) ? (
        <View style={styles.demoTag}><FlaskConical color={tokens.color.greenDark} size={12} /><Text style={styles.demoTagText}>Minh hoạ</Text></View>
      ) : null}
      {!user && rich ? <RichChatText message={message} /> : <Text style={user ? styles.userText : styles.assistantText}>{message.content}</Text>}
      {!rich && citations.length ? <View style={styles.citations}>
        {citations.map((label, index) => <Badge key={`${label}-${index}`} label={`[${index + 1}] ${label}`} style={styles.citationBadge} tone="green" />)}
      </View> : null}
    </View>
  );
}

/** Pending assistant reply shown while a message is being answered. */
export function TypingBubble({ label = "Đang soạn câu trả lời…" }: { label?: string }) {
  return (
    <View accessibilityLabel="Trợ lý đang soạn câu trả lời" style={styles.checking}>
      <ActivityIndicator color={tokens.color.roamBlue} size="small" />
      <Text style={styles.checkingText}>{label}</Text>
    </View>
  );
}

export function SuggestionChips({ suggestions, onSelect, disabled }: { suggestions: Suggestion[]; onSelect: (question: string) => void; disabled?: boolean }) {
  return (
    <ScrollView contentContainerStyle={styles.chips} horizontal keyboardShouldPersistTaps="handled" showsHorizontalScrollIndicator={false}>
      {suggestions.map(({ label, question, Icon }) => (
        <Pressable accessibilityRole="button" disabled={disabled} key={label} onPress={() => onSelect(question)} style={styles.chip}>
          <Icon color={tokens.color.ink} size={16} strokeWidth={1.9} />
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
      {steps.map(({ label }) => <Badge key={label} label={`✓ ${label}`} tone="green" />)}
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
  /** Left slot inside the pill (the lime voice button). */
  leading?: ReactNode;
};

/** Composer pinned under the message list: multiline input and a send button. */
export function ChatComposer({ value, onChangeText, onSend, sending, inputLabel, placeholder, error, hint, sendTestID, leading }: ChatComposerProps) {
  const canSend = value.trim().length > 0 && !sending;
  return (
    <View style={styles.composerWrap}>
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      {hint ? <Text style={styles.hint}>{hint}</Text> : null}
      <View style={styles.composer}>
        {leading}
        <TextInput
          accessibilityLabel={inputLabel}
          editable={!sending}
          multiline
          onChangeText={onChangeText}
          placeholder={placeholder}
          placeholderTextColor={tokens.color.faint}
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
          {sending ? <ActivityIndicator color={tokens.color.white} size="small" /> : <Send color={tokens.color.white} size={22} strokeWidth={1.9} />}
        </Pressable>
      </View>
    </View>
  );
}
