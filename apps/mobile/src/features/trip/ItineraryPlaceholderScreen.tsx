import { CheckCircle2 } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { styles } from "./ItineraryPlaceholderScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "Itinerary">;

export function ItineraryPlaceholderScreen({ navigation }: Props) {
  return <AppScreen scroll={false}><View style={styles.content}><CheckCircle2 color={tokens.color.success} size={48} /><Text style={styles.title}>Sẵn sàng tạo lịch trình</Text><Text style={styles.message}>Đây là điểm đến sau PLAN‑05. Timeline lịch trình thật sẽ được nối với planner API của UC‑02.</Text><AppButton label="Quay lại hồ sơ" onPress={() => navigation.navigate("TripProfileSummary")} variant="outline" /></View></AppScreen>;
}
