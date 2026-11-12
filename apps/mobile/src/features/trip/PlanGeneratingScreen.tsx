import { Bot, Check, Lightbulb, LoaderCircle } from "lucide-react-native";
import { useEffect, useMemo, useState } from "react";
import { Text, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import type { RootStackParamList } from "../../navigation/types";
import { tokens } from "../../theme/tokens";
import { useTripDraft } from "./TripDraftContext";
import { styles } from "./PlanGeneratingScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "PlanGenerating">;

const stages = [
  "Phân tích hồ sơ & sở thích chuyến đi",
  "Lọc POI & kiểm tra vùng hạn chế",
  "Lấy dự báo thời tiết & giờ mở cửa",
  "Tính thời gian & tuyến đường di chuyển",
  "Kiểm tra validator (tối đa 4 vòng tối ưu)"
];

const DESTINATION_TIPS: Record<string, string> = {
  "da-lat":
    "Đà Lạt buổi tối thường se lạnh (15-18°C), hãy mang theo áo khoác ấm và chuẩn bị sẵn ô nhỏ khi tham gia hoạt động ngoài trời.",
  "nha-trang":
    "Nha Trang nhiều nắng ấm, hãy chuẩn bị kem chống nắng, kính râm và mũ rộng vành khi vui chơi tại các bãi biển và đảo."
};

export function PlanGeneratingScreen({ navigation }: Props) {
  const { draft } = useTripDraft();
  const destinationId = draft.destination?.destination_id || "da-lat";
  const destinationName =
    draft.destination?.name_vi || (destinationId === "nha-trang" ? "Nha Trang" : "Đà Lạt");

  const [progress, setProgress] = useState(0);

  const stageIndex = Math.min(
    Math.floor((progress / 100) * stages.length),
    stages.length - 1
  );

  const travelTip = useMemo(
    () =>
      DESTINATION_TIPS[destinationId] ||
      DESTINATION_TIPS["da-lat"],
    [destinationId]
  );

  useEffect(() => {
    const timer = setInterval(() => {
      setProgress((current) => Math.min(current + 20, 100));
    }, 600);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (progress < 100) return undefined;
    const timer = setTimeout(() => {
      navigation.replace("Itinerary");
    }, 600);
    return () => clearTimeout(timer);
  }, [navigation, progress]);

  return (
    <AppScreen scroll={false}>
      <View style={styles.content}>
        <Text style={styles.navTitle}>Đang tạo lịch trình</Text>

        {/* Progress Card */}
        <View style={styles.progressCard}>
          <Bot color={tokens.color.primary} size={32} />
          <Text style={styles.percent}>{progress}%</Text>
          <View style={styles.track}>
            <View style={[styles.indicator, { width: `${progress}%` }]} />
          </View>
        </View>

        <Text style={styles.title}>
          AI đang xây dựng lịch trình {destinationName}
        </Text>
        <Text style={styles.subtitle}>
          Hệ thống đang đối chiếu dữ liệu POI đã xác minh, thời tiết thực tế và áp dụng bộ kiểm tra validator.
        </Text>

        {/* 5 UC-02 Stages List */}
        <View style={styles.stageList}>
          {stages.map((stage, index) => {
            const isCompleted = index < stageIndex || progress === 100;
            const isCurrent = index === stageIndex && progress < 100;

            return (
              <View
                key={stage}
                style={[styles.stage, isCurrent && styles.stageActive]}
              >
                {isCompleted ? (
                  <Check color={tokens.color.success} size={18} />
                ) : (
                  <LoaderCircle
                    color={isCurrent ? tokens.color.primary : tokens.color.muted}
                    size={18}
                  />
                )}
                <Text
                  style={[
                    styles.stageText,
                    isCurrent && styles.stageTextActive
                  ]}
                >
                  {stage}
                </Text>
              </View>
            );
          })}
        </View>

        {/* Destination Travel Tip Box */}
        <View style={styles.tipBox}>
          <Lightbulb color="#D97706" size={18} />
          <View style={styles.tipTextCol}>
            <Text style={styles.tipTitle}>Mẹo du lịch {destinationName}</Text>
            <Text style={styles.tipContent}>{travelTip}</Text>
          </View>
        </View>

        {/* Bottom Action */}
        <View style={styles.action}>
          <AppButton
            label="Hủy tạo lịch trình"
            onPress={() => navigation.goBack()}
            variant="outline"
          />
        </View>
      </View>
    </AppScreen>
  );
}
