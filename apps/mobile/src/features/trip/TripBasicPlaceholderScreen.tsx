import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator } from "../../components/BottomNavigator";
import { StepProgressBar } from "../../components/StepProgressBar";
import type { RootStackParamList } from "../../navigation/types";
import { styles } from "./TripBasicPlaceholderScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "TripBasic">;

export function TripBasicPlaceholderScreen({ navigation, route }: Props) {
  return (
    <AppScreen footer={<BottomNavigator activeTab="plan" />}>
      <View style={styles.content}>
        <Text style={styles.navTitle}>Thiết lập</Text>
        <Text style={styles.title}>Thiết lập cơ bản</Text>
        <StepProgressBar currentStep={1} label="Bước 1/4 · Thông tin chuyến đi" />
        <View style={styles.destinationCard}>
          <Text style={styles.destinationName}>{route.params.destination.name_vi}</Text>
          <Text style={styles.destinationDetail}>Điểm đến đã chọn. Bạn sẽ bổ sung thời gian và thành viên ở bước này.</Text>
        </View>
        <View style={styles.placeholder}>
          <Text style={styles.placeholderText}>Form TRIP‑01 sẽ được triển khai ở bước tiếp theo.</Text>
        </View>
        <View style={styles.footerAction}>
          <AppButton label="Quay lại chọn điểm đến" onPress={() => navigation.goBack()} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}

