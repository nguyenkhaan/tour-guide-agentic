import { BookOpenText, ExternalLink, ScrollText } from "lucide-react-native";
import { useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { ApiErrorKind } from "../../../api/client/errors";
import { asApiClientError } from "../../../api/client/errors";
import type { DestinationPoiSummary, GuideEntryDetail, GuideLanguage } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { RetryState, ScreenLoader } from "../../../components/AsyncState";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StatusRow } from "../../../components/StatusRow";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { tokens } from "../../../theme/tokens";
import { useAuth } from "../../auth/AuthContext";
import { PoiDetailContent } from "../../trip/components/PoiDetailContent";
import { GuideLanguageSwitch } from "../components/GuideLanguageSwitch";
import { demoGuideDetail } from "../guide.demo";
import { canFallBack, entryFromCatalogPoi, NO_GUIDE_DOC, resolveGuideDocId, findCatalogPoiForDoc, guideErrorKind, loadDestinationCatalog, missingGuideApi } from "../guideCatalog";
import { styles } from "./GuideDetailScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "GuideDetail">;
type DetailState = "loading" | "ready" | "basic" | "demo" | ApiErrorKind;

export function GuideDetailScreen({ navigation, route }: Props) {
  const { api } = useAuth();
  const { destinationId, docId } = route.params;
  const [language, setLanguage] = useState<GuideLanguage>(route.params.language ?? "vi");
  const [entry, setEntry] = useState<GuideEntryDetail | null>(null);
  const [catalogPoi, setCatalogPoi] = useState<DestinationPoiSummary | null>(null);
  const [demoCategory, setDemoCategory] = useState<string | null>(null);
  const [noDoc, setNoDoc] = useState(false);
  const [state, setState] = useState<DetailState>("loading");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setState("loading");
    const getEntry = api.getGuideEntry;
    const guide = getEntry ? resolveGuideDocId(api, destinationId, docId, language).then((id) => getEntry(destinationId, id, language)) : missingGuideApi();
    const catalog = loadDestinationCatalog(api, destinationId);
    void Promise.allSettled([guide, catalog]).then(([guideResult, catalogResult]) => {
      if (!active) return;
      const catalogItems = catalogResult.status === "fulfilled" ? catalogResult.value : [];
      if (guideResult.status === "fulfilled") {
        const poi = guideResult.value.poi_id ? catalogItems.find((item) => item.poi_id === guideResult.value.poi_id) ?? null : findCatalogPoiForDoc(catalogItems, destinationId, docId);
        setEntry(guideResult.value);
        setCatalogPoi(poi);
        setState("ready");
        return;
      }
      const kind = guideErrorKind(guideResult.reason);
      if (kind === "unauthorized") { setState(kind); return; }
      const poi = findCatalogPoiForDoc(catalogItems, destinationId, docId);
      if (poi) { setEntry(entryFromCatalogPoi(poi, language)); setCatalogPoi(poi); setNoDoc(asApiClientError(guideResult.reason).message === NO_GUIDE_DOC); setState("basic"); return; }
      const demo = demoGuideDetail(docId, language);
      if (demo && canFallBack(kind)) { setEntry(demo.entry); setDemoCategory(demo.category); setState("demo"); return; }
      setState(kind);
    });
    return () => { active = false; };
  }, [api, attempt, destinationId, docId, language]);

  const changeLanguage = (next: GuideLanguage) => setLanguage(next);
  const poiId = entry?.poi_id ?? catalogPoi?.poi_id ?? null;

  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "guide");
  const showContent = (state === "ready" || state === "basic" || state === "demo") && entry;
  const errorState = !showContent && state !== "loading" ? state : null;
  const sources = entry?.sources ?? [];

  return (
    <AppScreen footer={<BottomNavigator activeTab="guide" onSelect={selectTab} />}>
      <ScreenHeader backLabel="Quay lại cẩm nang" onBack={() => navigation.goBack()} right={<GuideLanguageSwitch onChange={changeLanguage} testID="guide-detail-language" value={language} />} title={entry?.title ?? "Chi tiết địa điểm"} />
      <View style={styles.container} testID="guide-detail-screen">
        {state === "loading" ? <ScreenLoader label="Đang mở nội dung địa điểm…" /> : null}
        {errorState ? <RetryState actionLabel="Tải lại" message={errorState === "unauthorized" ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại." : "Không thể tải nội dung địa điểm lúc này."} onRetry={() => setAttempt((value) => value + 1)} title={errorState === "unauthorized" ? "Cần đăng nhập" : "Chi tiết chưa khả dụng"} /> : null}
        {state === "demo" ? <DemoBanner actionLabel="Thử kết nối lại" onAction={() => setAttempt((value) => value + 1)} /> : null}
        {state === "basic" ? <StatusRow consequence="Đang hiển thị thông tin cơ bản" label={noDoc ? "Chưa có bài cẩm nang cho địa điểm này" : "Nội dung chi tiết chưa tải được"} variant="info" /> : null}

        {showContent ? <>
          <PoiDetailContent catalogPoi={catalogPoi} category={demoCategory} entry={entry} language={language} showCorpus={state !== "basic"} />

          {state !== "demo" ? <AppButton label="Đặt câu hỏi về địa điểm này" variant="outline" onPress={() => navigation.navigate("NarrationChat", { destinationId, ...(poiId ? { poiId } : {}), language, title: `Hỏi đáp · ${entry.title}` })} /> : null}
          {state !== "demo" ? <AppButton icon={BookOpenText} label="Giới thiệu nhanh với trợ lý" testID="guide-narrate-button" variant="soft" onPress={() => navigation.navigate("NarrationChat", { destinationId, ...(poiId ? { poiId } : {}), language, initialQuestion: language === "vi" ? `Giới thiệu ${entry.title}` : `Introduce ${entry.title}` })} /> : null}
          {sources.length ? <View style={styles.panel}>
            <SectionHeader Icon={ScrollText} title="Nguồn tham khảo" />
            {sources.map((source) => <Pressable accessibilityRole="link" key={source.source_id} onPress={() => void Linking.openURL(source.url)} style={styles.source}>
              <ExternalLink color={tokens.color.primary} size={16} />
              <View style={styles.sourceCopy}>
                <Text numberOfLines={1} style={styles.sourceUrl}>{hostOf(source.url)}</Text>
                <Text style={styles.sourceMeta}>{source.license ?? "Chưa xác nhận giấy phép"}{source.retrieved_at ? ` · ${source.retrieved_at}` : ""}</Text>
              </View>
            </Pressable>)}
          </View> : null}
        </> : null}
      </View>
    </AppScreen>
  );
}

function hostOf(url: string): string {
  const match = /^https?:\/\/([^/]+)/i.exec(url);
  return match?.[1]?.replace(/^www\./, "") ?? url;
}
