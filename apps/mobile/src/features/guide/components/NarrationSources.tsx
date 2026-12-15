import { useState } from "react";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { Linking, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import type { NarrationResponse } from "../../../api/client/tourGuideApi";
import { tokens } from "../../../theme/tokens";
import { styles } from "../screens/NarrationChatScreen.styles";

type Citation = NarrationResponse["citations"][number];

/** Minimal shape shared by place, trip companion and general assistant citations. */
export type SourceCitation = {
  chunk_id?: string;
  evidence_id?: string | null;
  section: string;
  quote: string;
  source_url?: string | null;
  source_label?: string | null;
  verified_at?: string | null;
};

const SOURCE_MARKER = /\s?\[[^\]\n]*§[^\]\n]*\]/gu;

function sourceKey(citation: SourceCitation, index: number): string {
  return `${citation.chunk_id ?? citation.evidence_id ?? "source"}-${index}`;
}

const FORBIDDEN_SOURCE_LABELS = new Set(["backend", "unverified", "internal", "unknown"]);

function isSafeHttpUrl(raw: unknown): raw is string {
  if (typeof raw !== "string" || !raw.trim()) return false;
  try {
    const parsed = new URL(raw);
    return (parsed.protocol === "http:" || parsed.protocol === "https:") && !parsed.username && !parsed.password;
  } catch {
    return false;
  }
}

/** Historical and catalog sources are accepted only when they carry verified server provenance. */
export function narrationCitations(value: unknown): Citation[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is Citation => {
    if (!item || typeof item !== "object") return false;
    const record = item as Record<string, unknown>;
    if (
      typeof record.chunk_id !== "string" ||
      typeof record.doc_id !== "string" ||
      typeof record.section !== "string" ||
      typeof record.quote !== "string"
    ) {
      return false;
    }
    if (record.doc_id === "trip_context") return false;
    const sourceType = record.source_type;
    if (sourceType !== undefined && sourceType !== "knowledge" && sourceType !== "poi_catalog") {
      return false;
    }
    if (typeof record.source_url !== "string") return false;
    if (typeof record.source_label === "string" && FORBIDDEN_SOURCE_LABELS.has(record.source_label.trim().toLowerCase())) {
      return false;
    }
    return true;
  });
}

export function formatNarrationCitations(answer: string, citations: Citation[]): string {
  const references = new Map<string, number[]>();
  citations.forEach((citation, index) => {
    const reference = `[${citation.doc_id} §${citation.section}]`;
    references.set(reference, [...(references.get(reference) ?? []), index + 1]);
  });
  for (const [reference, indices] of references) {
    answer = answer.split(reference).join(`[${indices.join(", ")}]`);
  }
  return stripSourceMarkers(answer);
}

/** Removes raw `[doc_id §section]` markers that have no numbered source to point at. */
export function stripSourceMarkers(answer: string): string {
  return answer.replace(SOURCE_MARKER, "");
}

/** Splits `[1]` / `[1, 2]` markers into inline `.cite` pills; the surrounding Text keeps the full string. */
export function citedText(text: string) {
  return text.split(/(\[\d+(?:, \d+)*\])/).map((part, index) => /^\[\d+(?:, \d+)*\]$/.test(part)
    ? <Text key={index} style={sourceStyles.cite}>{part.slice(1, -1)}</Text>
    : part);
}

export function NarrationSourceButton({ citations, testID }: { citations: SourceCitation[]; testID?: string }) {
  const [selected, setSelected] = useState<number | null>(null);
  if (!citations.length) return null;
  return <>
    <View style={styles.citationRow}>
      {citations.map((citation, index) => <Pressable key={sourceKey(citation, index)} accessibilityLabel={`Xem nguồn ${index + 1}: ${citation.section}`} accessibilityRole="button" hitSlop={6} onPress={() => setSelected(index)} style={sourceStyles.chip} testID={testID ? `${testID}-${index + 1}` : undefined}>
        <MaterialIcons color={tokens.color.roamBlueDeep} name="menu-book" size={14} />
        <Text numberOfLines={1} style={sourceStyles.chipText}>{`[${index + 1}] ${citation.section}`}</Text>
      </Pressable>)}
    </View>
    <Modal visible={selected !== null} transparent animationType="fade" onRequestClose={() => setSelected(null)}><View style={styles.overlay}><View style={styles.sheet}><ScrollView contentContainerStyle={styles.panel}>
      <View style={sourceStyles.dialogHeader}>
        <Text style={[styles.title, sourceStyles.dialogTitle]}>Nguồn cho câu trả lời</Text>
        <Pressable accessibilityRole="button" accessibilityLabel="Đóng nguồn" onPress={() => setSelected(null)} style={sourceStyles.close}><MaterialIcons color={tokens.color.inkSoft} name="close" size={22} /></Pressable>
      </View>
      {selected !== null && citations[selected] ? <NarrationSources citations={[citations[selected]]} startIndex={selected} /> : null}
    </ScrollView></View></View></Modal>
  </>;
}

