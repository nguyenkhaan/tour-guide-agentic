import { useState, type ReactNode } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";

import type { Message, NarrationResponse } from "../../../api/client/tourGuideApi";
import { tokens } from "../../../theme/tokens";
import { citationLabel } from "../conversationCopy";
import { formatNarrationCitations, NarrationSources } from "../../guide/components/NarrationSources";
import { Modal, ScrollView } from "react-native";

type Citation = NarrationResponse["citations"][number];
function chatCitations(value: Message["citations_json"]): Citation[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item) => {
    if (typeof item.chunk_id !== "string" || typeof item.doc_id !== "string" ||
      typeof item.section !== "string" || typeof item.quote !== "string") return [];
    return [{
      chunk_id: item.chunk_id, doc_id: item.doc_id, section: item.section, quote: item.quote,
      source_url: typeof item.source_url === "string" ? item.source_url : null,
      source_type: "knowledge" as const
    }];
  });
}
const inlinePattern = /(\[(?:\d+)(?:,\s*\d+)*\]|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|`[^`\n]+`|\*[^*\n]+\*|_[^_\n]+_)/g;

function safeUrl(value: string): boolean {
  try {
    const parsed = new URL(value);
    return ["http:", "https:"].includes(parsed.protocol) && !parsed.username && !parsed.password;
  } catch { return false; }
}

function inline(content: string, citations: Citation[], openSource: (index: number) => void, depth = 0): ReactNode[] {
  if (depth > 4) return [content];
  const parts: ReactNode[] = [];
  let position = 0;
  for (const match of content.matchAll(inlinePattern)) {
    const token = match[0];
    const start = match.index;
    if (start > position) parts.push(content.slice(position, start));
    const key = `${start}-${depth}`;
    if (/^\[\d+(?:,\s*\d+)*\]$/.test(token)) {
      const numbers = [...token.matchAll(/\d+/g)].map(([number]) => Number(number));
      const valid = numbers.length > 0 && numbers.every((number) => number >= 1 && number <= citations.length);
      parts.push(valid ? <Text key={key} style={richStyles.citation}>[
        {numbers.map((number, numberIndex) => <Text key={number} accessibilityRole="button" onPress={() => openSource(number - 1)} testID={`inline-citation-${number}`}>
          {numberIndex ? ", " : ""}{number}
        </Text>)}]
      </Text> : token);
    } else if (token.startsWith("[")) {
      const split = token.indexOf("](");
      const label = token.slice(1, split);
      const url = token.slice(split + 2, -1);
      parts.push(safeUrl(url) ? <Text key={key} accessibilityRole="link" onPress={() => { void Linking.openURL(url).catch(() => undefined); }} style={richStyles.link}>{label}</Text> : label);
    } else if (token.startsWith("**") || token.startsWith("__")) {
      parts.push(<Text key={key} style={richStyles.bold}>{inline(token.slice(2, -2), citations, openSource, depth + 1)}</Text>);
    } else if (token.startsWith("~~")) {
      parts.push(<Text key={key} style={richStyles.strike}>{inline(token.slice(2, -2), citations, openSource, depth + 1)}</Text>);
    } else if (token.startsWith("`")) {
      parts.push(<Text key={key} style={richStyles.code}>{token.slice(1, -1)}</Text>);
    } else {
      parts.push(<Text key={key} style={richStyles.italic}>{inline(token.slice(1, -1), citations, openSource, depth + 1)}</Text>);
    }
    position = start + token.length;
  }
  if (position < content.length) parts.push(content.slice(position));
  return parts;
}

