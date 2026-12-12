import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useState } from "react";
import { Linking, Modal, Pressable, ScrollView, Text, View } from "react-native";

import type { CompanionAction, CompanionStep, Message } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { tokens } from "../../../theme/tokens";
import { isPrivateInputPlaceholder, PRIVATE_INPUT_LABEL } from "../../profile/privateInput";
import { ThinkingSteps } from "./ThinkingSteps";
import { styles } from "./CompanionMessage.styles";

type Citation = {
  evidence_id: string;
  source_type: "trip_context" | "weather" | "route" | "poi";
  section: string;
  quote: string;
  source_url: string | null;
};

const SAVED_ITINERARY = "Lịch trình đã lưu";

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

/** Stored metadata is untrusted JSON: keep only the shapes the UI knows. */
function readSteps(value: unknown): CompanionStep[] {
  return Array.isArray(value) ? value.filter((item): item is CompanionStep => isRecord(item) && typeof item.stage === "string") : [];
}

function readActions(value: unknown): CompanionAction[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is CompanionAction => isRecord(item) && (
    (item.type === "open_itinerary_day" && typeof item.day_number === "number") ||
    (item.type === "open_slot" && typeof item.slot_id === "string")
  ));
}

function readCitations(value: unknown): Citation[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is Citation => isRecord(item) && typeof item.evidence_id === "string" &&
    typeof item.section === "string" && typeof item.quote === "string" &&
    ["trip_context", "weather", "route", "poi"].includes(String(item.source_type)));
}

export function actionLabel(action: CompanionAction): string {
  if (action.type === "open_itinerary_day") return `Mở ngày ${action.day_number}`;
  return "Xem điểm này";
}

function safeUrl(value: string | null): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) && !url.username && !url.password ? value : null;
  } catch {
    return null;
  }
}

function Sources({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState(false);
  if (!citations.length) return null;
  const names = [...new Set(citations.map((item) => item.source_type === "trip_context" ? SAVED_ITINERARY : item.section))];
  const label = `Nguồn: ${names.join(" · ")}`;
  return <>
    <Pressable accessibilityRole="button" accessibilityLabel={label} hitSlop={8} onPress={() => setOpen(true)} style={styles.sourceButton}>
      <Text numberOfLines={1} style={styles.link}>{label} ›</Text>
    </Pressable>
    <Modal animationType="slide" onRequestClose={() => setOpen(false)} transparent visible={open}>
      <View style={styles.overlay}>
        <View style={styles.sheet}>
          <Text style={styles.sheetTitle}>Nguồn cho câu trả lời</Text>
          <ScrollView contentContainerStyle={styles.sourceList}>
            {citations.map((citation, index) => {
              const url = safeUrl(citation.source_url);
              return <View key={`${citation.evidence_id}-${index}`} style={styles.source}>
                <Text style={styles.sourceTitle}>{citation.source_type === "trip_context" ? SAVED_ITINERARY : citation.section}</Text>
                <Text selectable style={styles.quote}>{citation.quote}</Text>
                {url ? <Pressable accessibilityRole="link" onPress={() => void Linking.openURL(url).catch(() => undefined)}>
                  <Text style={styles.link}>{url}</Text>
                </Pressable> : null}
              </View>;
            })}
          </ScrollView>
          <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={styles.close}><Text style={styles.link}>Đóng</Text></Pressable>
        </View>
      </View>
    </Modal>
  </>;
}

export function CompanionMessage({ message, language, onAction, onResend, pending = false, interrupted = false, canResend = true }: {
  message: Message;
  language: "vi" | "en";
  onAction: (action: CompanionAction) => void;
  onResend: (message: Message) => void;
  pending?: boolean;
  /** Newest user turn with no reply and no live run (worker restart, crash). */
  interrupted?: boolean;
  /** Only the newest turn can be resent; older stopped turns keep their note only. */
  canResend?: boolean;
}) {
  const metadata = isRecord(message.metadata_json) ? message.metadata_json : {};
  if (message.role === "user") {
    const runStatus = metadata.run_status;
    const note = runStatus === "cancelled" ? "Đã dừng" : runStatus === "failed" || interrupted ? "Chưa trả lời được" : null;
    return <View style={styles.userWrap}>
      {isPrivateInputPlaceholder(message.content) ? <View accessibilityLabel={PRIVATE_INPUT_LABEL} style={[styles.user, styles.privateBubble]}>
        <MaterialIcons color={tokens.color.slate} name="lock" size={16} />
        <Text style={styles.privateText}>{PRIVATE_INPUT_LABEL}</Text>
      </View> : <View style={[styles.user, pending && styles.pending]}>
        <Text selectable style={styles.userText}>{message.content}</Text>
      </View>}
      {note ? <View style={styles.meta}>
        <Text style={styles.metaText}>{note}</Text>
        {canResend ? <>
          <Text style={styles.metaText}>·</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Gửi lại" onPress={() => onResend(message)} style={styles.resend}>
            <Text style={styles.link}>Gửi lại</Text>
          </Pressable>
        </> : null}
      </View> : null}
    </View>;
  }
  const steps = readSteps(metadata.steps);
  const durationMs = typeof metadata.duration_ms === "number" ? metadata.duration_ms : undefined;
  const actions = readActions(metadata.actions);
  return <View style={styles.assistantWrap}>
    <View style={styles.aiHead}>
      <View style={styles.avatar}><MaterialIcons color={tokens.color.white} name="smart-toy" size={14} /></View>
      <Text style={styles.aiHeadText}>{language === "en" ? "Assistant" : "Trợ lý"}</Text>
    </View>
    <View style={styles.assistant}>
      <ThinkingSteps durationMs={durationMs} language={language} running={false} steps={steps} />
      <Text selectable style={styles.answer}>{message.content}</Text>
      {actions.length ? <View style={styles.actions}>
        {actions.map((action, index) => <AppButton key={`${action.type}-${index}`} fullWidth={false} label={actionLabel(action)} onPress={() => onAction(action)} variant="soft" />)}
      </View> : null}
      <Sources citations={readCitations(message.citations_json)} />
    </View>
  </View>;
}