export function NarrationSources({ citations, startIndex = 0 }: { citations: SourceCitation[]; startIndex?: number }) {
  const [failed, setFailed] = useState(false);
  return <View style={sourceStyles.list}>
    {citations.map((citation, index) => {
      const safe = isSafeHttpUrl(citation.source_url);
      const rawLabel = typeof citation.source_label === "string" ? citation.source_label.trim() : "";
      const safeLabel = rawLabel && !FORBIDDEN_SOURCE_LABELS.has(rawLabel.toLowerCase()) ? rawLabel : "";
      const verifiedAt = typeof citation.verified_at === "string" ? citation.verified_at.trim() : "";
      return <View key={sourceKey(citation, index)} style={sourceStyles.row}>
        <View style={sourceStyles.head}>
          <View style={sourceStyles.index}><Text style={sourceStyles.indexText}>{startIndex + index + 1}</Text></View>
          <Text style={sourceStyles.title}>{citation.section}</Text>
          <Pressable accessibilityRole="link" accessibilityLabel={`Mở nguồn ${startIndex + index + 1}: ${citation.section}`} accessibilityState={{ disabled: !safe }} disabled={!safe} onPress={() => { if (!citation.source_url || !safe) return; setFailed(false); void Linking.openURL(citation.source_url).catch(() => setFailed(true)); }} hitSlop={8} style={sourceStyles.open}>
            <MaterialIcons color={safe ? tokens.color.slateMuted : tokens.color.slateFaint} name="open-in-new" size={18} />
          </Pressable>
        </View>
        <Text selectable style={sourceStyles.quote}>{citation.quote}</Text>
        {safeLabel ? (
          <Text style={sourceStyles.attribution}>
            {`Nguồn: ${safeLabel}${verifiedAt ? ` · Xác minh ${verifiedAt}` : ""}`}
          </Text>
        ) : null}
      </View>;
    })}
    {failed ? <Text accessibilityRole="alert" style={styles.error}>Không mở được nguồn. Vui lòng thử lại.</Text> : null}
  </View>;
}

// `.src` rows (n badge, title, open_in_new), `.cites` chips and inline `.cite` pills (06-guide.html).
const sourceStyles = StyleSheet.create({
  dialogHeader: { alignItems: "center", flexDirection: "row" },
  dialogTitle: { flex: 1 },
  close: { alignItems: "center", justifyContent: "center", height: 44, width: 44 },
  list: { gap: 8 },
  row: { backgroundColor: tokens.color.skyGround, borderRadius: tokens.radius.md, gap: 6, paddingHorizontal: 12, paddingVertical: 10 },
  head: { alignItems: "center", flexDirection: "row", gap: 10 },
  index: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: 8, height: 22, justifyContent: "center", width: 22 },
  indexText: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 11 },
  title: { color: tokens.color.inkSoft, flex: 1, fontFamily: tokens.font.semibold, fontSize: 13.5, lineHeight: 20 },
  open: { alignItems: "center", height: 32, justifyContent: "center", width: 32 },
  quote: { color: tokens.color.slate, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19.5 },
  attribution: { color: tokens.color.slateMuted, fontFamily: tokens.font.medium, fontSize: 11.5, lineHeight: 16 },
  chip: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, height: 26, maxWidth: "100%", paddingHorizontal: 10 },
  chipText: { color: tokens.color.roamBlueDeep, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: 12 },
  cite: { backgroundColor: tokens.color.roamBlueWash, borderRadius: 8, color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 11 }
});
