import type { Voice } from "expo-speech";

export function narrationVoices(items: Voice[], language: "vi" | "en"): Voice[] {
  return items.filter((item) => item.language.toLowerCase().replace(/_/g, "-").split("-")[0] === language);
}

/** Only clean the spoken copy. The displayed answer and verified sources stay intact. */
export function narrationSpeechText(answer: string): string {
  return answer
    .replace(/\[[^\]\n]*§[^\]\n]*\]/gu, "")
    .replace(/\[\d+(?:\s*[,–-]\s*\d+)*\]/gu, "")
    .replace(/\[([^\]]+)\]\(https?:\/\/[^\s)]+\)/gu, "$1")
    .replace(/https?:\/\/[^\s<>]+/gu, "")
    .replace(/^\s{0,3}#{1,6}\s+/gmu, "")
    .replace(/\*\*|__/gu, "")
    .replace(/[ \t]+/gu, " ")
    .replace(/ +([.,;:!?])/gu, "$1")
    .trim();
}

/** Short utterances work on device engines with small limits and give fallback progress. */
export function speechChunk(text: string, offset: number): { text: string; end: number } {
  let end = Math.min(text.length, offset + 260);
  if (end < text.length) {
    const slice = text.slice(offset, end);
    const sentence = [...slice.matchAll(/[.!?]\s|\n/gu)].pop();
    const boundary = sentence ? sentence.index! + 1 : slice.lastIndexOf(" ");
    if (boundary > 0) end = offset + boundary;
  }
  return { text: text.slice(offset, end), end };
}
