import { useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { AppState, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { NavigationContext } from "@react-navigation/native";
import { Headphones, Pause, Play, RotateCcw, SlidersHorizontal } from "lucide-react-native";
import type { Voice } from "expo-speech";
import * as Speech from "../narrationSpeechEngine";
import { tokens } from "../../../theme/tokens";
import { narrationSpeechText, narrationVoices, speechChunk } from "../narrationSpeech";

export function NarrationPlayer({ answer, language, autoPlay = false }: {
  answer: string; language: "vi" | "en"; autoPlay?: boolean;
}) {
  const text = useMemo(() => narrationSpeechText(answer), [answer]);
  const navigation = useContext(NavigationContext);
  const [playing, setPlaying] = useState(false);
  const [position, setPosition] = useState(0);
  const [rate, setRate] = useState(1);
  const [voice, setVoice] = useState<string | undefined>();
  const [voices, setVoices] = useState<Voice[]>([]);
  const [voicesLoading, setVoicesLoading] = useState(true);
  const [readingVoice, setReadingVoice] = useState<Voice | null>(null);
  const [settings, setSettings] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const epoch = useRef(0);
  const cursor = useRef(0);
  const mounted = useRef(true);
  const watchdog = useRef<ReturnType<typeof setTimeout> | null>(null);
  const options = useRef({ rate, voice, text, language });
  options.current = { rate, voice, text, language };

  const clearWatchdog = useCallback(() => {
    if (watchdog.current) clearTimeout(watchdog.current);
    watchdog.current = null;
  }, []);
  const stop = useCallback(() => {
    epoch.current++;
    clearWatchdog();
    void Speech.stop().catch(() => undefined);
  }, [clearWatchdog]);
  const pause = useCallback(() => { stop(); setPlaying(false); }, [stop]);
  const loadVoices = useCallback(async () => {
    const requestedLanguage = options.current.language;
    if (mounted.current) setVoicesLoading(true);
    try {
      const items = narrationVoices(await Speech.getAvailableVoicesAsync(requestedLanguage), requestedLanguage);
      if (mounted.current && options.current.language === requestedLanguage) setVoices(items);
      return items;
    } finally {
      if (mounted.current && options.current.language === requestedLanguage) setVoicesLoading(false);
    }
  }, []);

  const play = useCallback(async (restart = false) => {
    const config = options.current;
    if (!config.text) return;
    if (Platform.OS === "web" && (typeof window === "undefined" || !window.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined")) {
      setError("Trình duyệt này chưa hỗ trợ đọc thuyết minh. Bạn vẫn có thể đọc toàn bộ nội dung bên dưới.");
      return;
    }
    const id = ++epoch.current;
    clearWatchdog();
    setError(null); setPlaying(true);
    const offset = restart || cursor.current >= config.text.length ? 0 : cursor.current;
    cursor.current = offset; setPosition(offset);
    try {
      await Speech.stop();
      if (!mounted.current || epoch.current !== id) return;
      const available = await loadVoices();
      if (!mounted.current || epoch.current !== id) return;
      const chosen = config.voice ? available.find((item) => item.identifier === config.voice) : available[0];
      if (!chosen) {
        setPlaying(false); setReadingVoice(null); setSettings(true);
        setError(`Chưa có giọng ${config.language === "vi" ? "Tiếng Việt" : "English"} phù hợp trên trình duyệt/thiết bị. Hãy cài hoặc bật giọng đúng ngôn ngữ rồi tải lại danh sách giọng. App không dùng giọng ngôn ngữ khác để đọc thay.`);
        return;
      }
      setReadingVoice(chosen);
      const fail = () => {
        if (!mounted.current || epoch.current !== id) return;
        stop(); setPlaying(false);
        setError("Chưa phát được giọng đọc. Hãy bấm Nghe thuyết minh để thử lại và kiểm tra âm lượng/giọng đọc trên thiết bị.");
      };
      const read = (from: number) => {
        if (!mounted.current || epoch.current !== id) return;
        const chunk = speechChunk(config.text, from);
        cursor.current = from; setPosition(from);
        clearWatchdog();
        watchdog.current = setTimeout(fail, 15_000);
        try { Speech.speak(chunk.text, {
          language: chosen.language.replace(/_/g, "-"),
          rate: config.rate, voice: chosen.identifier,
          onStart: () => { if (epoch.current === id) clearWatchdog(); },
          onBoundary: (event: { charIndex: number }) => {
            if (!mounted.current || epoch.current !== id || !Number.isFinite(event.charIndex)) return;
            clearWatchdog();
            cursor.current = Math.min(chunk.end, from + Math.max(0, event.charIndex));
            setPosition(cursor.current);
          },
          onDone: () => {
            if (!mounted.current || epoch.current !== id) return;
            clearWatchdog(); cursor.current = chunk.end; setPosition(chunk.end);
            if (chunk.end < config.text.length) read(chunk.end);
            else setPlaying(false);
          },
          onError: fail,
          onStopped: () => { if (mounted.current && epoch.current === id) { clearWatchdog(); setPlaying(false); } }
        }); } catch { fail(); }
      };
      read(offset);
    } catch {
      if (mounted.current && epoch.current === id) {
        stop(); setPlaying(false); setError("Chưa khởi tạo được giọng đọc. Nội dung thuyết minh vẫn hiển thị bên dưới.");
      }
    }
  }, [clearWatchdog, loadVoices, stop]);

  useEffect(() => {
    mounted.current = true;
    cursor.current = 0; setPosition(0); setPlaying(false);
    void loadVoices().catch(() => undefined);
    const listener = AppState.addEventListener("change", (state) => { if (state === "background") pause(); });
    const blur = navigation?.addListener("blur", pause);
    const visibility = () => { if (typeof document !== "undefined" && document.hidden) pause(); };
    if (typeof document !== "undefined") document.addEventListener("visibilitychange", visibility);
    const voicesChanged = () => { void loadVoices().catch(() => undefined); };
    const browserSpeech = Platform.OS === "web" && typeof window !== "undefined" ? window.speechSynthesis : undefined;
    browserSpeech?.addEventListener?.("voiceschanged", voicesChanged);
    if (autoPlay && AppState.currentState !== "background" && !(typeof document !== "undefined" && document.hidden)) {
      void play(true);
    }
    return () => {
      mounted.current = false; stop(); listener.remove(); blur?.();
      browserSpeech?.removeEventListener?.("voiceschanged", voicesChanged);
      if (typeof document !== "undefined") document.removeEventListener("visibilitychange", visibility);
    };
  }, [autoPlay, language, loadVoices, navigation, pause, play, stop, text]);

  const progress = text.length ? Math.min(100, Math.floor(position / text.length * 100)) : 0;
  return <View style={styles.section} testID="narration-player">
    <View style={styles.headingRow}><Headphones size={24} color={tokens.color.primary} /><Text accessibilityRole="header" style={styles.heading}>Nghe thuyết minh</Text></View>
    <Pressable accessibilityRole="button" accessibilityState={{ expanded: settings }} onPress={() => setSettings(!settings)} style={styles.settingsButton}>
      <SlidersHorizontal size={18} color={tokens.color.primary} /><Text style={styles.link}>Giọng đọc · Tốc độ</Text>
    </Pressable>
    {settings ? <View style={styles.settings}>
      <Text style={styles.caption}>Tốc độ đọc</Text><View style={styles.rates}>{[0.75, 1, 1.25, 1.5].map((value) => <Pressable key={value} accessibilityRole="button" accessibilityLabel={`Tốc độ ${value}x`} accessibilityState={{ selected: value === rate }} onPress={() => { pause(); setRate(value); }} style={[styles.rate, value === rate && styles.selected]}><Text style={styles.link}>{value.toFixed(value === 1 ? 1 : 2).replace(/0$/, value === 1 ? "0" : "")}x</Text></Pressable>)}</View>
      <Text style={styles.caption}>Giọng {language === "vi" ? "Tiếng Việt" : "English"} trên thiết bị</Text>
      {voicesLoading ? <Text style={styles.caption}>Đang tải giọng đọc…</Text> : null}
      {!voicesLoading && !voices.length ? <Text style={styles.caption}>Thiết bị chưa cung cấp giọng {language === "vi" ? "Tiếng Việt" : "English"}.</Text> : null}
      <Pressable accessibilityRole="button" accessibilityState={{ selected: !voice, disabled: voicesLoading || !voices.length }} disabled={voicesLoading || !voices.length} onPress={() => { pause(); setVoice(undefined); }} style={[styles.voice, !voice && styles.selected]}><Text style={styles.link}>Tự chọn giọng đúng ngôn ngữ</Text></Pressable>
      {voices.map((item) => <Pressable accessibilityRole="button" accessibilityState={{ selected: item.identifier === voice }} key={item.identifier} onPress={() => { pause(); setVoice(item.identifier); }} style={[styles.voice, item.identifier === voice && styles.selected]}><Text style={styles.link}>{item.name}</Text></Pressable>)}
      <Pressable accessibilityRole="button" onPress={() => { void loadVoices().catch(() => setError("Chưa tải được giọng đọc. Hãy thử lại.")); }} style={styles.voice}><Text style={styles.link}>Tải lại danh sách giọng</Text></Pressable>
    </View> : null}
    <View style={styles.player}>
      <View accessibilityRole="progressbar" accessibilityLabel="Tiến độ đọc nội dung" accessibilityValue={{ min: 0, max: 100, now: progress }} style={styles.track}><View style={[styles.progress, { width: `${progress}%` }]} /></View>
      <Text style={styles.progressLabel}>{progress === 100 ? "Đã đọc xong" : `Đã đọc ${progress}% nội dung`}</Text>
      <View style={styles.controls}>
        <Pressable accessibilityRole="button" accessibilityLabel="Nghe lại từ đầu" disabled={!text} onPress={() => void play(true)} style={styles.replay}><RotateCcw size={20} color={tokens.color.white} /><Text style={styles.replayText}>Nghe lại</Text></Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={playing ? "Tạm dừng thuyết minh" : "Nghe thuyết minh"} disabled={!text} onPress={() => playing ? pause() : void play()} style={styles.play}>
          {playing ? <Pause size={20} color={tokens.color.ink} /> : <Play size={20} color={tokens.color.ink} />}<Text style={styles.playText}>{playing ? "Tạm dừng" : position > 0 && progress < 100 ? "Tiếp tục" : "Nghe thuyết minh"}</Text>
        </Pressable>
      </View>
      <Text style={styles.playerCaption}>Tốc độ {rate.toFixed(rate === 1 ? 1 : 2).replace(/0$/, rate === 1 ? "0" : "")}x · Chỉ đọc nội dung, không đọc trích dẫn và nguồn.</Text>
      {readingVoice ? <Text style={styles.playerCaption}>Giọng đọc: {readingVoice.name} · {readingVoice.language}</Text> : null}
    </View>
    {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
  </View>;
}

const styles = StyleSheet.create({
  section: { gap: 16 }, headingRow: { flexDirection: "row", gap: 10, alignItems: "center" },
  heading: { fontFamily: tokens.font.bold, fontSize: 22, fontWeight: "700", color: tokens.color.text },
  settingsButton: { minHeight: 48, backgroundColor: tokens.color.surface, borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: 26, flexDirection: "row", gap: 8, alignItems: "center", justifyContent: "center", padding: 12, ...tokens.shadow.card },
  settings: { gap: 12, padding: 16, borderRadius: 22, backgroundColor: tokens.color.surface, borderWidth: 1, borderColor: tokens.color.borderSubtle },
  rates: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  rate: { paddingHorizontal: 15, minHeight: 44, justifyContent: "center", borderWidth: 1, borderColor: tokens.color.borderSubtle, borderRadius: 24, backgroundColor: tokens.color.bg },
  voice: { padding: 12, minHeight: 44, borderRadius: 14, borderWidth: 1, borderColor: tokens.color.borderSubtle, backgroundColor: tokens.color.bg },
  selected: { backgroundColor: tokens.color.greenSoft, borderColor: tokens.color.green },
  player: { backgroundColor: tokens.color.ink, borderRadius: 28, padding: 20, gap: 16, ...tokens.shadow.floating },
  track: { height: 8, backgroundColor: "rgba(255,255,255,0.22)", borderRadius: 8, overflow: "hidden" },
  progress: { height: 8, backgroundColor: tokens.color.lime, borderRadius: 8 },
  progressLabel: { textAlign: "center", color: tokens.color.white, fontFamily: tokens.font.monoMedium, fontSize: 13 },
  controls: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 12 },
  play: { flexDirection: "row", gap: 8, minHeight: 48, backgroundColor: tokens.color.lime, borderRadius: 26, paddingHorizontal: 20, paddingVertical: 12, alignItems: "center", justifyContent: "center" },
  playText: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 15, fontWeight: "700" },
  replay: { flexDirection: "row", gap: 7, paddingHorizontal: 14, paddingVertical: 12, minHeight: 48, borderWidth: 1, borderColor: "rgba(255,255,255,0.28)", borderRadius: 26, alignItems: "center" },
  replayText: { color: tokens.color.white, fontFamily: tokens.font.semibold, fontWeight: "600", fontSize: 14 },
  link: { color: tokens.color.green, fontFamily: tokens.font.semibold, fontWeight: "600", fontSize: 14 },
  caption: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  playerCaption: { color: "rgba(255,255,255,0.72)", fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  error: { color: tokens.color.danger, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 22 }
});
