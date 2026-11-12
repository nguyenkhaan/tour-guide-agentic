import { Sparkles } from "lucide-react-native";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { styles } from "./TripSuggestionsPlaceholderScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripSuggestions">;

export function TripSuggestionsPlaceholderScreen({ navigation }: Props) {
  return <AppScreen><View style={styles.content}><Sparkles color={tokens.color.primary} size={32} /><Text style={styles.title}>AI hỗ trợ</Text><Text style={styles.message}>Bước TRIP‑03 sẽ dùng các thông tin bạn vừa nhập để đưa ra gợi ý tùy chọn.</Text><AppButton label="Quay lại sở thích" onPress={() => navigation.goBack()} variant="outline" /></View></AppScreen>;
}
