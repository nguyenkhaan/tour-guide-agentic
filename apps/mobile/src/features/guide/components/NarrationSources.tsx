import { useState } from "react";
import { Linking, Modal, Pressable, ScrollView, Text, View } from "react-native";

import type { NarrationResponse } from "../../../api/client/tourGuideApi";
import { styles } from "../screens/NarrationChatScreen.styles";

type Citation = NarrationResponse["citations"][number];

/** Historical sources are accepted only when they have the narration response shape. */
export function narrationCitations(value: unknown): Citation[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is Citation => Boolean(item && typeof item === "object" &&
    typeof item.chunk_id === "string" && typeof item.doc_id === "string" && typeof item.section === "string" &&
    typeof item.quote === "string" && (typeof item.source_url === "string" || (item.source_url === null && item.source_type === "trip_context"))));
}

export function NarrationSourceButton({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState(false);
  if (!citations.length) return null;
  return <>
    <Pressable accessibilityRole="button" onPress={() => setOpen(true)}><Text style={styles.link}>Xem nguồn ({citations.length})</Text></Pressable>
    <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}><View style={styles.overlay}><View style={styles.sheet}><ScrollView contentContainerStyle={styles.panel}>
      <Text style={styles.title}>Nguồn cho câu trả lời</Text>
      <NarrationSources citations={citations} />
      <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={styles.option}><Text style={styles.link}>Đóng nguồn</Text></Pressable>
    </ScrollView></View></View></Modal>
  </>;
}

export function NarrationSources({ citations }: { citations: Citation[] }) {
  const [failed, setFailed] = useState(false);
  return <View style={styles.sources}>
    {citations.map((citation, index) => {
      let safe = false;
      try { const url = new URL(citation.source_url ?? ""); safe = ["http:", "https:"].includes(url.protocol) && !url.username && !url.password; } catch { /* Not an external source. */ }
      return <View key={`${citation.chunk_id}-${index}`} style={styles.source}>
        <Pressable accessibilityRole="link" accessibilityLabel={`Mở nguồn ${index + 1}: ${citation.section}`} disabled={!safe} onPress={() => { if (!citation.source_url || !safe) return; setFailed(false); void Linking.openURL(citation.source_url).catch(() => setFailed(true)); }}>
          <Text style={styles.link}>[{index + 1}] {citation.section} · {citation.doc_id}</Text>
          <Text selectable style={styles.caption}>{citation.source_type === "trip_context" ? "Thông tin từ lịch trình đã lưu của bạn, không phải xác nhận thời gian thực." : citation.source_url}</Text>
        </Pressable>
        <Text selectable style={styles.quote}>{citation.quote}</Text>
      </View>;
    })}
    {failed ? <Text accessibilityRole="alert" style={styles.error}>Không mở được nguồn. Bạn có thể sao chép địa chỉ ở trên.</Text> : null}
  </View>;
}
