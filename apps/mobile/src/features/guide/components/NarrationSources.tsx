import { useState } from "react";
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

export function NarrationSourceButton({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState(false);
  if (!citations.length) return null;
  return <>
    <Pressable accessibilityLabel={`Xem nguồn (${citations.length})`} accessibilityRole="button" onPress={() => setOpen(true)} style={styles.citationRow}>
      {citations.map((citation, index) => <Badge key={`${citation.chunk_id}-${index}`} label={`[${index + 1}] ${citation.section}`} style={styles.citationBadge} tone="green" />)}
    </Pressable>
    <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}><View style={styles.overlay}><View style={styles.sheet}><ScrollView contentContainerStyle={styles.panel}>
      <Text style={styles.title}>Nguồn cho câu trả lời</Text>
      <NarrationSources citations={citations} />
      <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={styles.option}><Text style={styles.link}>Đóng nguồn</Text></Pressable>
    </ScrollView></View></View></Modal>
  </>;
}

export function NarrationSources({ citations }: { citations: Citation[] }) {
  const [failed, setFailed] = useState(false);
  return <View style={sourceStyles.list}>
    {citations.map((citation, index) => {
      let safe = false;
      try { const url = new URL(citation.source_url ?? ""); safe = ["http:", "https:"].includes(url.protocol) && !url.username && !url.password; } catch { /* Not an external source. */ }
      return <View key={`${citation.chunk_id}-${index}`} style={sourceStyles.row}>
        <Pressable accessibilityRole="link" accessibilityLabel={`Mở nguồn ${index + 1}: ${citation.section}`} disabled={!safe} onPress={() => { if (!citation.source_url || !safe) return; setFailed(false); void Linking.openURL(citation.source_url).catch(() => setFailed(true)); }} style={sourceStyles.head}>
          <View style={sourceStyles.index}><Text style={sourceStyles.indexText}>{String(index + 1).padStart(2, "0")}</Text></View>
          <View style={sourceStyles.copy}>
            <Text style={sourceStyles.title}>{citation.section}</Text>
            <Text numberOfLines={1} selectable style={sourceStyles.url}>{citation.source_url}</Text>
          </View>
        </Pressable>
        <Text selectable style={sourceStyles.quote}>{citation.quote}</Text>
      </View>;
    })}
    {failed ? <Text accessibilityRole="alert" style={styles.error}>Không mở được nguồn. Bạn có thể sao chép địa chỉ ở trên.</Text> : null}
  </View>;
}

// `.li` source rows with a mono `01` index (25/27).
const sourceStyles = StyleSheet.create({
  list: { gap: 12 },
  row: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.listItem, gap: 8, paddingHorizontal: 14, paddingVertical: 12, ...tokens.shadow.card },
  head: { alignItems: "center", flexDirection: "row", gap: 14 },
  index: { alignItems: "center", backgroundColor: tokens.color.sunk, borderRadius: tokens.radius.iconSm, height: 38, justifyContent: "center", width: 38 },
  indexText: { color: tokens.color.ink, fontFamily: tokens.font.monoSemibold, fontSize: 13 },
  copy: { flex: 1, minWidth: 0 },
  title: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 14 },
  url: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 12, marginTop: 2 },
  quote: { color: tokens.color.ink2, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 19.5 }
});
