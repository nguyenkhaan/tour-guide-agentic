import { useMemo, useState } from "react";
import { Text, View } from "react-native";
import { Compass } from "lucide-react-native";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { DestinationCard } from "../../components/trip/DestinationCard";
import { BottomNavigator } from "../../components/BottomNavigator";
import type { FooterTab } from "../../components/BottomNavigator";
import { BackButton, TextField } from "../../components/FormControls";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import type { components } from "../../api/generated/schema";
import { tokens } from "../../theme/tokens";
import { styles } from "./CreateTripScreen.styles";

type CatalogState = "ready" | "loading" | "empty" | "unavailable";
type DestinationSummary = components["schemas"]["DestinationSummary"];

type CreateTripScreenProps = {
  catalog?: DestinationSummary[];
  catalogState?: CatalogState;
  onContinue?: (destination: DestinationSummary) => void;
  onRetryCatalog?: () => void;
  onBack?: () => void;
  onSelectTab?: (tab: FooterTab) => void;
  activeTab?: FooterTab;
};

export function CreateTripScreen({
  catalog = [],
  catalogState = "ready",
  onContinue,
  onRetryCatalog,
  onBack,
  onSelectTab,
  activeTab = "explore"
}: CreateTripScreenProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const visibleDestinations = useMemo(() => {
    const query = searchQuery.trim().toLocaleLowerCase("vi");
    if (!query) return catalog;
    return catalog.filter((destination) =>
      [destination.name_vi, destination.name_en].some((name) => name.toLocaleLowerCase("vi").includes(query))
    );
  }, [catalog, searchQuery]);

  const selectedDestination = catalog.find((destination) => destination.destination_id === selectedId);

  const body = () => {
    if (catalogState === "loading") return <ScreenLoader label="Đang tải điểm đến…" />;
    if (catalogState === "unavailable") {
      return (
        <RetryState
          message="Không thể tải danh sách điểm đến. Nội dung bạn đã nhập sẽ được giữ lại."
          onRetry={onRetryCatalog}
          title="Điểm đến tạm thời không khả dụng"
        />
      );
    }
    if (catalogState === "empty" || !catalog.length) {
      return <EmptyState message="Chưa có điểm đến nào để bạn chọn." title="Danh sách điểm đến đang trống" />;
    }

    return (
      <>
        <TextField
          label="Điểm đến"
          onChangeText={setSearchQuery}
          placeholder="Tìm kiếm điểm đến…"
          value={searchQuery}
        />
        <View style={styles.destinationList}>
          {visibleDestinations.length ? (
            visibleDestinations.map((destination) => (
              <DestinationCard
                destination={destination}
                key={destination.destination_id}
                onPress={() => setSelectedId(destination.destination_id)}
                selected={destination.destination_id === selectedId}
              />
            ))
          ) : (
            <EmptyState message="Thử tìm theo tên khác hoặc xóa nội dung tìm kiếm." title="Không tìm thấy điểm đến" />
          )}
        </View>
      </>
    );
  };

  return (
    <AppScreen footer={<BottomNavigator activeTab={activeTab} onSelect={onSelectTab} />}>
      <View style={styles.header}>
        {onBack ? <BackButton onPress={onBack} /> : <View style={styles.headerSpacer} />}
        <Text style={styles.navTitle}>Tạo chuyến đi</Text>
        <View style={styles.headerSpacer} />
      </View>
      <View style={styles.content}>
        <View style={styles.compass}><Compass color={tokens.color.success} size={24} strokeWidth={1.8} /></View>
        <Text style={styles.title}>Bạn muốn đi đâu?</Text>
        {body()}
      </View>
      {catalogState === "ready" ? (
        <View style={styles.actionArea}>
          <Text style={styles.autosave}>Thông tin đang nhập được giữ trong phiên ứng dụng.</Text>
          <Text style={styles.autosaveDetail}>Hồ sơ được lưu sau khi gửi yêu cầu thành công.</Text>
          <AppButton
            disabled={!selectedDestination}
            label="Tiếp tục"
            onPress={() => selectedDestination && onContinue?.(selectedDestination)}
          />
        </View>
      ) : null}
    </AppScreen>
  );
}

