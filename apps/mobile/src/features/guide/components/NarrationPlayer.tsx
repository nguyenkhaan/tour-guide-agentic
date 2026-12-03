import { useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { AppState, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { NavigationContext } from "@react-navigation/native";
import { Pause, Play, RotateCcw, SlidersHorizontal } from "lucide-react-native";
import type { Voice } from "expo-speech";
import * as Speech from "../narrationSpeechEngine";
import { tokens } from "../../../theme/tokens";
import { narrationSpeechText, narrationVoices, speechChunk } from "../narrationSpeech";

export function NarrationPlayer({ answer, language, autoPlay = false, modeLabel }: {
  answer: string; language: "vi" | "en"; autoPlay?: boolean; modeLabel?: string;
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
  const status = playing ? "Đang đọc" : progress === 100 ? "Hoàn tất" : position > 0 ? "Tạm dừng" : "Sẵn sàng đọc";
  const filledBars = Math.round(WAVE.length * progress / 100);
  // 27-thuyet-minh: ink player with a lime play button and a lime waveform that fills as it reads.
  return <View style={styles.section} testID="narration-player">
    {settings ? <View style={styles.settings}>
      <Text style={styles.caption}>Tốc độ đọc</Text><View style={styles.rates}>{[0.75, 1, 1.25, 1.5].map((value) => <Pressable key={value} accessibilityRole="button" accessibilityLabel={`Tốc độ ${value}x`} accessibilityState={{ selected: value === rate }} onPress={() => { pause(); setRate(value); }} style={[styles.rate, value === rate && styles.selected]}><Text style={[styles.link, value === rate && styles.selectedText]}>{value.toFixed(value === 1 ? 1 : 2).replace(/0$/, value === 1 ? "0" : "")}x</Text></Pressable>)}</View>
      <Text style={styles.caption}>Giọng {language === "vi" ? "Tiếng Việt" : "English"} trên thiết bị</Text>
      {voicesLoading ? <Text style={styles.caption}>Đang tải giọng đọc…</Text> : null}
      {!voicesLoading && !voices.length ? <Text style={styles.caption}>Thiết bị chưa cung cấp giọng {language === "vi" ? "Tiếng Việt" : "English"}.</Text> : null}
      <Pressable accessibilityRole="button" accessibilityState={{ selected: !voice, disabled: voicesLoading || !voices.length }} disabled={voicesLoading || !voices.length} onPress={() => { pause(); setVoice(undefined); }} style={[styles.voice, !voice && styles.selected]}><Text style={[styles.link, !voice && styles.selectedText]}>Tự chọn giọng đúng ngôn ngữ</Text></Pressable>
      {voices.map((item) => <Pressable accessibilityRole="button" accessibilityState={{ selected: item.identifier === voice }} key={item.identifier} onPress={() => { pause(); setVoice(item.identifier); }} style={[styles.voice, item.identifier === voice && styles.selected]}><Text style={[styles.link, item.identifier === voice && styles.selectedText]}>{item.name}</Text></Pressable>)}
      <Pressable accessibilityRole="button" onPress={() => { void loadVoices().catch(() => setError("Chưa tải được giọng đọc. Hãy thử lại.")); }} style={styles.voice}><Text style={styles.link}>Tải lại danh sách giọng</Text></Pressable>
    </View> : null}
    {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
    <View style={styles.player}>
      <View style={styles.playerRow}>
        <Pressable accessibilityRole="button" accessibilityLabel={playing ? "Tạm dừng thuyết minh" : "Nghe thuyết minh"} disabled={!text} onPress={() => playing ? pause() : void play()} style={styles.play}>
          {playing ? <Pause size={22} color={tokens.color.ink} strokeWidth={1.9} /> : <Play size={22} color={tokens.color.ink} strokeWidth={1.9} />}
        </Pressable>
        <View style={styles.playerBody}>
          <View style={styles.playerHead}>
            <Text style={styles.playerTitle}>{modeLabel ? `${status} · ${modeLabel}` : status}</Text>
            <Text style={styles.progressLabel}>{progress === 100 ? "Đã đọc xong" : `Đã đọc ${progress}% nội dung`}</Text>
          </View>
          <View accessibilityRole="progressbar" accessibilityLabel="Tiến độ đọc nội dung" accessibilityValue={{ min: 0, max: 100, now: progress }} style={styles.wave}>
            {WAVE.map((height, index) => <View key={index} style={[styles.bar, { height }, index >= filledBars && styles.barRest]} />)}
          </View>
        </View>
      </View>
      <View style={styles.playerTools}>
        <Pressable accessibilityRole="button" accessibilityLabel="Nghe lại từ đầu" disabled={!text} hitSlop={6} onPress={() => void play(true)} style={styles.tool}><RotateCcw size={14} color={tokens.color.white} /><Text style={styles.toolText}>Nghe lại</Text></Pressable>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: settings }} hitSlop={6} onPress={() => setSettings(!settings)} style={styles.tool}><SlidersHorizontal size={14} color={tokens.color.white} /><Text style={styles.toolText}>Giọng đọc · Tốc độ</Text></Pressable>
        <Text numberOfLines={1} style={styles.toolMeta}>{`${rate.toFixed(rate === 1 ? 1 : 2).replace(/0$/, rate === 1 ? "0" : "")}x${readingVoice ? ` · ${readingVoice.name}` : ""}`}</Text>
      </View>
    </View>
  </View>;
}

/** Waveform heights from 27-thuyet-minh. */
const WAVE = [8, 14, 20, 12, 18, 24, 10, 16, 22, 12, 8, 18, 14, 20, 10, 6, 12, 16, 20, 10, 14, 8];

const styles = StyleSheet.create({
  section: { gap: 10 },
  settings: { backgroundColor: tokens.color.card, borderRadius: tokens.radius.xl, gap: 12, padding: 16, ...tokens.shadow.card },
  rates: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  rate: { backgroundColor: tokens.color.card, borderColor: tokens.color.line, borderRadius: tokens.radius.pill, borderWidth: 1.5, justifyContent: "center", minHeight: 40, paddingHorizontal: 16 },
  voice: { backgroundColor: tokens.color.bg, borderRadius: 14, minHeight: 44, justifyContent: "center", padding: 12 },
  selected: { backgroundColor: tokens.color.ink, borderColor: tokens.color.ink },
  selectedText: { color: tokens.color.white },
  link: { color: tokens.color.ink, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  caption: { color: tokens.color.muted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  player: { backgroundColor: tokens.color.ink, borderRadius: 28, paddingHorizontal: 14, paddingVertical: 12, ...tokens.shadow.floating },
  playerRow: { alignItems: "center", flexDirection: "row", gap: 12 },
  play: { alignItems: "center", backgroundColor: tokens.color.lime, borderRadius: 25, height: 50, justifyContent: "center", width: 50 },
  playerBody: { flex: 1, minWidth: 0 },
  playerHead: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  playerTitle: { color: tokens.color.white, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: 13.5 },
  progressLabel: { color: "rgba(255,255,255,0.7)", fontFamily: tokens.font.monoSemibold, fontSize: 10, letterSpacing: 1, textTransform: "uppercase" },
  wave: { alignItems: "center", flexDirection: "row", gap: 3, height: 26, marginTop: 4, overflow: "hidden" },
  bar: { backgroundColor: tokens.color.lime, borderRadius: 2, width: 3 },
  barRest: { opacity: 0.3 },
  playerTools: { alignItems: "center", flexDirection: "row", gap: 14, marginTop: 10 },
  tool: { alignItems: "center", flexDirection: "row", gap: 5, minHeight: 28 },
  toolText: { color: tokens.color.white, fontFamily: tokens.font.semibold, fontSize: 12 },
  toolMeta: { color: "rgba(255,255,255,0.6)", flex: 1, fontFamily: tokens.font.monoMedium, fontSize: 10.5, textAlign: "right" },
  error: { color: tokens.color.red, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 20 }
});
