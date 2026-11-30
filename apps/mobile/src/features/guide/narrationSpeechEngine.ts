import * as Speech from "expo-speech";
import { narrationVoices } from "./narrationSpeech";

// Native uses the installed device engine. The player must select a matching voice.
export const speak = Speech.speak;
export const stop = Speech.stop;
export async function getAvailableVoicesAsync(language?: "vi" | "en"): Promise<Speech.Voice[]> {
  const items = await Speech.getAvailableVoicesAsync();
  return language ? narrationVoices(items, language) : items;
}
