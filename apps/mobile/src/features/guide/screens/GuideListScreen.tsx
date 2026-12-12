import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useEffect, useMemo, useState } from "react";
import { FlatList, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { DestinationPoiSummary, GuideEntrySummary, GuideLanguage, GuideListResponse } from "../../../api/client/tourGuideApi";
import type { ApiErrorKind } from "../../../api/client/errors";
import { AppScreen } from "../../../components/AppScreen";
import { AppButton } from "../../../components/AppButton";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { EmptyState, RetryState } from "../../../components/AsyncState";
import { ChoiceChip } from "../../../components/FormControls";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { materialIcon, poiCategoryMeta } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { useUiLanguage } from "../../../config/uiLanguage";
import { useAuth } from "../../auth/AuthContext";
import { GuideLanguageSwitch } from "../components/GuideLanguageSwitch";
import { DEMO_GUIDE_CARDS } from "../guide.demo";
import {
  canFallBack,
  cardFromCatalogPoi,
  cardFromGuideEntry,
  destinationLabel,
  GUIDE_DESTINATIONS,
  guideErrorKind,
  loadDestinationCatalog,
  missingGuideApi,
  normalizeSearch,
  rememberGuidePoi,
  type GuideCardItem
} from "../guideCatalog";
import { styles } from "./GuideListScreen.styles";
import { SkeletonGrid } from "../../../components/Skeleton";

type Props = NativeStackScreenProps<RootStackParamList, "GuideList">;
const SearchIcon = materialIcon("search");
type DestinationFilter = "all" | (typeof GUIDE_DESTINATIONS)[number];
/** ready = guide + catalog; basic = catalog only (real data, no corpus excerpt); demo = labeled fixture. */
type GuideState = "loading" | "ready" | "basic" | "demo" | ApiErrorKind;

const destinationFilters: Array<{ id: DestinationFilter; label: string }> = [
  { id: "all", label: "Tất cả" },
  ...GUIDE_DESTINATIONS.map((id) => ({ id, label: destinationLabel(id) }))
];

export function GuideListScreen({ navigation }: Props) {
  const { api } = useAuth();
  const { language: uiLanguage } = useUiLanguage();
  const en = uiLanguage === "en";
  const [language, setLanguage] = useState<GuideLanguage>("vi");
  const [items, setItems] = useState<GuideCardItem[]>([]);
  const [query, setQuery] = useState("");
  const [destination, setDestination] = useState<DestinationFilter>("all");
  const [category, setCategory] = useState("all");
  const [showCategories, setShowCategories] = useState(false);
  const [state, setState] = useState<GuideState>("loading");
  const [partial, setPartial] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setState("loading");
    setPartial(false);
    const guideRequests = GUIDE_DESTINATIONS.map((id) => api.listGuideEntries ? api.listGuideEntries(id, { language, kind: "poi", limit: 50 }) : missingGuideApi());
    const catalogRequests = GUIDE_DESTINATIONS.map((id) => loadDestinationCatalog(api, id));
    void Promise.all([Promise.allSettled(guideRequests), Promise.allSettled(catalogRequests)]).then(([guides, catalogs]) => {
      if (!active) return;
      const catalog: DestinationPoiSummary[] = catalogs.flatMap((result) => result.status === "fulfilled" ? result.value : []);
      const byPoi = new Map(catalog.map((poi) => [poi.poi_id, poi]));
      const entries: GuideEntrySummary[] = guides.flatMap((result) => result.status === "fulfilled" ? (result.value as GuideListResponse).items : []);
      const guideFailures = guides.filter((result) => result.status === "rejected");
      const catalogFailures = catalogs.filter((result) => result.status === "rejected");

      if (entries.length) {
        entries.forEach((entry) => rememberGuidePoi(entry.destination_id, entry.doc_id, entry.poi_id));
        const covered = new Set(entries.map((entry) => entry.poi_id));
        setItems([
          ...entries.map((entry) => cardFromGuideEntry(entry, entry.poi_id ? byPoi.get(entry.poi_id) ?? null : null)),
          ...catalog.filter((poi) => !covered.has(poi.poi_id)).map((poi) => cardFromCatalogPoi(poi, language))
        ]);
        setPartial(guideFailures.length > 0 || catalogFailures.length > 0);
        setState("ready");
        return;
      }
      const firstError = guideFailures[0];
      const kind = firstError && firstError.status === "rejected" ? guideErrorKind(firstError.reason) : "unavailable";
      if (kind === "unauthorized") { setState(kind); return; }
      if (catalog.length) {
        setItems(catalog.map((poi) => cardFromCatalogPoi(poi, language)));
        setPartial(catalogFailures.length > 0);
        setState("basic");
        return;
      }
      if (canFallBack(kind)) { setItems(DEMO_GUIDE_CARDS); setState("demo"); return; }
      setState(kind);
    });
    return () => { active = false; };
  }, [api, attempt, language]);

  const categories = useMemo(() => ["all", ...Array.from(new Set(items.map((item) => item.category).filter((value): value is string => Boolean(value))))], [items]);
  const filteredItems = useMemo(() => {
    const normalizedQuery = normalizeSearch(query.trim());
    return items.filter((item) => (destination === "all" || item.destinationId === destination)
      && (category === "all" || item.category === category)
      && (!normalizedQuery || item.searchText.includes(normalizedQuery)));
  }, [category, destination, items, query]);

  const retry = () => setAttempt((value) => value + 1);
  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "guide");
  const showList = state === "ready" || state === "basic" || state === "demo";
  const errorState = !showList && state !== "loading" ? state : null;

  const filtered = destination !== "all" || category !== "all" || Boolean(query.trim());
  const openQa = () => navigation.navigate("NarrationChat", { language, ...(destination === "all" ? {} : { destinationId: destination }) });

  const listHeader = (
    <>
      <ScreenHeader
        onBack={navigation.canGoBack?.() ? () => navigation.goBack() : undefined}
        right={<GuideLanguageSwitch onChange={setLanguage} testID="guide-language-toggle" value={language} />}
        subtitle={en ? "Reviewed places in Đà Lạt and Nha Trang" : "Địa điểm đã kiểm duyệt ở Đà Lạt và Nha Trang"}
        title={en ? "Guide" : "Cẩm nang"}
        variant="large"
      />
      <View style={styles.container} testID="guide-list-screen">
        {/* `.search` pill: icon, input, clear, `tune` toggles the category filter */}
        <View style={styles.search}>
          <MaterialIcons color={tokens.color.slateMuted} name="search" size={22} />
          <TextInput accessibilityLabel={en ? "Search places" : "Tìm địa điểm"} onChangeText={setQuery} placeholder={en ? "Search places, food, experiences…" : "Tìm địa điểm, món ăn, trải nghiệm…"} placeholderTextColor={tokens.color.slateMuted} style={styles.searchInput} value={query} />
          {query ? <Pressable accessibilityLabel={en ? "Clear search" : "Xoá từ khoá"} accessibilityRole="button" hitSlop={12} onPress={() => setQuery("")} style={styles.searchClear}><MaterialIcons color={tokens.color.slateMuted} name="close" size={18} /></Pressable> : null}
          {showList ? <Pressable accessibilityLabel={en ? "Filter by category" : "Lọc theo loại"} accessibilityRole="button" accessibilityState={{ expanded: showCategories }} onPress={() => setShowCategories((value) => !value)} style={[styles.searchTune, showCategories && styles.searchTuneOn]}>
            <MaterialIcons color={showCategories ? tokens.color.white : tokens.color.roamBlue} name="tune" size={18} />
          </Pressable> : null}
        </View>
        <ScrollView contentContainerStyle={styles.chipRow} horizontal showsHorizontalScrollIndicator={false} style={styles.chipScroll}>
          {destinationFilters.map((item) => <ChoiceChip key={item.id} label={en && item.id === "all" ? "All" : item.label} onPress={() => setDestination(item.id)} selected={destination === item.id} />)}
          {showList ? <ChoiceChip Icon={category === "all" ? materialIcon("category") : poiCategoryMeta(category).Icon} label={category === "all" ? (en ? "All categories" : "Mọi loại") : poiCategoryMeta(category).label} onPress={() => setShowCategories((value) => !value)} selected={category !== "all" || showCategories} /> : null}
        </ScrollView>
        {showList && showCategories ? <ScrollView contentContainerStyle={styles.chipRow} horizontal showsHorizontalScrollIndicator={false} style={styles.chipScroll}>
          {categories.map((item) => <ChoiceChip Icon={item === "all" ? undefined : poiCategoryMeta(item).Icon} key={item} label={item === "all" ? (en ? "All categories" : "Mọi loại") : poiCategoryMeta(item).label} onPress={() => { setCategory(item); setShowCategories(false); }} selected={category === item} />)}
        </ScrollView> : null}

        {/* `.ask-card` gradient CTA */}
        <Pressable accessibilityLabel={en ? "Ask about places" : "Hỏi đáp địa điểm"} accessibilityRole="button" onPress={openQa} style={({ pressed }) => [styles.askCard, pressed && styles.pressed]}>
          <View style={styles.askIcon}><MaterialIcons color={tokens.color.white} name="auto-awesome" size={22} /></View>
          <View style={styles.askCopy}>
            <Text style={styles.askTitle}>{en ? "Ask about places" : "Hỏi đáp địa điểm"}</Text>
            <Text style={styles.askCaption}>{en ? "Answers with cited sources" : "Câu trả lời có trích dẫn nguồn"}</Text>
          </View>
          <MaterialIcons color={tokens.color.white} name="arrow-forward" size={22} />
        </Pressable>

        {state === "demo" ? <DemoBanner actionLabel="Thử kết nối lại" onAction={retry} /> : null}
        {state === "basic" ? <StatusRow consequence="Đang hiển thị thông tin cơ bản" label="Nội dung chi tiết chưa tải được" variant="info" /> : null}
        {partial ? <><StatusRow consequence="Phần còn lại vẫn hiển thị" label="Một phần nội dung chưa tải được" /><AppButton label="Tải lại nội dung" onPress={retry} variant="outline" /></> : null}
        {state === "loading" ? <View style={styles.skeleton}><SkeletonGrid count={4} label={en ? "Loading guide…" : "Đang tải cẩm nang…"} /></View> : null}
        {errorState ? <RetryState actionLabel="Tải lại" message={errorState === "unauthorized" ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại." : "Không thể tải cẩm nang lúc này."} onRetry={retry} title={errorState === "unauthorized" ? "Cần đăng nhập" : "Cẩm nang chưa khả dụng"} /> : null}

        {showList ? <>
          <View style={styles.sec}><Text style={styles.secTitle}>{en ? (filtered ? "Results" : "Highlights") : (filtered ? "Kết quả" : "Nổi bật")}</Text><Text style={styles.secMeta}>{filteredItems.length} {en ? "places" : "địa điểm"}</Text></View>
          {!filteredItems.length ? <EmptyState Icon={SearchIcon} actionLabel="Xoá bộ lọc" message="Thử từ khoá khác hoặc bỏ bớt bộ lọc." onRetry={() => { setQuery(""); setCategory("all"); setDestination("all"); }} title="Không có địa điểm phù hợp" /> : null}
        </> : null}
      </View>
    </>
  );

  // Virtualized two-column photo grid: only cards near the viewport are mounted.
  return (
    <AppScreen footer={<BottomNavigator activeTab="guide" onSelect={selectTab} />} scroll={false}>
      <FlatList
        ListHeaderComponent={listHeader}
        columnWrapperStyle={styles.gridRow}
        contentContainerStyle={styles.listContent}
        data={showList ? filteredItems : []}
        initialNumToRender={8}
        keyExtractor={(item) => item.key}
        keyboardShouldPersistTaps="handled"
        maxToRenderPerBatch={8}
        numColumns={2}
        renderItem={({ item }) => <GuideCard item={item} onPress={() => navigation.navigate("GuideDetail", { destinationId: item.destinationId, docId: item.docId, language })} />}
        testID="guide-flat-list"
        windowSize={7}
      />
    </AppScreen>
  );
}

function GuideCard({ item, onPress }: { item: GuideCardItem; onPress: () => void }) {
  const meta = poiCategoryMeta(item.category);
  return <Pressable accessibilityLabel={`${item.title}, ${meta.label}, ${destinationLabel(item.destinationId)}`} accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.card, pressed && styles.pressed]} testID={`guide-card-${item.docId}`}>
    <VerifiedImage category={item.category} compact fallbackLabel={item.title} fill image={item.image} testID={`guide-image-${item.docId}`} />
    <View importantForAccessibility="no-hide-descendants" pointerEvents="none" style={styles.mark}><MaterialIcons color={tokens.color.inkSoft} name="bookmark-border" size={18} /></View>
    <View style={styles.plabel}>
      <Text numberOfLines={1} style={styles.cardTitle}>{item.title}</Text>
      <View style={styles.metaRow}><MaterialIcons color={tokens.color.slateMuted} name="location-on" size={14} /><Text numberOfLines={1} style={styles.meta}>{destinationLabel(item.destinationId)}</Text></View>
    </View>
  </Pressable>;
}
