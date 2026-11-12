import { Bot, Check, LoaderCircle } from "lucide-react-native";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { styles } from "./PlanGeneratingScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "PlanGenerating">;
const stages = ["Đang chuẩn bị ràng buộc chuyến đi", "Đang sắp xếp các lựa chọn", "Đang chờ planner API để kiểm tra dữ kiện"];

export function PlanGeneratingScreen({ navigation }: Props) {
  const [progress, setProgress] = useState(0);
  const stageIndex = Math.min(Math.floor(progress / 34), stages.length - 1);
  useEffect(() => {
    const timer = setInterval(() => setProgress((current) => Math.min(current + 20, 100)), 650);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (progress < 100) return undefined;
    const timer = setTimeout(() => navigation.replace("Itinerary"), 700);
    return () => clearTimeout(timer);
  }, [navigation, progress]);

  return <AppScreen scroll={false}><View style={styles.content}><Text style={styles.navTitle}>Đang tạo</Text><View style={styles.progressCard}><Bot color={tokens.color.primary} size={32} /><Text style={styles.percent}>{progress}%</Text><View style={styles.track}><View style={[styles.indicator, { width: `${progress}%` }]} /></View></View><Text style={styles.title}>AI đang xây dựng chuyến đi cho bạn</Text><Text style={styles.subtitle}>Đây là mô phỏng tiến trình. Planner API sẽ xác minh dữ liệu thực tế khi được tích hợp.</Text><View style={styles.stageList}>{stages.map((stage, index) => <View key={stage} style={[styles.stage, index === stageIndex && styles.stageActive]}>{index < stageIndex ? <Check color={tokens.color.success} size={19} /> : <LoaderCircle color={index === stageIndex ? tokens.color.primary : tokens.color.muted} size={19} />}<Text style={styles.stageText}>{stage}</Text></View>)}</View><View style={styles.action}><AppButton label="Hủy tạo lịch trình" onPress={() => navigation.goBack()} variant="outline" /></View></View></AppScreen>;
}
