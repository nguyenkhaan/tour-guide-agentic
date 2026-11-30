import { Languages, LayoutGrid, MapPin, Search, X } from "lucide-react-native";
import { useEffect, useMemo, useState } from "react";
import { FlatList, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { DestinationPoiSummary, GuideEntrySummary, GuideLanguage, GuideListResponse } from "../../../api/client/tourGuideApi";
import type { ApiErrorKind } from "../../../api/client/errors";
import { AppScreen } from "../../../components/AppScreen";
import { AppButton } from "../../../components/AppButton";
import { BottomNavigator, type FooterTab } from "../../../components/BottomNavigator";
import { EmptyState, RetryState, ScreenLoader } from "../../../components/AsyncState";
import { DemoBanner } from "../../../components/DemoBanner";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { StatusRow } from "../../../components/StatusRow";
import { VerifiedImage } from "../../../components/VerifiedImage";
import { navigateFooterTab } from "../../../navigation/footerNavigation";
import type { RootStackParamList } from "../../../navigation/types";
import { poiCategoryMeta } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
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

type Props = NativeStackScreenProps<RootStackParamList, "GuideList">;
type DestinationFilter = "all" | (typeof GUIDE_DESTINATIONS)[number];
/** ready = guide + catalog; basic = catalog only (real data, no corpus excerpt); demo = labeled fixture. */
type GuideState = "loading" | "ready" | "basic" | "demo" | ApiErrorKind;

const destinationFilters: Array<{ id: DestinationFilter; label: string }> = [
  { id: "all", label: "Tất cả" },
  ...GUIDE_DESTINATIONS.map((id) => ({ id, label: destinationLabel(id) }))
];

export function GuideListScreen({ navigation }: Props) {
  const { api } = useAuth();
  const [language, setLanguage] = useState<GuideLanguage>("vi");
  const [items, setItems] = useState<GuideCardItem[]>([]);
  const [query, setQuery] = useState("");
  const [destination, setDestination] = useState<DestinationFilter>("all");
  const [category, setCategory] = useState("all");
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

  const listHeader = (
    <>
      <ScreenHeader right={<GuideLanguageSwitch onChange={setLanguage} testID="guide-language-toggle" value={language} />} subtitle="Địa điểm đã kiểm duyệt ở Đà Lạt và Nha Trang" title="Cẩm nang" />
      <View style={styles.container} testID="guide-list-screen">
        <AppButton label="Hỏi đáp địa điểm" variant="soft" onPress={() => navigation.navigate("NarrationChat", { language, ...(destination === "all" ? {} : { destinationId: destination }) })} />
        <View style={styles.search}>
          <Search color={tokens.color.muted} size={20} />
          <TextInput accessibilityLabel="Tìm địa điểm" onChangeText={setQuery} placeholder="Tìm địa điểm, món ăn, trải nghiệm…" placeholderTextColor={tokens.color.muted} style={styles.searchInput} value={query} />
          {query ? <Pressable accessibilityLabel="Xoá từ khoá" accessibilityRole="button" hitSlop={12} onPress={() => setQuery("")}><X color={tokens.color.muted} size={18} /></Pressable> : null}
        </View>
        <ScrollView contentContainerStyle={styles.chipRow} horizontal showsHorizontalScrollIndicator={false}>
          {destinationFilters.map((item) => <Chip Icon={item.id === "all" ? LayoutGrid : MapPin} active={destination === item.id} key={item.id} label={item.label} onPress={() => setDestination(item.id)} />)}
        </ScrollView>
        {showList ? <ScrollView contentContainerStyle={styles.chipRow} horizontal showsHorizontalScrollIndicator={false}>
          {categories.map((item) => {
            const meta = poiCategoryMeta(item);
            return <Chip Icon={item === "all" ? LayoutGrid : meta.Icon} active={category === item} key={item} label={item === "all" ? "Mọi loại" : meta.label} onPress={() => setCategory(item)} />;
          })}
        </ScrollView> : null}

        {state === "demo" ? <DemoBanner actionLabel="Thử kết nối lại" onAction={retry} /> : null}
        {state === "basic" ? <StatusRow consequence="Đang hiển thị thông tin cơ bản" label="Nội dung chi tiết chưa tải được" variant="info" /> : null}
        {partial ? <><StatusRow consequence="Phần còn lại vẫn hiển thị" label="Một phần nội dung chưa tải được" /><AppButton label="Tải lại nội dung" onPress={retry} variant="outline" /></> : null}
        {state === "loading" ? <ScreenLoader label="Đang tải cẩm nang…" /> : null}
        {errorState ? <RetryState actionLabel="Tải lại" message={errorState === "unauthorized" ? "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại." : "Không thể tải cẩm nang lúc này."} onRetry={retry} title={errorState === "unauthorized" ? "Cần đăng nhập" : "Cẩm nang chưa khả dụng"} /> : null}

        {showList ? <>
          <Text style={styles.resultCount}>{filteredItems.length} địa điểm</Text>
          {!filteredItems.length ? <EmptyState Icon={Search} actionLabel="Xoá bộ lọc" message="Thử từ khoá khác hoặc bỏ bớt bộ lọc." onRetry={() => { setQuery(""); setCategory("all"); setDestination("all"); }} title="Không có địa điểm phù hợp" /> : null}
        </> : null}
      </View>
    </>
  );

  // Virtualized: only cards near the viewport are mounted, so images load as the user scrolls.
  return (
    <AppScreen footer={<BottomNavigator activeTab="guide" onSelect={selectTab} />} scroll={false}>
      <FlatList
        ItemSeparatorComponent={Separator}
        ListHeaderComponent={listHeader}
        contentContainerStyle={styles.listContent}
        data={showList ? filteredItems : []}
        initialNumToRender={8}
        keyExtractor={(item) => item.key}
        keyboardShouldPersistTaps="handled"
        maxToRenderPerBatch={8}
        renderItem={({ item }) => <GuideCard item={item} onPress={() => navigation.navigate("GuideDetail", { destinationId: item.destinationId, docId: item.docId, language })} />}
        testID="guide-flat-list"
        windowSize={7}
      />
    </AppScreen>
  );
}

function Separator() {
  return <View style={styles.separator} />;
}

function Chip({ Icon, active, label, onPress }: { Icon: typeof MapPin; active: boolean; label: string; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityState={{ selected: active }} onPress={onPress} style={[styles.chip, active && styles.chipActive]}>
    <Icon color={active ? tokens.color.white : tokens.color.primary} size={15} />
    <Text style={[styles.chipText, active && styles.chipTextActive]}>{label}</Text>
  </Pressable>;
}

function GuideCard({ item, onPress }: { item: GuideCardItem; onPress: () => void }) {
  const meta = poiCategoryMeta(item.category);
  return <Pressable accessibilityLabel={`${item.title}, ${meta.label}, ${destinationLabel(item.destinationId)}`} accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.card, pressed && styles.pressed]} testID={`guide-card-${item.docId}`}>
    <View style={styles.thumb}><VerifiedImage aspectRatio={1} category={item.category} compact fallbackLabel={item.title} image={item.image} testID={`guide-image-${item.docId}`} /></View>
    <View style={styles.cardCopy}>
      <Text numberOfLines={2} style={styles.cardTitle}>{item.title}</Text>
      <View style={styles.metaRow}>
        <meta.Icon color={tokens.color.primary} size={14} /><Text numberOfLines={1} style={styles.metaStrong}>{meta.label}</Text>
        <MapPin color={tokens.color.muted} size={14} /><Text numberOfLines={1} style={styles.meta}>{destinationLabel(item.destinationId)}</Text>
      </View>
      {item.excerpt ? <Text numberOfLines={2} style={styles.excerpt}>{item.excerpt}</Text> : null}
      <View style={styles.metaRow}><Languages color={tokens.color.muted} size={14} /><Text style={styles.meta}>{item.languages.map((value) => value.toUpperCase()).join(" · ")}</Text></View>
    </View>
  </Pressable>;
}
