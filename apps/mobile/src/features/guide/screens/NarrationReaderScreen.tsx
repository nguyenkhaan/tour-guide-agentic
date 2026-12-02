import { useEffect, useRef, useState } from "react";
import { Image, Pressable, StyleSheet, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { NarrationRequest, NarrationResponse } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { remoteImageSource } from "../../../components/remoteImageSource";
import { asApiClientError } from "../../../api/client/errors";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { Headphones } from "lucide-react-native";
import { NarrationPlayer } from "../components/NarrationPlayer";
import { NarrationSources } from "../components/NarrationSources";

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
  const [image, setImage] = useState<{ url: string; attribution?: string | null } | null>(null);
  const session = useRef<string | null>(null);
  const pending = useRef<{ body: NarrationRequest; runId?: string } | null>(null);
  const cache = useRef(new Map<string, NarrationResponse>());
  const alive = useRef(true);
  const sending = useRef(false);

  useEffect(() => {
    alive.current = true;
    // Metadata only supplies the hero, never narrative evidence or fallback answers.
    void api.getDestinationPois(destinationId).then((catalog) => {
      const hero = catalog.items.find((poi) => poi.poi_id === poiId)?.primary_image;
      if (alive.current && hero?.image_status === "verified" && hero.image_url) {
        setImage({ url: hero.image_url, attribution: hero.attribution });
      }
    }).catch(() => undefined);
    return () => { alive.current = false; };
  }, [api, destinationId, poiId]);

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
        setError(job.result.status === "provider_unavailable" ? "Dịch vụ thuyết minh tạm thời gián đoạn hoặc đang giới hạn lượt gọi. Bạn có thể thử lại." : "Chưa tạo được nội dung hợp lệ. Bạn có thể thử lại; đây không phải kết luận kho thiếu bằng chứng.");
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

  return <AppScreen>
    <ScreenHeader title="Thuyết minh" backLabel="Quay lại địa điểm" onBack={() => navigation.goBack()} />
    <View style={styles.content} testID="narration-reader">
      {image ? <View style={styles.heroWrap}><Image accessibilityLabel={title} source={remoteImageSource(image.url)} style={styles.hero} onError={() => setImage(null)} />{result?.status === "completed" ? <View style={styles.audioBadge}><Headphones size={19} color={tokens.color.primary} /><Text style={styles.badgeText}>Thuyết minh có giọng đọc</Text></View> : null}{image.attribution ? <Text style={styles.caption}>{image.attribution}</Text> : null}</View> : null}
      <Text accessibilityRole="header" style={styles.title}>{title}</Text>
      <Text style={styles.caption}>Thuyết minh từ kho tài liệu · Có trích dẫn nguồn</Text>
      <View style={styles.row}>{(["short", "detailed"] as const).map((item) => <Pressable accessibilityRole="button" accessibilityState={{ selected: mode === item, disabled: busy || Boolean(pending.current) }} disabled={busy || Boolean(pending.current)} key={item} onPress={() => select(language, item)} style={[styles.option, mode === item && styles.selected]}><Text>{item === "short" ? "Ngắn" : "Chi tiết"}</Text></Pressable>)}</View>
      <View style={styles.row}>{(["vi", "en"] as const).map((item) => <Pressable accessibilityRole="button" accessibilityState={{ selected: language === item, disabled: busy || Boolean(pending.current) }} disabled={busy || Boolean(pending.current)} key={item} onPress={() => select(item, mode)} style={[styles.option, language === item && styles.selected]}><Text>{item === "vi" ? "Tiếng Việt" : "English"}</Text></Pressable>)}</View>
      {busy ? <Text accessibilityLiveRegion="polite" style={styles.caption}>{stage || "Đang chuẩn bị thuyết minh…"}</Text> : null}
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      {!result ? <AppButton label={error ? "Thử lại thuyết minh" : "Tạo thuyết minh"} loading={busy} onPress={() => void generate()} /> : null}
      {result?.status === "completed" && result.answer && result.language === language ? <NarrationPlayer key={`${language}:${mode}:${result.run_id}`} answer={result.answer} language={language} autoPlay={autoRead} /> : null}
      {result?.status === "completed" && result.language !== language ? <Text accessibilityRole="alert" style={styles.error}>Ngôn ngữ kết quả không khớp lựa chọn. App không tự đọc bằng ngôn ngữ khác; nội dung và nguồn vẫn hiển thị bên dưới.</Text> : null}
      {result ? <View style={styles.panel}>
        <Text accessibilityRole="header" style={styles.heading}>{result.status === "completed" ? "Nội dung thuyết minh" : "Chưa đủ bằng chứng"}</Text>
        <Text selectable style={styles.answer}>{result.answer ?? "Chưa có đủ thông tin đã kiểm chứng cho địa điểm này."}</Text>
        {result.status === "completed" ? <NarrationSources citations={result.citations} /> : null}
      </View> : null}
      <AppButton label={`Hỏi thêm về ${title}`} variant="outline" disabled={busy || Boolean(pending.current)} onPress={followUp} />
    </View>
  </AppScreen>;
}

const styles = StyleSheet.create({
  content: { padding: 20, gap: 20, width: "100%", maxWidth: 760, alignSelf: "center", paddingBottom: 36 },
  heroWrap: { position: "relative", gap: 8 }, hero: { aspectRatio: 1.75, width: "100%", borderRadius: 24 },
  audioBadge: { position: "absolute", left: 14, top: 18, flexDirection: "row", gap: 8, alignItems: "center", backgroundColor: tokens.color.greenSoft, paddingHorizontal: 14, paddingVertical: 10, borderRadius: 20, ...tokens.shadow.card },
  badgeText: { color: tokens.color.green, fontFamily: tokens.font.bold, fontSize: 12, fontWeight: "700" },
  title: { fontFamily: tokens.font.extrabold, fontSize: 26, fontWeight: "800", color: tokens.color.text, letterSpacing: -0.4 }, heading: { fontFamily: tokens.font.bold, fontSize: 20, fontWeight: "700", color: tokens.color.text },
  caption: { fontFamily: tokens.font.regular, fontSize: 13, color: tokens.color.muted, lineHeight: 20 }, row: { flexDirection: "row", gap: 12 },
  option: { flex: 1, padding: 14, borderRadius: 24, borderWidth: 1, borderColor: tokens.color.borderSubtle, backgroundColor: tokens.color.surface, alignItems: "center" },
  selected: { backgroundColor: tokens.color.greenSoft, borderColor: tokens.color.green }, panel: { padding: 20, gap: 16, borderRadius: 24, backgroundColor: tokens.color.surface, borderWidth: 1, borderColor: tokens.color.borderSubtle, ...tokens.shadow.card },
  answer: { fontFamily: tokens.font.regular, fontSize: 17, lineHeight: 28, color: tokens.color.text }, error: { fontFamily: tokens.font.medium, color: tokens.color.danger, lineHeight: 22 }
});
