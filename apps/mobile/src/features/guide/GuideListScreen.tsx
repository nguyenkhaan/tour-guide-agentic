import { Search, SlidersHorizontal } from "lucide-react-native";
import { useEffect, useMemo, useState } from "react";
import { Pressable, ScrollView, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { asApiClientError, type ApiErrorKind } from "../../api/client/errors";
import type { GuideEntrySummary, GuideLanguage, GuideListResponse } from "../../api/client/tourGuideApi";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../components/BottomNavigator";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { StatusRow } from "../../components/StatusRow";
import { VerifiedImage } from "../../components/VerifiedImage";
import { useAuth } from "../auth/AuthContext";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { styles } from "./GuideListScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "GuideList">;
type DestinationFilter = "all" | "da-lat" | "nha-trang";
type GuideState = "loading" | "ready" | ApiErrorKind;

const destinations: Array<{ id: DestinationFilter; label: string }> = [
  { id: "all", label: "Tất cả" },
  { id: "da-lat", label: "Đà Lạt" },
  { id: "nha-trang", label: "Nha Trang" }
];

const destinationLabels: Record<string, string> = { "da-lat": "Đà Lạt", "nha-trang": "Nha Trang" };

function normalize(value: string): string {
  return value.toLocaleLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");
}

export function GuideListScreen({ navigation }: Props) {
  const { api } = useAuth();
  const [language, setLanguage] = useState<GuideLanguage>("vi");
  const [items, setItems] = useState<GuideEntrySummary[]>([]);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<DestinationFilter>("all");
  const [category, setCategory] = useState("all");
  const [state, setState] = useState<GuideState>("loading");
  const [partial, setPartial] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    if (!api.listGuideEntries) {
      setState("unavailable");
      return () => { active = false; };
    }
    setState("loading");
    setPartial(false);
    void Promise.allSettled([
      api.listGuideEntries("da-lat", { language, kind: "poi", limit: 100 }),
      api.listGuideEntries("nha-trang", { language, kind: "poi", limit: 100 })
    ]).then((results) => {
      if (!active) return;
      const successful = results.filter((result): result is PromiseFulfilledResult<GuideListResponse> => result.status === "fulfilled");
      if (!successful.length) {
        const error = results.find((result): result is PromiseRejectedResult => result.status === "rejected");
        setState(asApiClientError(error?.reason).kind);
        return;
      }
      setItems(successful.flatMap((result) => result.value.items));
      setPartial(successful.length < results.length);
      setState("ready");
    });
    return () => { active = false; };
  }, [api, attempt, language]);

  const categories = useMemo(() => {
    const values = Array.from(new Set(items.map((item) => item.category).filter((value): value is string => Boolean(value))));
    return ["all", ...values.slice(0, 5)];
  }, [items]);

  const filteredItems = useMemo(() => {
    const normalizedQuery = normalize(query.trim());
    return items.filter((item) => {
      const matchesDestination = filter === "all" || item.destination_id === filter;
      const matchesCategory = category === "all" || item.category === category;
      const searchable = normalize(`${item.title} ${item.excerpt} ${(item.tags ?? []).join(" ")}`);
      return matchesDestination && matchesCategory && (!normalizedQuery || searchable.includes(normalizedQuery));
    });
  }, [category, filter, items, query]);

  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "guide");
  const errorState = state !== "loading" && state !== "ready" ? state : null;

  return (
    <AppScreen footer={<BottomNavigator activeTab="guide" onSelect={selectTab} />}>
      <View style={styles.container} testID="guide-list-screen">
        <View style={styles.header}>
          <View style={styles.languageRow}>
            <Text style={styles.eyebrow}>Tourguide · 2 thành phố</Text>
            <Pressable accessibilityRole="button" accessibilityLabel="Đổi ngôn ngữ" onPress={() => setLanguage((value) => value === "vi" ? "en" : "vi")} style={styles.languageToggle} testID="guide-language-toggle">
              <Text style={styles.languageText}>{language.toUpperCase()}  ↔</Text>
            </Pressable>
          </View>
          <Text style={styles.title}>Cẩm nang địa điểm</Text>
          <Text style={styles.subtitle}>Nguồn đã được kiểm duyệt để bạn khám phá Đà Lạt và Nha Trang tự tin hơn.</Text>
        </View>
        <View style={styles.search}>
          <Search color={tokens.color.muted} size={20} />
          <TextInput accessibilityLabel="Tìm địa điểm" onChangeText={setQuery} placeholder="Tìm quán, điểm đến, trải nghiệm…" placeholderTextColor={tokens.color.muted} style={styles.searchInput} value={query} />
          <SlidersHorizontal color={tokens.color.primary} size={18} />
        </View>
        <ScrollView horizontal contentContainerStyle={styles.filterRow} showsHorizontalScrollIndicator={false} style={styles.filterScroll}>
          {destinations.map((item) => <FilterChip active={filter === item.id} key={item.id} label={item.label} onPress={() => setFilter(item.id)} />)}
        </ScrollView>
        {state === "loading" ? <ScreenLoader label="Đang tải cẩm nang…" /> : null}
        {errorState ? <RetryState actionLabel="Tải lại" message={errorMessage(errorState)} onRetry={() => setAttempt((value) => value + 1)} title={errorTitle(errorState)} /> : null}
        {state === "ready" ? <>
          <ScrollView horizontal contentContainerStyle={styles.filterRow} showsHorizontalScrollIndicator={false} style={styles.filterScroll}>
            {categories.map((item) => <FilterChip active={category === item} key={item} label={item === "all" ? "Tất cả chủ đề" : item} onPress={() => setCategory(item)} />)}
          </ScrollView>
          {partial ? <StatusRow label="Một số địa điểm chưa khả dụng" consequence="Dữ liệu còn lại vẫn hiển thị" /> : null}
          <View style={styles.listHeader}><Text style={styles.resultCount}>{filteredItems.length} địa điểm</Text><Text style={styles.resultCount}>{language === "vi" ? "Tiếng Việt" : "English"}</Text></View>
          {!filteredItems.length ? <EmptyState message="Thử đổi từ khóa hoặc bộ lọc để xem thêm địa điểm." title="Chưa có địa điểm phù hợp" /> : null}
          {filteredItems.map((item) => <GuideCard item={item} key={`${item.destination_id}-${item.doc_id}`} onPress={() => navigation.navigate("GuideDetail", { destinationId: item.destination_id, docId: item.doc_id, language })} />)}
        </> : null}
      </View>
    </AppScreen>
  );
}

