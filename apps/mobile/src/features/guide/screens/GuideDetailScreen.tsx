import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useContext, useEffect, useState } from "react";
import { Linking, Pressable, Text, View } from "react-native";
import { SafeAreaInsetsContext } from "react-native-safe-area-context";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { ApiErrorKind } from "../../../api/client/errors";
import { asApiClientError } from "../../../api/client/errors";
import type { DestinationPoiSummary, GuideEntryDetail, GuideLanguage } from "../../../api/client/tourGuideApi";
import { AppScreen } from "../../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { RetryState } from "../../../components/AsyncState";
import { SkeletonBlock, SkeletonGroup } from "../../../components/Skeleton";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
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
  const topInset = useContext(SafeAreaInsetsContext)?.top ?? 0;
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

  const openQa = () => entry && navigation.navigate("NarrationChat", { destinationId, ...(poiId ? { poiId } : {}), language, title: `Hỏi đáp · ${entry.title}` });
  const openNarration = poiId && entry && state !== "demo" ? () => navigation.navigate("NarrationReader", { destinationId, poiId, language, title: entry.title }) : undefined;
  const languageSwitch = <GuideLanguageSwitch onChange={changeLanguage} testID="guide-detail-language" value={language} />;

  if (!showContent) {
    return (
      <AppScreen footer={<BottomNavigator activeTab="guide" onSelect={selectTab} />}>
        <ScreenHeader backLabel="Quay lại cẩm nang" onBack={() => navigation.goBack()} right={languageSwitch} title="Chi tiết địa điểm" variant="centered" />
        <View style={styles.container} testID="guide-detail-screen">
          {state === "loading" ? <SkeletonGroup label="Đang mở nội dung địa điểm…">
            <SkeletonBlock height={240} radius={24} />
            <SkeletonBlock height={10} width={110} />
            <SkeletonBlock height={28} width="70%" />
            <SkeletonBlock height={14} width="90%" />
            <View style={styles.skeletonBadges}>
              <SkeletonBlock height={22} radius={999} width={80} />
              <SkeletonBlock height={22} radius={999} width={110} />
            </View>
            <SkeletonBlock height={76} radius={24} />
            <SkeletonBlock height={72} radius={24} />
          </SkeletonGroup> : null}
          {errorState ? <RetryState actionLabel="Tải lại" message={errorState === "unauthorized" ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại." : "Không thể tải nội dung địa điểm lúc này."} onRetry={() => setAttempt((value) => value + 1)} title={errorState === "unauthorized" ? "Cần đăng nhập" : "Chi tiết chưa khả dụng"} /> : null}
        </View>
      </AppScreen>
    );
  }

  return (
    <AppScreen edges={["bottom"]} footer={<BottomNavigator activeTab="guide" onSelect={selectTab} />} style={styles.flush}>
      <View testID="guide-detail-screen">
        <PoiDetailContent
          catalogPoi={catalogPoi}
          category={demoCategory}
          entry={entry}
          footer={sources.length ? <>
            <Text style={styles.sourcesTitle}>Nguồn tham khảo</Text>
            <View style={styles.sources}>
              {sources.map((source, index) => <Pressable
                accessibilityLabel={`Nguồn ${index + 1}: ${hostOf(source.url)}`}
                accessibilityRole="link"
                key={source.source_id}
                onPress={() => void Linking.openURL(source.url)}
                style={styles.source}
              >
                <View style={styles.sourceIndex}><Text style={styles.sourceIndexText}>{index + 1}</Text></View>
                <View style={styles.sourceCopy}>
                  <Text numberOfLines={1} style={styles.sourceHost}>{hostOf(source.url)}</Text>
                  <Text numberOfLines={1} style={styles.sourceLicense}>{`Giấy phép: ${source.license ?? "chưa xác nhận"}`}</Text>
                </View>
                <MaterialIcons color={tokens.color.slateMuted} name="open-in-new" size={18} />
              </Pressable>)}
            </View>
          </> : null}
          heroRight={languageSwitch}
          language={language}
          onBack={() => navigation.goBack()}
          onPlay={openNarration}
          showCorpus={state !== "basic"}
          topInset={topInset}
        >
          {state === "demo" ? <View style={styles.notice}><DemoBanner actionLabel="Thử kết nối lại" onAction={() => setAttempt((value) => value + 1)} /></View> : null}
          {state === "basic" ? <View style={styles.notice}><StatusRow consequence="Đang hiển thị thông tin cơ bản" label={noDoc ? "Chưa có bài cẩm nang cho địa điểm này" : "Nội dung chi tiết chưa tải được"} variant="info" /></View> : null}
          {openNarration ? <Pressable accessibilityLabel="Thuyết minh" accessibilityRole="button" onPress={openNarration} style={({ pressed }) => [styles.narrCard, pressed && styles.pressed]} testID="guide-narrate-button">
            <View style={styles.narrIcon}><MaterialIcons color={tokens.color.white} name="volume-up" size={22} /></View>
            <View style={styles.rowCopy}>
              <Text style={styles.narrTitle}>Thuyết minh</Text>
              <Text style={styles.narrCaption}>Ngắn / Chi tiết · có giọng đọc</Text>
            </View>
            <MaterialIcons color={tokens.color.white} name="chevron-right" size={22} />
          </Pressable> : null}
          {state !== "demo" ? <Pressable accessibilityLabel="Đặt câu hỏi về địa điểm" accessibilityRole="button" onPress={openQa} style={({ pressed }) => [styles.askRow, pressed && styles.pressed]}>
            <View style={styles.askIcon}><MaterialIcons color={tokens.color.lagoonInk} name="forum" size={22} /></View>
            <View style={styles.rowCopy}>
              <Text style={styles.askTitle}>Đặt câu hỏi về địa điểm</Text>
              <Text style={styles.askCaption}>Trả lời kèm nguồn</Text>
            </View>
            <MaterialIcons color={tokens.color.slateFaint} name="chevron-right" size={22} />
          </Pressable> : null}
        </PoiDetailContent>
      </View>
    </AppScreen>
  );
}

function hostOf(url: string): string {
  const match = /^https?:\/\/([^/]+)/i.exec(url);
  return match?.[1]?.replace(/^www\./, "") ?? url;
}
