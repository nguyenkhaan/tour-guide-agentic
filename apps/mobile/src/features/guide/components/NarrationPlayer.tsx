import { useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { AppState, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { NavigationContext } from "@react-navigation/native";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { Voice } from "expo-speech";
import * as Speech from "../narrationSpeechEngine";
import { tokens } from "../../../theme/tokens";
import { narrationSpeechText, narrationVoices, speechChunk } from "../narrationSpeech";

/** Decorative bar heights for the `.wave`; the filled share is the real reading progress. */
const WAVE = [10, 18, 24, 14, 20, 9, 16, 22, 12, 19, 8, 15, 21, 11, 17, 9, 14, 20];

export function NarrationPlayer({ answer, language, autoPlay = false, initialRate = 1, initialVoice, onPreferencesChange, modeLabel }: {
  answer: string; language: "vi" | "en"; autoPlay?: boolean;
  /** "Ngắn" / "Chi tiết", shown after the playback status. */
  modeLabel?: string;
  initialRate?: number; initialVoice?: string;
  onPreferencesChange?: (rate: number, voice: string | undefined) => void;
}) {
  const text = useMemo(() => narrationSpeechText(answer), [answer]);
  const navigation = useContext(NavigationContext);
  const [playing, setPlaying] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [position, setPosition] = useState(0);
  const [rate, setRate] = useState(initialRate);
  const [voice, setVoice] = useState(initialVoice);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [voicesLoading, setVoicesLoading] = useState(true);
  const [settings, setSettings] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [wordProgress, setWordProgress] = useState(false);
  const voiceRequest = useRef(0);
  const epoch = useRef(0);
  const cursor = useRef(0);
  const mounted = useRef(true);
  const watchdog = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stopping = useRef(Promise.resolve());
  const options = useRef({ rate, voice, text, language });
  options.current = { rate, voice, text, language };

  const clearWatchdog = useCallback(() => {
    if (watchdog.current) clearTimeout(watchdog.current);
    watchdog.current = null;
  }, []);
  const stopEngine = useCallback(() => {
    stopping.current = stopping.current.then(() => Speech.stop()).catch(() => undefined);
    return stopping.current;
  }, []);
  const stop = useCallback(() => {
    epoch.current++;
    clearWatchdog();
    void stopEngine();
  }, [clearWatchdog, stopEngine]);
  const pause = useCallback(() => { stop(); setPlaying(false); setPreparing(false); }, [stop]);
  const loadVoices = useCallback(async () => {
    const requestedLanguage = options.current.language;
    const request = ++voiceRequest.current;
    if (mounted.current) { setVoicesLoading(true); setVoiceError(null); }
    try {
      const items = narrationVoices(await Speech.getAvailableVoicesAsync(requestedLanguage), requestedLanguage);
      if (mounted.current && request === voiceRequest.current && options.current.language === requestedLanguage) setVoices(items);
      return items;
    } catch (caught) {
      if (mounted.current && request === voiceRequest.current) setVoiceError("Chưa tải được danh sách giọng đọc. Hãy thử tải lại.");
      throw caught;
    } finally {
      if (mounted.current && request === voiceRequest.current && options.current.language === requestedLanguage) setVoicesLoading(false);
    }
  }, []);

  const play = useCallback(async (restart = false) => {
    const config = options.current;
    if (!config.text || AppState.currentState === "background" || (typeof document !== "undefined" && document.hidden)) return;
    if (Platform.OS === "web" && (typeof window === "undefined" || !window.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined")) {
      setError("Trình duyệt này chưa hỗ trợ đọc thuyết minh. Bạn vẫn có thể đọc toàn bộ nội dung bên dưới.");
      return;
    }
    const id = ++epoch.current;
    clearWatchdog();
    setError(null); setPlaying(false); setPreparing(true);
    watchdog.current = setTimeout(() => {
      if (!mounted.current || epoch.current !== id) return;
      pause(); setError("Chuẩn bị giọng đọc quá lâu. Hãy thử lại.");
    }, 15_000);
    const offset = restart || cursor.current >= config.text.length ? 0 : cursor.current;
    cursor.current = offset; setPosition(offset);
    try {
      await stopEngine();
      if (!mounted.current || epoch.current !== id) return;
      const available = await loadVoices();
      if (!mounted.current || epoch.current !== id) return;
      const chosen = config.voice ? available.find((item) => item.identifier === config.voice) : available[0];
      if (!chosen) {
        clearWatchdog(); setPlaying(false); setPreparing(false); setSettings(true);
        setError(config.voice && available.length ? "Giọng đã chọn không còn khả dụng. Hãy chọn giọng khác hoặc tự chọn giọng đúng ngôn ngữ." : `Chưa có giọng ${config.language === "vi" ? "Tiếng Việt" : "English"} phù hợp trên trình duyệt/thiết bị. Hãy cài hoặc bật giọng đúng ngôn ngữ rồi tải lại danh sách giọng. App không dùng giọng ngôn ngữ khác để đọc thay.`);
        return;
      }
      const fail = () => {
        if (!mounted.current || epoch.current !== id) return;
        stop(); setPlaying(false); setPreparing(false);
        setError("Chưa phát được giọng đọc. Hãy bấm Nghe thuyết minh để thử lại và kiểm tra âm lượng/giọng đọc trên thiết bị.");
      };
      let chunkSequence = 0;
      const read = (from: number) => {
        if (!mounted.current || epoch.current !== id) return;
        const sequence = ++chunkSequence;
        const isCurrent = () => mounted.current && epoch.current === id && chunkSequence === sequence;
        const chunk = speechChunk(config.text, from);
        cursor.current = from; setPosition(from);
        clearWatchdog();
        watchdog.current = setTimeout(fail, 15_000);
        try { Speech.speak(chunk.text, {
          language: chosen.language.replace(/_/g, "-"),
          rate: config.rate, voice: chosen.identifier,
          onStart: () => { if (isCurrent()) { clearWatchdog(); setPreparing(false); setPlaying(true); } },
          onBoundary: (event: { charIndex: number }) => {
            if (!isCurrent() || !Number.isFinite(event.charIndex)) return;
            clearWatchdog();
            setPreparing(false); setPlaying(true); setWordProgress(true);
            cursor.current = Math.max(cursor.current, Math.min(chunk.end, from + Math.max(0, event.charIndex)));
            setPosition(cursor.current);
          },
          onDone: () => {
            if (!isCurrent()) return;
            chunkSequence++;
            clearWatchdog(); cursor.current = chunk.end; setPosition(chunk.end);
            if (chunk.end < config.text.length) read(chunk.end);
            else { setPlaying(false); setPreparing(false); }
          },
          onError: () => { if (isCurrent()) fail(); },
          onStopped: () => { if (isCurrent()) pause(); }
        }); } catch { fail(); }
      };
      read(offset);
    } catch {
      if (mounted.current && epoch.current === id) {
        stop(); setPlaying(false); setPreparing(false); setError("Chưa khởi tạo được giọng đọc. Nội dung thuyết minh vẫn hiển thị bên dưới.");
      }
    }
  }, [clearWatchdog, loadVoices, pause, stop, stopEngine]);

  useEffect(() => {
    mounted.current = true;
    cursor.current = 0; setPosition(0); setPlaying(false); setPreparing(false); setWordProgress(false);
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
  const selectedVoice = voice ? voices.find((item) => item.identifier === voice) : voices[0];
  const missingVoice = !voicesLoading && !voiceError && Boolean(voice) && !selectedVoice;
  const canApply = !voicesLoading && !voiceError && Boolean(selectedVoice) && Boolean(text);
  const choose = (nextRate: number, nextVoice: string | undefined) => {
    pause(); setRate(nextRate); setVoice(nextVoice); setError(null);
    onPreferencesChange?.(nextRate, nextVoice);
  };
  return <View style={styles.section} testID="narration-player">
    {settings ? <Modal transparent animationType="fade" onRequestClose={() => setSettings(false)}>
      <View style={styles.overlay}>
        <Pressable accessibilityRole="button" accessibilityLabel="Đóng cấu hình giọng đọc" onPress={() => setSettings(false)} style={StyleSheet.absoluteFill} />
        <View style={styles.settings}>
          <View style={styles.grab} />
          <View style={styles.settingsHeader}>
            <Text accessibilityRole="header" style={styles.sheetTitle}>Giọng đọc · Tốc độ</Text>
            <Pressable accessibilityRole="button" onPress={() => setSettings(false)} style={styles.rate}><Text style={styles.link}>Xong</Text></Pressable>
          </View>
          <ScrollView contentContainerStyle={styles.settingsContent} keyboardShouldPersistTaps="handled">
            <Text style={styles.caption}>Tốc độ đọc</Text><View style={styles.rates}>{[0.75, 1, 1.25, 1.5].map((value) => <Pressable key={value} accessibilityRole="button" accessibilityLabel={`Tốc độ ${value}x`} accessibilityState={{ selected: value === rate }} onPress={() => choose(value, voice)} style={[styles.rate, value === rate && styles.selected]}><Text style={[styles.link, value === rate && styles.selectedText]}>{value.toFixed(value === 1 ? 1 : 2).replace(/0$/, value === 1 ? "0" : "")}x</Text></Pressable>)}</View>
            <Text style={styles.caption}>Giọng {language === "vi" ? "Tiếng Việt" : "English"} trên thiết bị</Text>
            {voicesLoading ? <Text style={styles.caption}>Đang tải giọng đọc…</Text> : null}
            {!voicesLoading && !voiceError && !voices.length ? <Text style={styles.caption}>Thiết bị chưa cung cấp giọng {language === "vi" ? "Tiếng Việt" : "English"}.</Text> : null}
            {voiceError ? <Text accessibilityRole="alert" style={styles.error}>{voiceError}</Text> : null}
            {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
            {missingVoice && !error ? <Text accessibilityRole="alert" style={styles.error}>Giọng đã chọn không còn khả dụng. Hãy chọn giọng khác hoặc tự chọn giọng đúng ngôn ngữ.</Text> : null}
            <Text style={styles.caption}>{`Cấu hình: ${rate}x · ${selectedVoice ? `${selectedVoice.name} · ${selectedVoice.language}` : "Chưa có giọng phù hợp"}`}</Text>
            <Text style={styles.caption}>Chỉ đọc nội dung, không đọc trích dẫn và URL. Khi thiết bị không cung cấp vị trí từng từ, tiến độ cập nhật theo đoạn hoàn tất và tiếp tục từ đầu đoạn chưa đọc xong.</Text>
            <Pressable accessibilityRole="button" accessibilityState={{ selected: !voice, disabled: voicesLoading || !voices.length }} disabled={voicesLoading || !voices.length} onPress={() => choose(rate, undefined)} style={[styles.voice, !voice && styles.selected]}><Text style={[styles.link, !voice && styles.selectedText]}>Tự chọn giọng đúng ngôn ngữ</Text></Pressable>
            {voices.map((item) => <Pressable accessibilityRole="button" accessibilityLabel={item.name} accessibilityState={{ selected: item.identifier === voice }} key={item.identifier} onPress={() => choose(rate, item.identifier)} style={[styles.voice, item.identifier === voice && styles.selected]}><Text style={[styles.link, item.identifier === voice && styles.selectedText]}>{item.name}</Text><Text style={[styles.caption, item.identifier === voice && styles.selectedText]}>{item.language}</Text></Pressable>)}
            <Pressable accessibilityRole="button" disabled={voicesLoading} onPress={() => { pause(); void loadVoices().catch(() => undefined); }} style={styles.voice}><Text style={styles.link}>Tải lại danh sách giọng</Text></Pressable>
          </ScrollView>
          <Pressable accessibilityRole="button" disabled={!canApply} accessibilityState={{ disabled: !canApply }} onPress={() => { setSettings(false); void play(); }} style={[styles.apply, !canApply && styles.disabled]}><Text style={styles.selectedText}>Áp dụng và nghe tiếp</Text></Pressable>
        </View>
      </View>
    </Modal> : null}
    {!settings && (error || voiceError) ? <Text accessibilityRole="alert" style={styles.error}>{error ?? voiceError}</Text> : null}
    {/* `.player`: floating ink bar, 52px blue play button, wave filled by real progress */}
    <View style={styles.player}>
      <View style={styles.playerRow}>
        <Pressable accessibilityRole="button" accessibilityLabel={preparing ? "Dừng chuẩn bị thuyết minh" : playing ? "Tạm dừng thuyết minh" : "Nghe thuyết minh"} disabled={!text} onPress={() => playing || preparing ? pause() : void play()} style={styles.play}>
          <MaterialIcons color={tokens.color.white} name={playing || preparing ? "pause" : "play-arrow"} size={28} />
        </Pressable>
        <View style={styles.playerBody}>
          <View style={styles.statusRow}>
            <Text numberOfLines={1} style={styles.status}>{`${preparing ? "Đang chuẩn bị" : playing ? "Đang đọc" : "Thuyết minh"}${modeLabel ? ` · ${modeLabel}` : ""}`}</Text>
            <Text style={styles.progressLabel}>{progress === 100 ? "Đã đọc xong" : `${progress}%`}</Text>
          </View>
          <View accessibilityRole="progressbar" accessibilityLabel="Tiến độ đọc nội dung" accessibilityHint={wordProgress ? "Cập nhật theo vị trí từ đang đọc" : "Cập nhật theo đoạn hoàn tất khi thiết bị không cung cấp vị trí từng từ"} accessibilityValue={{ min: 0, max: 100, now: progress }} style={styles.wave}>
            {WAVE.map((height, index) => <View key={index} style={[styles.waveBar, { height }, index < Math.round(progress / 100 * WAVE.length) && styles.waveBarOn]} />)}
          </View>
        </View>
      </View>
      <View style={styles.playerTools}>
        <Pressable accessibilityRole="button" accessibilityLabel="Nghe lại từ đầu" disabled={!text} onPress={() => void play(true)} style={styles.tool}><MaterialIcons color={tokens.color.white} name="replay" size={16} /><Text style={styles.toolText}>Nghe lại</Text></Pressable>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded: settings }} onPress={() => setSettings(!settings)} style={styles.tool}><MaterialIcons color={tokens.color.white} name="tune" size={16} /><Text style={styles.toolText}>Giọng đọc · Tốc độ</Text></Pressable>
        <Pressable accessibilityLabel="Đổi tốc độ đọc" accessibilityRole="button" onPress={() => setSettings(true)} style={styles.ratePill}><Text numberOfLines={1} style={styles.toolMeta}>{`${rate.toFixed(rate === 1 ? 1 : 2).replace(/0$/, rate === 1 ? "0" : "")}x`}</Text></Pressable>
      </View>
    </View>
  </View>;
}

// `.player` / `.pp` / `.wave` (06-guide.html NAR-03); settings as a kit bottom sheet.
const styles = StyleSheet.create({
  section: { gap: 10 },
  overlay: { flex: 1, justifyContent: "flex-end", backgroundColor: tokens.color.backdrop },
  settings: { backgroundColor: tokens.color.card, borderTopLeftRadius: 32, borderTopRightRadius: 32, maxHeight: "85%", overflow: "hidden", width: "100%", ...tokens.shadow.nav },
  grab: { alignSelf: "center", backgroundColor: tokens.color.mistTrack, borderRadius: 2, height: 4, marginTop: 12, width: 40 },
  settingsHeader: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 24, paddingTop: 10, paddingBottom: 8, gap: 12 },
  settingsContent: { gap: 12, paddingHorizontal: 24, paddingBottom: 8 },
  apply: { backgroundColor: tokens.color.roamBlue, alignItems: "center", justifyContent: "center", minHeight: 56, marginHorizontal: 24, marginBottom: 24, marginTop: 8, borderRadius: tokens.radius.md, ...tokens.shadow.cta },
  disabled: { opacity: 0.5 },
  rates: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  rate: { backgroundColor: tokens.color.card, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.pill, borderWidth: 1, justifyContent: "center", minHeight: 40, paddingHorizontal: 16 },
  voice: { backgroundColor: tokens.color.skyGround, borderColor: "transparent", borderRadius: tokens.radius.md, borderWidth: 1.5, minHeight: 48, justifyContent: "center", padding: 12 },
  selected: { backgroundColor: tokens.color.roamBlue, borderColor: tokens.color.roamBlue },
  selectedText: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 14 },
  sheetTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: 16 },
  link: { color: tokens.color.inkSoft, fontFamily: tokens.font.semibold, fontSize: 13.5 },
  caption: { color: tokens.color.slateMuted, fontFamily: tokens.font.regular, fontSize: 13, lineHeight: 20 },
  player: { backgroundColor: tokens.color.ink, borderRadius: 32, gap: 6, paddingBottom: 10, paddingLeft: 12, paddingRight: 16, paddingTop: 12, ...tokens.shadow.hero },
  playerRow: { alignItems: "center", flexDirection: "row", gap: 12 },
  play: { alignItems: "center", backgroundColor: tokens.color.roamBlue, borderRadius: 26, height: 52, justifyContent: "center", width: 52 },
  playerBody: { flex: 1, minWidth: 0 },
  statusRow: { alignItems: "center", flexDirection: "row", gap: 8, justifyContent: "space-between" },
  status: { color: tokens.color.white, flexShrink: 1, fontFamily: tokens.font.bold, fontSize: 13.5 },
  progressLabel: { color: "rgba(255, 255, 255, 0.75)", fontFamily: tokens.font.monoMedium, fontSize: 12 },
  wave: { alignItems: "center", flexDirection: "row", gap: 3, height: 26, marginTop: 4 },
  waveBar: { backgroundColor: "rgba(255, 255, 255, 0.35)", borderRadius: 2, width: 3 },
  waveBarOn: { backgroundColor: tokens.color.roamBlueLight },
  playerTools: { alignItems: "center", flexDirection: "row", gap: 6, paddingLeft: 4 },
  tool: { alignItems: "center", borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, minHeight: 40, paddingHorizontal: 8 },
  toolText: { color: "rgba(255, 255, 255, 0.85)", fontFamily: tokens.font.semibold, fontSize: 12 },
  ratePill: { backgroundColor: "rgba(255, 255, 255, 0.12)", borderRadius: 12, justifyContent: "center", marginLeft: "auto", minHeight: 32, paddingHorizontal: 10 },
  toolMeta: { color: tokens.color.white, fontFamily: tokens.font.bold, fontSize: 13 },
  error: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 13, lineHeight: 20 }
});
