import type { ReactNode } from "react";
import { Linking, ScrollView, StyleSheet, Text, View, type StyleProp, type TextStyle } from "react-native";

import { tokens } from "../../theme/tokens";

function safeLink(value: string): string | null {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password ? value : null;
  } catch {
    return null;
  }
}

const LONG_PARAGRAPH = 320;
const PARAGRAPH_TARGET = 220;
const SENTENCE_BREAK = /(?<=[.!?…])\s+(?=[\p{Lu}\d"“(])/u;

function splitLongParagraph(line: string): string {
  if (line.length <= LONG_PARAGRAPH || line.includes("|") || /^\s*(?:#|>|[-+*•]\s|\d+[.)]\s)/.test(line)) return line;
  const paragraphs: string[] = [];
  let current = "";
  for (const sentence of line.split(SENTENCE_BREAK)) {
    current = current ? `${current} ${sentence}` : sentence;
    if (current.length >= PARAGRAPH_TARGET) {
      paragraphs.push(current);
      current = "";
    }
  }
  if (current) paragraphs.push(current);
  return paragraphs.join("\n");
}

/**
 * Restores line structure that models often flatten: inline list items and headings start a new
 * line, and one very long paragraph is split at sentence ends. Code blocks are left untouched.
 */
export function reflowAnswer(text: string): string {
  const normalized = text.replace(/\r\n?/g, "\n").trim();
  if (normalized.includes("```")) return normalized;
  return normalized
    .replace(/([.:;!?)])[ \t]+(?=(?:\d{1,2}[.)]|[-•*])[ \t]+\S)/g, "$1\n")
    .replace(/[ \t]+•[ \t]+/g, "\n• ")
    .replace(/[ \t]+(?=#{2,6}[ \t])/g, "\n")
    .split("\n")
    .map(splitLongParagraph)
    .join("\n");
}

/** A small native Markdown subset; raw HTML and images are rendered as text. */
export function ChatContent({ content, style, renderText = (text) => text }: {
  content: string;
  style?: StyleProp<TextStyle>;
  renderText?: (text: string) => ReactNode;
}) {
  const inline = (text: string): ReactNode[] => text.split(/(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\*[^*\n]+\*|\[[^\]\n]+\]\([^\s)]+\))/g).map((part, index) => {
    if (/^(\*\*|__)/.test(part)) return <Text key={index} style={styles.bold}>{renderText(part.slice(2, -2))}</Text>;
    if (part.startsWith("`")) return <Text key={index} style={styles.code}>{part.slice(1, -1)}</Text>;
    if (part.startsWith("*") && part.endsWith("*")) return <Text key={index} style={styles.italic}>{renderText(part.slice(1, -1))}</Text>;
    const link = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(part);
    if (link) {
      const url = safeLink(link[2]);
      return url ? <Text accessibilityRole="link" key={index} onPress={() => void Linking.openURL(url).catch(() => undefined)} style={styles.link}>{link[1]}</Text> : <Text key={index}>{link[1]}</Text>;
    }
    return <Text key={index}>{renderText(part)}</Text>;
  });
  const lines = reflowAnswer(content).split("\n");
  const blocks: ReactNode[] = [];
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (!line.trim()) continue;
    if (/^\s*```/.test(line)) {
      const code: string[] = [];
      while (++i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i]);
      blocks.push(<ScrollView horizontal key={i}><Text selectable style={[style, styles.codeBlock]}>{code.join("\n")}</Text></ScrollView>);
      continue;
    }
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1])) {
      const rows = [line];
      i += 1;
      while (i + 1 < lines.length && lines[i + 1].includes("|") && lines[i + 1].trim()) rows.push(lines[++i]);
      const cells = (row: string) => row.trim().replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim());
      blocks.push(<ScrollView horizontal key={i}><View accessibilityLabel="Bảng thông tin" style={styles.table}>{rows.map((row, rowIndex) => <View key={rowIndex} style={styles.tableRow}>{cells(row).map((cell, column) => <Text key={column} selectable style={[style, styles.cell, rowIndex === 0 && styles.bold]}>{inline(cell)}</Text>)}</View>)}</View></ScrollView>);
      continue;
    }
    const heading = /^\s{0,3}#{1,6}\s+(.+?)(?:\s+#+)?$/.exec(line);
    const list = /^\s*(?:[-+*•]|\d+[.)])\s+(.*)$/.exec(line);
    const quote = /^\s*>\s?(.*)$/.exec(line);
    if (/^\s*(?:---+|\*\*\*+)\s*$/.test(line)) {
      blocks.push(<View key={i} style={styles.rule} />);
    } else {
      blocks.push(<Text accessibilityRole={heading ? "header" : undefined} key={i} selectable style={[style, heading && styles.heading, quote && styles.quote]}>{inline(heading?.[1] ?? (list ? `${/^\s*\d/.test(line) ? line.trim().split(/\s/)[0] : "•"} ${list[1]}` : quote?.[1] ?? line))}</Text>);
    }
  }
  return <View style={styles.content}>{blocks}</View>;
}

const styles = StyleSheet.create({
  content: { gap: 8, alignSelf: "stretch" },
  bold: { fontWeight: "700" },
  italic: { fontStyle: "italic" },
  heading: { fontWeight: "700", fontSize: 17, marginTop: 4 },
  code: { fontFamily: "monospace", backgroundColor: tokens.color.skyGround },
  codeBlock: { fontFamily: "monospace", padding: 10 },
  link: { color: tokens.color.roamBlueDeep, textDecorationLine: "underline" },
  quote: { borderLeftWidth: 2, borderLeftColor: tokens.color.slate, paddingLeft: 10 },
  rule: { height: 1, backgroundColor: tokens.color.slate, opacity: 0.25 },
  table: { borderWidth: StyleSheet.hairlineWidth, borderColor: tokens.color.slate },
  tableRow: { flexDirection: "row" },
  cell: { width: 170, padding: 8, borderWidth: StyleSheet.hairlineWidth, borderColor: tokens.color.slate }
});
