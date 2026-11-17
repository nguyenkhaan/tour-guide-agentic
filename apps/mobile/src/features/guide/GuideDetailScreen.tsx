import { ArrowLeft, Volume2 } from "lucide-react-native";
import { useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import type { GuideEntryDetail, GuideLanguage, NarrationResponse } from "../../api/client/tourGuideApi";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { StatusRow } from "../../components/StatusRow";
import { useAuth } from "../auth/AuthContext";
import { PoiDetailContent } from "../trip/components/PoiDetailContent";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { styles } from "./GuideDetailScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "GuideDetail">;
type DetailState = "loading" | "ready" | ApiErrorKind;
type NarrationState = "idle" | "loading" | "ready" | "unavailable" | "insufficient";

export function GuideDetailScreen({ navigation, route }: Props) {
  const { api } = useAuth();
  const [language, setLanguage] = useState<GuideLanguage>(route.params.language ?? "vi");
  const [entry, setEntry] = useState<GuideEntryDetail | null>(null);
  const [state, setState] = useState<DetailState>("loading");
  const [attempt, setAttempt] = useState(0);
  const [narrationMode, setNarrationMode] = useState<"short" | "detailed">("short");
  const [narrationState, setNarrationState] = useState<NarrationState>("idle");
  const [narration, setNarration] = useState<NarrationResponse | null>(null);

  useEffect(() => {
    let active = true;
    if (!api.getGuideEntry) {
      setState("unavailable");
      return () => { active = false; };
    }
    setState("loading");
    void api.getGuideEntry(route.params.destinationId, route.params.docId, language).then((value) => {
      if (!active) return;
      setEntry(value);
      setState("ready");
    }).catch((error) => {
      if (active) setState(asApiClientError(error).kind);
    });
    return () => { active = false; };
  }, [api, attempt, language, route.params.destinationId, route.params.docId]);

  const narrate = () => {
    if (!entry?.poi_id) {
      setNarrationState("insufficient");
      setNarration(null);
      return;
    }
    setNarrationState("loading");
    setNarration(null);
    void api.narrate({
      destination_id: route.params.destinationId,
      poi_id: entry.poi_id,
      question: language === "vi" ? `Hãy giới thiệu ${entry.title}` : `Introduce ${entry.title}`,
      language,
      mode: narrationMode
    }).then((value) => {
      setNarration(value);
      setNarrationState(value.status === "provider_unavailable" ? "unavailable" : value.status === "insufficient_evidence" ? "insufficient" : "ready");
    }).catch((error) => {
      const kind = asApiClientError(error).kind;
      setNarrationState(kind === "unavailable" ? "unavailable" : "insufficient");
    });
  };

  const selectTab = (tab: "explore" | "sessions" | "guide" | "plan" | "profile") => navigateFooterTab(navigation, tab, "guide");
  return (
    <AppScreen footer={<BottomNavigator activeTab="guide" onSelect={selectTab} />}>
      <View style={styles.container} testID="guide-detail-screen">
        <View style={styles.header}>
          <Pressable accessibilityLabel="Quay lại cẩm nang" accessibilityRole="button" onPress={() => navigation.goBack()} style={styles.back} testID="guide-detail-back"><ArrowLeft color={tokens.color.text} size={23} /></Pressable>
          <Text numberOfLines={1} style={styles.headerTitle}>{entry?.title ?? "Chi tiết địa điểm"}</Text>
          <Pressable accessibilityLabel="Đổi ngôn ngữ" accessibilityRole="button" onPress={() => { setLanguage((value) => value === "vi" ? "en" : "vi"); setNarrationState("idle"); }} style={styles.language} testID="guide-detail-language"><Text style={styles.languageText}>{language.toUpperCase()}</Text></Pressable>
        </View>
        {state === "loading" ? <ScreenLoader label="Đang mở nội dung địa điểm…" /> : null}
        {state !== "loading" && state !== "ready" ? <RetryState actionLabel="Tải lại" message={detailErrorMessage(state)} onRetry={() => setAttempt((value) => value + 1)} title={detailErrorTitle(state)} /> : null}
        {state === "ready" && !entry ? <EmptyState message="Địa điểm này chưa có nội dung chi tiết." title="Nội dung chưa khả dụng" /> : null}
        {state === "ready" && entry ? <>
          <PoiDetailContent entry={entry} language={language} />
          <View style={styles.actionSection}>
            <View><Text style={styles.actionTitle}>Nghe kể về địa điểm</Text><Text style={styles.actionHint}>AI chỉ sử dụng nội dung đã kiểm duyệt và sẽ báo rõ khi chưa đủ bằng chứng.</Text></View>
            <View style={styles.modeRow}>
              <NarrationMode active={narrationMode === "short"} label="Tóm tắt" onPress={() => setNarrationMode("short")} />
              <NarrationMode active={narrationMode === "detailed"} label="Chi tiết" onPress={() => setNarrationMode("detailed")} />
            </View>
            <Pressable accessibilityRole="button" accessibilityState={{ busy: narrationState === "loading" }} disabled={narrationState === "loading"} onPress={narrate} style={styles.mode} testID="guide-narrate-button"><Volume2 color={tokens.color.primary} size={18} /><Text style={styles.modeText}>{narrationState === "loading" ? "Đang tìm nguồn…" : "Bắt đầu thuyết minh"}</Text></Pressable>
            {narrationState === "loading" ? <Text style={styles.progress}>Đang truy xuất nội dung · tạo câu trả lời · kiểm tra trích dẫn…</Text> : null}
            {narrationState === "unavailable" ? <StatusRow label="Thuyết minh chưa khả dụng" consequence="Bạn có thể thử lại sau" /> : null}
            {narrationState === "insufficient" ? <StatusRow label="Chưa đủ bằng chứng để thuyết minh" consequence="Nội dung gốc vẫn có thể đọc bên trên" /> : null}
            {narrationState === "ready" && narration ? <View style={styles.narration}>
              {narration.answer ? <Text style={styles.narrationText}>{narration.answer}</Text> : <Text style={styles.unavailable}>Câu trả lời chưa khả dụng.</Text>}
              {narration.progress.length ? <Text style={styles.progress}>Đã hoàn tất {narration.progress.length} bước kiểm tra nguồn</Text> : null}
              {narration.citations.map((citation) => <Text key={`${citation.chunk_id}-${citation.doc_id}`} style={styles.citation}>Nguồn: {citation.doc_id} · {citation.section}</Text>)}
            </View> : null}
          </View>
          {entry.sources.length ? <View style={styles.sourceSection}><Text style={styles.actionTitle}>Nguồn tham khảo</Text>{entry.sources.map((source) => <Text key={source.source_id} style={styles.source}>{source.url}{source.license ? ` · ${source.license}` : ""}</Text>)}</View> : null}
        </> : null}
      </View>
    </AppScreen>
  );
}

function NarrationMode({ active, label, onPress }: { active: boolean; label: string; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityState={{ selected: active }} onPress={onPress} style={[styles.mode, active && styles.modeActive]}><Text style={[styles.modeText, active && styles.modeTextActive]}>{label}</Text></Pressable>;
}

function detailErrorTitle(kind: ApiErrorKind): string {
  if (kind === "unauthorized") return "Cần đăng nhập để xem địa điểm";
  if (kind === "unexpected") return "Không tìm thấy địa điểm";
  return "Chi tiết tạm thời chưa khả dụng";
}

function detailErrorMessage(kind: ApiErrorKind): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục.";
  if (kind === "conflict" || kind === "validation_error") return "Thông tin địa điểm không còn phù hợp với lựa chọn hiện tại.";
  return "Không thể tải nội dung chi tiết lúc này. Bạn có thể thử lại.";
}
