import { ChatContent } from "../../../components/conversation/ChatContent";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { NarrationRequest, NarrationResponse } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SegmentedControl } from "../../../components/SegmentedControl";
import { asApiClientError } from "../../../api/client/errors";
import type { RootStackParamList } from "../../../navigation/types";
import { materialIcon } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { NarrationPlayer } from "../components/NarrationPlayer";
import { citedText, formatNarrationCitations, NarrationSources } from "../components/NarrationSources";
import { destinationLabel } from "../guideCatalog";

type Props = NativeStackScreenProps<RootStackParamList, "NarrationReader">;
type Mode = "short" | "detailed";

export function NarrationReaderScreen({ route, navigation }: Props) {
  // Keying by route prevents a previous place's content/session leaking into a new place.
  return <Reader key={`${route.params.destinationId}:${route.params.poiId}:${route.params.tripId ?? "explore"}:${route.params.language ?? "vi"}`} {...{ route, navigation }} />;
}

function Reader({ route, navigation }: Props) {
  const { api } = useAuth();
  const { destinationId, poiId, title, tripId } = route.params;
  const [mode, setMode] = useState<Mode>("short");
  const [language, setLanguage] = useState<"vi" | "en">(route.params.language ?? "vi");
  const [result, setResult] = useState<NarrationResponse | null>(null);
  const [autoRead, setAutoRead] = useState(false);
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const session = useRef<string | null>(null);
  const pending = useRef<{ body: NarrationRequest; runId?: string } | null>(null);
  const cache = useRef(new Map<string, NarrationResponse>());
  const alive = useRef(true);
  const sending = useRef(false);
  const speechPreferences = useRef<{ rate: number; voices: Partial<Record<"vi" | "en", string>> }>({ rate: 1, voices: {} });

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const generate = async () => {
    if (sending.current) return;
    sending.current = true; setBusy(true); setError(null); setAutoRead(false); setResult(null);
    try {
      if (!session.current) {
        const created = tripId && api.createTripAssistantSession
          ? await api.createTripAssistantSession(tripId, { destination_id: destinationId, title: `Thuyết minh · ${title}` })
          : await api.createAgentSession({ destination_id: destinationId, title: `Thuyết minh · ${title}` });
        session.current = created.agent_session_id;
      }
      if (!alive.current) return;
      if (!pending.current) pending.current = { body: {
        destination_id: destinationId, poi_id: poiId, agent_session_id: session.current,
        language, preferred_language: language, intent: "knowledge", mode,
        question: language === "vi" ? `Thuyết minh về ${title}: lịch sử, văn hóa và kiến trúc dựa trên tài liệu đã kiểm chứng.` : `Introduce ${title}: history, culture and architecture based on verified evidence.`,
        client_turn_id: `reader-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
      } };
      const turn = pending.current;
      let job = turn.runId ? await api.getNarrationRun(turn.runId, destinationId) : await api.startNarrationRun(turn.body);
      turn.runId = job.run_id;
      const deadline = Date.now() + 190_000;
      while (job.status === "running") {
        if (!alive.current) return;
        const labels: Record<string, string> = { resolving: "Đang xác định địa điểm…", retrieving: "Đang tìm tài liệu…", generating: "Đang soạn thuyết minh…", checking_citation: "Đang kiểm tra nguồn…", responding: "Đang hoàn tất…" };
        setStage(labels[job.current_stage ?? ""] ?? "Đang chuẩn bị thuyết minh…");
        if (Date.now() > deadline) throw new Error("Reader polling deadline");
        await new Promise((resolve) => setTimeout(resolve, 700));
        if (!alive.current) return;
        job = await api.getNarrationRun(job.run_id, destinationId);
      }
      if (!alive.current) return;
      if (!job.result) { pending.current = null; throw new Error("No narration result"); }
      pending.current = null;
      if (job.result.status === "provider_unavailable" || job.result.status === "generation_failed") {
        setError(job.result.error_code === "timeout" ? "Tạo thuyết minh quá thời gian chờ. Bạn có thể thử lại." : job.result.status === "provider_unavailable" ? "Dịch vụ thuyết minh tạm thời gián đoạn hoặc đang giới hạn lượt gọi. Bạn có thể thử lại." : "Chưa tạo được nội dung hợp lệ. Bạn có thể thử lại; đây không phải kết luận kho thiếu bằng chứng.");
      } else {
        cache.current.set(`${language}:${mode}`, job.result);
        setAutoRead(job.result.status === "completed");
        setResult(job.result);
      }
    } catch (caught) {
      const failure = asApiClientError(caught);
      if (failure.status === 404) pending.current = null;
      if (alive.current) setError(failure.kind === "unauthorized" ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại." : failure.status === 404 ? "Lượt xử lý không còn tồn tại. Bạn có thể tạo lại thuyết minh." : "Chưa nhận được thuyết minh. Thử lại sẽ tiếp tục kiểm tra cùng lượt đang xử lý.");
    } finally {
      sending.current = false;
      if (alive.current) { setBusy(false); setStage(""); }
    }
  };

  const select = (nextLanguage: "vi" | "en", nextMode: Mode) => {
    if (busy || pending.current) return;
    if (nextLanguage === language && nextMode === mode) return;
    setLanguage(nextLanguage); setMode(nextMode); setError(null); setAutoRead(false);
    // No automatic paid/quota-consuming request on opening the screen or switching tabs.
    pending.current = null;
    setResult(cache.current.get(`${nextLanguage}:${nextMode}`) ?? null);
  };
  const followUp = () => navigation.navigate("NarrationChat", { destinationId, poiId, language, ...(tripId ? { tripId } : {}), ...(session.current ? { agentSessionId: session.current } : {}), title: `Hỏi đáp · ${title}` });

  const locked = busy || Boolean(pending.current);
  const showPlayer = result?.status === "completed" && Boolean(result.answer) && result.language === language;
  const destinationName = destinationLabel(destinationId);
  const modeLabel = mode === "short" ? "Ngắn" : "Chi tiết";

  // NAR-03 (06-guide.html): `.seg` length, citation + language badges, 18/30 reading text, floating ink `.player`.
  return <AppScreen footer={showPlayer && result?.answer ? <View style={styles.playerDock}><NarrationPlayer key={`${language}:${mode}:${result.run_id}`} answer={result.answer} autoPlay={autoRead} language={language} modeLabel={modeLabel} initialRate={speechPreferences.current.rate} initialVoice={speechPreferences.current.voices[language]} onPreferencesChange={(rate, voice) => { speechPreferences.current.rate = rate; speechPreferences.current.voices[language] = voice; }} /></View> : undefined}>
    <ScreenHeader
      backLabel="Quay lại địa điểm"
      onBack={() => navigation.goBack()}
      right={<Pressable accessibilityLabel={language === "vi" ? "Chuyển sang English" : "Chuyển sang Tiếng Việt"} accessibilityRole="button" accessibilityState={{ disabled: locked }} disabled={locked} hitSlop={4} onPress={() => select(language === "vi" ? "en" : "vi", mode)} style={styles.iconHit}>
        <View style={styles.iconButton}><MaterialIcons color={tokens.color.inkSoft} name="translate" size={20} /></View>
      </Pressable>}
      subtitle={`THUYẾT MINH · ${destinationName.toUpperCase()}`}
      title={title}
      variant="centered"
    />
    <View style={styles.content} testID="narration-reader">
      <SegmentedControl disabled={locked} onChange={(next) => select(language, next)} options={[{ id: "short", label: "Ngắn" }, { id: "detailed", label: "Chi tiết" }]} value={mode} />
      <View style={styles.badges}>
        <View style={styles.citeBadge}><MaterialIcons color={tokens.color.roamBlueDeep} name="verified" size={13} /><Text style={styles.citeBadgeText}>Có trích dẫn nguồn</Text></View>
        {(["vi", "en"] as const).map((item) => <Pressable accessibilityRole="button" accessibilityState={{ selected: language === item, disabled: locked }} disabled={locked} hitSlop={8} key={item} onPress={() => select(item, mode)} style={[styles.langBadge, language === item && styles.langBadgeOn]}><Text style={[styles.langText, language === item && styles.langTextOn]}>{item === "vi" ? "Tiếng Việt" : "English"}</Text></Pressable>)}
      </View>
      {busy ? <View accessibilityLiveRegion="polite" style={styles.checking}><ActivityIndicator color={tokens.color.roamBlue} size="small" /><Text style={styles.checkingText}>{stage || "Đang chuẩn bị thuyết minh…"}</Text></View> : null}
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      {!result ? <AppButton icon={GenerateIcon} label={error ? "Thử lại thuyết minh" : "Tạo thuyết minh"} loading={busy} onPress={() => void generate()} /> : null}
      {result?.status === "completed" && result.language !== language ? <Text accessibilityRole="alert" style={styles.error}>Ngôn ngữ kết quả không khớp lựa chọn. App không tự đọc bằng ngôn ngữ khác; nội dung và nguồn vẫn hiển thị bên dưới.</Text> : null}
      {result ? <>
        {result.status !== "completed" ? <Text accessibilityRole="header" style={styles.heading}>Chưa đủ bằng chứng</Text> : null}
        <ChatContent style={styles.answer} renderText={citedText} content={formatNarrationCitations(result.answer ?? "Chưa có đủ thông tin đã kiểm chứng cho địa điểm này.", result.citations)} />
        {result.status === "completed" && result.citations.length ? <>
          <Text style={styles.sectionTitle}>Nguồn</Text>
          <NarrationSources citations={result.citations} />
        </> : null}
      </> : null}
      <AppButton icon={ForumIcon} label={`Hỏi thêm về ${title}`} variant="outline" disabled={locked} onPress={followUp} style={styles.followUp} />
    </View>
  </AppScreen>;
}

const GenerateIcon = materialIcon("auto-awesome");
const ForumIcon = materialIcon("forum");

const styles = StyleSheet.create({
  content: { alignSelf: "center", gap: 16, maxWidth: 760, paddingBottom: 24, paddingTop: 8, width: "100%" },
  iconHit: { alignItems: "center", height: tokens.size.touchTarget, justifyContent: "center", width: tokens.size.touchTarget },
  iconButton: { alignItems: "center", backgroundColor: tokens.color.card, borderColor: tokens.color.mist, borderRadius: 20, borderWidth: 1, height: 40, justifyContent: "center", width: 40, ...tokens.shadow.hairline },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  citeBadge: { alignItems: "center", backgroundColor: tokens.color.roamBlueWash, borderRadius: tokens.radius.pill, flexDirection: "row", gap: 4, minHeight: 22, paddingHorizontal: 9, paddingVertical: 3 },
  citeBadgeText: { color: tokens.color.roamBlueDeep, fontFamily: tokens.font.bold, fontSize: 11 },
  langBadge: { backgroundColor: "transparent", borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.pill, borderWidth: 1, justifyContent: "center", minHeight: 22, paddingHorizontal: 9, paddingVertical: 3 },
  langBadgeOn: { backgroundColor: tokens.color.mist, borderColor: tokens.color.mist },
  langText: { color: tokens.color.slateMuted, fontFamily: tokens.font.bold, fontSize: 11 },
  langTextOn: { color: tokens.color.slate },
  // `.checking` pill with the real run stage
  checking: { alignItems: "center", alignSelf: "flex-start", backgroundColor: tokens.color.card, borderColor: tokens.color.mistTrack, borderRadius: tokens.radius.pill, borderWidth: 1, flexDirection: "row", gap: 8, minHeight: 34, paddingHorizontal: 14 },
  checkingText: { color: tokens.color.slate, fontFamily: tokens.font.semibold, fontSize: 12.5 },
  heading: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26 },
  // `.reader`
  answer: { color: tokens.color.inkSoft, fontFamily: tokens.font.regular, fontSize: 16, lineHeight: 28 },
  sectionTitle: { color: tokens.color.inkSoft, fontFamily: tokens.font.bold, fontSize: tokens.type.title, lineHeight: 26, marginTop: 8 },
  error: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, lineHeight: 22 },
  followUp: { marginTop: 6 },
  playerDock: { paddingBottom: 10, paddingHorizontal: 16, paddingTop: 6 }
});