function FilterChip({ active, label, onPress }: { active: boolean; label: string; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityState={{ selected: active }} onPress={onPress} style={[styles.filter, active && styles.filterActive]}><Text style={[styles.filterText, active && styles.filterTextActive]}>{label}</Text></Pressable>;
}

function GuideCard({ item, onPress }: { item: GuideEntrySummary; onPress: () => void }) {
  return <Pressable accessibilityRole="button" onPress={onPress} style={styles.card} testID={`guide-card-${item.doc_id}`}>
    <View style={styles.cardImage}><VerifiedImage aspectRatio={1} fallbackLabel={item.title} image={item.primary_image} testID={`guide-image-${item.doc_id}`} /></View>
    <View style={styles.cardContent}>
      <Text style={styles.destination}>{destinationLabels[item.destination_id] ?? item.destination_id}</Text>
      <Text numberOfLines={2} style={styles.cardTitle}>{item.title}</Text>
      {item.category ? <Text numberOfLines={1} style={styles.category}>{item.category}</Text> : null}
      <Text numberOfLines={2} style={styles.excerpt}>{item.excerpt}</Text>
      <Text numberOfLines={1} style={styles.source}>{item.source.license ? `Nguồn đã duyệt · ${item.source.license}` : "Nguồn đã duyệt"}</Text>
    </View>
  </Pressable>;
}

function errorTitle(kind: ApiErrorKind): string {
  if (kind === "unauthorized") return "Cần đăng nhập để xem cẩm nang";
  if (kind === "validation_error" || kind === "conflict") return "Bộ lọc chưa hợp lệ";
  return "Cẩm nang tạm thời chưa khả dụng";
}

function errorMessage(kind: ApiErrorKind): string {
  if (kind === "unauthorized") return "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại để tiếp tục.";
  if (kind === "validation_error" || kind === "conflict") return "Hãy thử lại với bộ lọc mặc định.";
  return "Không thể tải dữ liệu địa điểm lúc này. Bạn có thể thử lại sau.";
}
