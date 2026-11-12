import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { EmptyState } from "../../components/AsyncState";
import { BackButton } from "../../components/FormControls";
import type { RootStackParamList } from "../../navigation/types";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./ItineraryResultScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "ItineraryResult">;

/** Temporary raw view of the planner response; the detailed itinerary screen comes later. */
export function ItineraryResultScreen({ navigation }: Props) {
  const { draft } = useTripDraft();
  const result = draft.itinerary;

  return (
    <AppScreen>
      <View style={styles.header}><BackButton onPress={() => navigation.navigate("TripProfileSummary")} /><Text style={styles.navTitle}>Lịch trình</Text><View style={styles.headerSpacer} /></View>
      <View style={styles.content}>
        <Text style={styles.title}>Lịch trình (bản thô)</Text>
        {result ? (
          <>
            <Text style={styles.summary}>Kiểm tra: {result.validation_status} · {result.planner_rounds} vòng lập kế hoạch</Text>
            <View style={styles.codeBox}>
              <Text selectable style={styles.code}>{JSON.stringify(result, null, 2)}</Text>
            </View>
          </>
        ) : (
          <EmptyState message="Chưa có lịch trình nào được tạo cho chuyến đi này." title="Chưa có lịch trình" />
        )}
        <View style={styles.action}>
          <AppButton label="Quay lại hồ sơ" onPress={() => navigation.navigate("TripProfileSummary")} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}