export function RichChatText({ message }: { message: Message }) {
  const [selected, setSelected] = useState<number | null>(null);
  const citations = chatCitations(message.citations_json);
  const labels = citations.length ? citations.map(citationLabel) : (message.citations_json ?? []).map(citationLabel);
  const answer = formatNarrationCitations(message.content.replace(/\r\n?/g, "\n"), citations);
  const lines = answer.split("\n");
  let fenced = false;
  return <>
    <View style={richStyles.body}>
      {lines.map((raw, index) => {
        if (/^\s*```/.test(raw)) { fenced = !fenced; return null; }
        if (fenced) return <Text key={index} selectable style={richStyles.codeBlock}>{raw || " "}</Text>;
        const heading = /^(#{1,3})\s+(.+)$/.exec(raw);
        const bullet = /^\s*([-*+] |\d+[.)] )(.+)$/.exec(raw);
        const quote = /^\s*>\s?(.*)$/.exec(raw);
        if (!raw.trim()) return <View key={index} style={richStyles.blank} />;
        if (/^\s*(---+|\*\*\*+)\s*$/.test(raw)) return <View key={index} style={richStyles.rule} />;
        if (bullet) return <View key={index} style={richStyles.listRow}><Text style={richStyles.marker}>{/^\d/.test(bullet[1]) ? bullet[1].trim() : "•"}</Text><Text selectable style={richStyles.text}>{inline(bullet[2], citations, setSelected)}</Text></View>;
        return <Text key={index} selectable style={[richStyles.text, heading && richStyles.heading, quote && richStyles.quote]}>
          {inline(heading?.[2] ?? quote?.[1] ?? raw, citations, setSelected)}
        </Text>;
      })}
    </View>
    {labels.length ? <View style={richStyles.sources}>{labels.map((label, index) => <Pressable key={`${index}-${label}`} accessibilityLabel={`Xem nguồn ${index + 1}: ${label}`} accessibilityRole="button" disabled={!citations[index]} onPress={() => setSelected(index)} style={richStyles.sourceChip}><Text numberOfLines={1} style={richStyles.sourceText}>[{index + 1}] {label}</Text></Pressable>)}</View> : null}
    <Modal visible={selected !== null} transparent animationType="fade" onRequestClose={() => setSelected(null)}>
      <View style={richStyles.overlay}><View style={richStyles.sheet}><ScrollView contentContainerStyle={richStyles.sheetContent}>
        <View style={richStyles.sheetHeader}><Text style={richStyles.sheetTitle}>Nguồn cho câu trả lời</Text><Pressable accessibilityLabel="Đóng nguồn" accessibilityRole="button" onPress={() => setSelected(null)}><Text style={richStyles.close}>Đóng</Text></Pressable></View>
        {selected !== null && citations[selected] ? <NarrationSources citations={[citations[selected]]} startIndex={selected} /> : null}
      </ScrollView></View></View>
    </Modal>
  </>;
}

const richStyles = StyleSheet.create({
  body: { gap: 2 },
  text: { color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 14, lineHeight: 21 },
  bold: { fontFamily: tokens.font.bold },
  italic: { fontStyle: "italic" },
  strike: { textDecorationLine: "line-through" },
  code: { backgroundColor: tokens.color.bg, fontFamily: tokens.font.monoMedium },
  codeBlock: { backgroundColor: tokens.color.bg, color: tokens.color.inkSoft, fontFamily: tokens.font.monoMedium, fontSize: 12, lineHeight: 19, paddingHorizontal: 8 },
  heading: { fontFamily: tokens.font.bold, fontSize: 16, lineHeight: 23, marginTop: 4 },
  quote: { borderLeftColor: tokens.color.roamBlue, borderLeftWidth: 3, color: tokens.color.slate, paddingLeft: 10 },
  blank: { height: 9 },
  rule: { backgroundColor: tokens.color.line, height: 1, marginVertical: 7 },
  listRow: { flexDirection: "row", gap: 7, paddingLeft: 3 },
  marker: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 14, lineHeight: 21 },
  citation: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 11 },
  link: { color: tokens.color.roamBlueDeep, textDecorationLine: "underline" },
  sources: { flexDirection: "row", flexWrap: "wrap", gap: 6, marginTop: 5 },
  sourceChip: { backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.pill, maxWidth: "100%", paddingHorizontal: 10, paddingVertical: 5 },
  sourceText: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 12 },
  overlay: { backgroundColor: "#0008", flex: 1, justifyContent: "center", padding: 20 },
  sheet: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, maxHeight: "80%" },
  sheetContent: { gap: 14, padding: 18 },
  sheetHeader: { alignItems: "center", flexDirection: "row", justifyContent: "space-between" },
  sheetTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 17 },
  close: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, padding: 8 },
});
