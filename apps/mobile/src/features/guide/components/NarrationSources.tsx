import { useState } from "react";
import { X } from "lucide-react-native";
import { Linking, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import type { NarrationResponse } from "../../../api/client/tourGuideApi";
import { Badge } from "../../../components/Badge";
import { tokens } from "../../../theme/tokens";
import { styles } from "../screens/NarrationChatScreen.styles";

type Citation = NarrationResponse["citations"][number];

/** Historical sources are accepted only when they have the narration response shape. */
export function narrationCitations(value: unknown): Citation[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is Citation => Boolean(item && typeof item === "object" &&
    typeof item.chunk_id === "string" && typeof item.doc_id === "string" && typeof item.section === "string" &&
    typeof item.quote === "string" && (typeof item.source_url === "string" && item.source_type !== "trip_context" && item.doc_id !== "trip_context")));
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
  return answer;
}

export function NarrationSourceButton({ citations }: { citations: Citation[] }) {
  const [selected, setSelected] = useState<number | null>(null);
  if (!citations.length) return null;
  return <>
    <View style={styles.citationRow}>
      {citations.map((citation, index) => <Pressable key={`${citation.chunk_id}-${index}`} accessibilityLabel={`Xem nguồn ${index + 1}: ${citation.section}`} accessibilityRole="button" onPress={() => setSelected(index)}><Badge label={`[${index + 1}] ${citation.section}`} style={styles.citationBadge} tone="green" /></Pressable>)}
    </View>
    <Modal visible={selected !== null} transparent animationType="fade" onRequestClose={() => setSelected(null)}><View style={styles.overlay}><View style={styles.sheet}><ScrollView contentContainerStyle={styles.panel}>
      <View style={sourceStyles.dialogHeader}>
        <Text style={[styles.title, sourceStyles.dialogTitle]}>Nguồn cho câu trả lời</Text>
        <Pressable accessibilityRole="button" accessibilityLabel="Đóng nguồn" onPress={() => setSelected(null)} style={sourceStyles.close}><X color={tokens.color.ink} size={22} /></Pressable>
      </View>
      {selected !== null && citations[selected] ? <NarrationSources citations={[citations[selected]]} startIndex={selected} /> : null}
    </ScrollView></View></View></Modal>
  </>;
}

export function NarrationSources({ citations, startIndex = 0 }: { citations: Citation[]; startIndex?: number }) {
  const [failed, setFailed] = useState(false);
  return <View style={sourceStyles.list}>
    {citations.map((citation, index) => {
      let safe = false;
      try { const url = new URL(citation.source_url ?? ""); safe = ["http:", "https:"].includes(url.protocol) && !url.username && !url.password; } catch { /* Not an external source. */ }
      return <View key={`${citation.chunk_id}-${index}`} style={sourceStyles.row}>
        <View style={sourceStyles.head}>
          <View style={sourceStyles.index}><Text style={sourceStyles.indexText}>{String(startIndex + index + 1).padStart(2, "0")}</Text></View>
          <View style={sourceStyles.copy}>
            <Text style={sourceStyles.title}>{citation.section}</Text>
            <Pressable accessibilityRole="link" accessibilityLabel={`Mở nguồn ${startIndex + index + 1}: ${citation.section}`} disabled={!safe} onPress={() => { if (!citation.source_url || !safe) return; setFailed(false); void Linking.openURL(citation.source_url).catch(() => setFailed(true)); }} hitSlop={8}><Text style={[sourceStyles.link, !safe && sourceStyles.linkDisabled]}>[Link]</Text></Pressable>
          </View>
        </View>
        <Text selectable style={sourceStyles.quote}>{citation.quote}</Text>
      </View>;
    })}
    {failed ? <Text accessibilityRole="alert" style={styles.error}>Không mở được nguồn. Vui lòng thử lại.</Text> : null}
  </View>;
}

// `.li` source rows with a mono `01` index (25/27).
const sourceStyles = StyleSheet.create({
  dialogHeader: { alignItems: "center", flexDirection: "row" },
  dialogTitle: { flex: 1 },
  close: { alignItems: "center", justifyContent: "center", height: 44, width: 44 },
  list: { gap: 12 },
  row: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, gap: 8, paddingHorizontal: 14, paddingVertical: 12, ...tokens.shadow.card },
  head: { alignItems: "center", flexDirection: "row", gap: 14 },
  index: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.iconSm, height: 38, justifyContent: "center", width: 38 },
  indexText: { color: tokens.color.ink, fontFamily: tokens.font.monoSemibold, fontSize: 13 },
  copy: { alignItems: "center", flex: 1, flexDirection: "row", flexWrap: "wrap", gap: 6, minWidth: 0 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14 },
  link: { color: tokens.color.greenDark, fontFamily: tokens.font.semibold, fontSize: 13 },
  linkDisabled: { color: tokens.color.muted },
  quote: { color: tokens.color.ink2, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19.5 }
});
