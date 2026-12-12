import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { StatusBar } from "expo-status-bar";
import { useEffect, useRef, useState } from "react";
import {
  BackHandler,
  FlatList,
  Image,
  Pressable,
  ScrollView,
  Text,
  useWindowDimensions,
  View,
  type NativeScrollEvent,
  type NativeSyntheticEvent
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import xuanHuongReset from "../../../../assets/auth/xuan-huong-reset.jpg";
import { AppButton } from "../../../components/AppButton";
import { materialIcon, type MaterialIconName } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import type { AuthStackParamList } from "../AuthNavigator";
import { styles } from "./OnboardingScreen.styles";

const ArrowForwardIcon = materialIcon("arrow-forward");

type FeatureItem = {
  icon: MaterialIconName;
  tone: "blue" | "warn" | "lagoon" | "ok";
  title: string;
  body: string;
};

type SlideSpec =
  | { id: "splash"; kind: "splash" }
  | {
      id: string;
      kind: "intro";
      titleTop: string;
      titleBottom: string;
      body: string;
      imageUri: string;
      imageHeight: number;
      pillIcon: MaterialIconName;
      pillLabel: string;
      features: FeatureItem[];
      skippable: boolean;
      isLast?: boolean;
    };

const SLIDES: SlideSpec[] = [
  { id: "splash", kind: "splash" },
  {
    id: "verified-itinerary",
    kind: "intro",
    titleTop: "LỊCH TRÌNH",
    titleBottom: "ĐÃ KIỂM CHỨNG",
    body: "Bạn nói nhu cầu, AI tiến hành kiểm tra và sắp xếp lịch trình",
    imageUri: "https://homepage.momocdn.net/blogscontents/momo-upload-api-220815163232-637961779527631639.jpeg",
    imageHeight: 236,
    pillIcon: "location-on",
    pillLabel: "Hồ Tuyền Lâm · Đà Lạt",
    features: [
      {
        icon: "verified-user",
        tone: "blue",
        title: "BA NGƯỜI KIỂM TRA",
        body: "Ngân sách, trải nghiệm địa phương và an toàn được 3 agent rà trước khi lưu."
      },
      {
        icon: "help",
        tone: "warn",
        title: "KHÔNG ĐOÁN SỐ LIỆU",
        body: "Giá và giờ mở cửa có nguồn. Trình bày rõ \"Chưa xác minh\" khi thiếu dữ liệu."
      }
    ],
    skippable: true
  },
  {
    id: "cited-narration",
    kind: "intro",
    titleTop: "NÓI GÌ",
    titleBottom: "CŨNG CÓ NGUỒN",
    body: "Đứng trước một địa điểm, hỏi và nghe thuyết minh song ngữ Anh - Việt.",
    imageUri: "https://ik.imagekit.io/tvlk/blog/2022/07/thap-ba-Ponagar-1.jpg?tr=dpr-2",
    imageHeight: 236,
    pillIcon: "location-on",
    pillLabel: "Tháp Bà Ponagar - Nha Trang",
    features: [
      {
        icon: "mic",
        tone: "blue",
        title: "HỎI BẰNG GIỌNG NÓI",
        body: "Hỏi thông tin về địa điểm bằng giọng nói."
      },
      {
        icon: "menu-book",
        tone: "lagoon",
        title: "TRÍCH DẪN RÕ RÀNG",
        body: "Mỗi câu trả lời đều được trích dẫn nguồn. Không bịa thông tin nếu không có nguồn kiểm chứng."
      }
    ],
    skippable: true
  },
  {
    id: "incident-options",
    kind: "intro",
    titleTop: "GẶP SỰ CỐ?",
    titleBottom: "CÓ PHƯƠNG ÁN",
    body: "Mưa lớn, địa điểm đóng cửa hay bị trễ giờ, trợ lý đưa cho bạn các phương án chỉnh sửa lịch trình.",
    imageUri: "https://statics.vinpearl.com/ho-than-tho-1_1689426743.jpg",
    imageHeight: 200,
    pillIcon: "water-drop",
    pillLabel: "Mưa chiều · Đà Lạt",
    features: [
      {
        icon: "back-hand",
        tone: "ok",
        title: "BẠN QUYẾT ĐỊNH",
        body: "Quyền chỉnh sửa và thực hiện lịch trình tùy vào quyết định của bạn. Lịch chỉ được sử dụng khi bạn chấp nhận và lưu trữ."
      }
    ],
    skippable: false,
    isLast: true
  }
];

const featureTileColors: Record<FeatureItem["tone"], { bg: string; fg: string }> = {
  blue: { bg: tokens.color.roamBlueWash, fg: tokens.color.roamBlue },
  warn: { bg: tokens.color.cautionWash, fg: tokens.color.cautionAmber },
  lagoon: { bg: tokens.color.lagoonWash, fg: tokens.color.lagoonInk },
  ok: { bg: tokens.color.verifiedWash, fg: tokens.color.verifiedGreen }
};

function Dots({ activeIndex, light = false }: { activeIndex: number; light?: boolean }) {
  return (
    <View importantForAccessibility="no" style={styles.dots}>
      {SLIDES.map((slide, index) => {
        const active = index === activeIndex;
        return (
          <View
            key={slide.id}
            style={[
              styles.dot,
              light ? styles.dotLight : styles.dotDark,
              active && (light ? styles.dotLightActive : styles.dotDarkActive)
            ]}
          />
        );
      })}
    </View>
  );
}

export function OnboardingScreen({ navigation }: NativeStackScreenProps<AuthStackParamList, "Welcome">) {
  const { width, height } = useWindowDimensions();
  const listRef = useRef<FlatList<SlideSpec>>(null);
  const [page, setPage] = useState(0);

  const goToPage = (nextPage: number) => {
    const clamped = Math.max(0, Math.min(nextPage, SLIDES.length - 1));
    setPage(clamped);
    listRef.current?.scrollToIndex({ index: clamped, animated: true });
  };

  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (page > 0) {
        goToPage(page - 1);
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [page]);

  const handleScrollEnd = (event: NativeSyntheticEvent<NativeScrollEvent>) => {
    if (!width) return;
    const nextIndex = Math.round(event.nativeEvent.contentOffset.x / width);
    if (nextIndex >= 0 && nextIndex < SLIDES.length && nextIndex !== page) {
      setPage(nextIndex);
    }
  };

  return (
    <View style={styles.root} testID="onboarding-screen">
      <StatusBar style={page === 0 ? "light" : "dark"} />
      <FlatList
        contentContainerStyle={styles.listContent}
        data={SLIDES}
        getItemLayout={(_, index) => ({ length: width, offset: width * index, index })}
        horizontal
        keyExtractor={(item) => item.id}
        onMomentumScrollEnd={handleScrollEnd}
        pagingEnabled
        ref={listRef}
        renderItem={({ item, index }) => {
          if (item.kind === "splash") {
            return (
              <View style={[styles.splashPage, { width, height }]}>
                <Image accessible={false} resizeMode="cover" source={xuanHuongReset} style={styles.splashBg} />
                <View pointerEvents="none" style={styles.splashScrim} />
                <SafeAreaView edges={["top", "bottom"]} style={styles.splashSafe}>
                  <View style={styles.splashContent}>
                    <View importantForAccessibility="no" style={styles.obMark}>
                      <MaterialIcons color={tokens.color.white} name="explore" size={28} />
                    </View>
                    <View style={styles.obKicker} />
                    <Text style={styles.splashDestinations}>Đà Lạt · Nha Trang</Text>
                    <Text accessibilityRole="header" style={styles.obBig}>
                      {"LANG THANG ĐÂU CŨNG CÓ\n"}
                      <Text style={styles.obBigAccent}>NGƯỜI DẪN</Text>
                    </Text>
                    <Text style={styles.obTag}>LANG THANG</Text>
                    <View style={styles.dotsSpacer}>
                      <Dots activeIndex={0} light />
                    </View>
                    <AppButton
                      label="BẮT ĐẦU"
                      onPress={() => goToPage(1)}
                      style={styles.splashCta}
                      testID="onboarding-start-btn"
                      trailingIcon={ArrowForwardIcon}
                      variant="primary"
                    />
                    <Pressable
                      accessibilityRole="button"
                      hitSlop={8}
                      onPress={() => navigation.navigate("Login")}
                      style={styles.splashLoginHit}
                      testID="onboarding-login-link"
                    >
                      <Text style={styles.splashLoginPrompt}>
                        Đã có tài khoản? <Text style={styles.splashLoginAction}>Đăng nhập</Text>
                      </Text>
                    </Pressable>
                  </View>
                </SafeAreaView>
              </View>
            );
          }

          return (
            <SafeAreaView edges={["top", "bottom"]} style={[styles.introSafe, { width, height }]}>
              <View style={styles.skipRow}>
                {item.skippable ? (
                  <Pressable
                    accessibilityRole="button"
                    hitSlop={8}
                    onPress={() => goToPage(SLIDES.length - 1)}
                    style={styles.skipBtn}
                    testID={`onboarding-skip-btn-${index}`}
                  >
                    <Text style={styles.skipText}>Bỏ qua</Text>
                  </Pressable>
                ) : (
                  <View style={styles.skipSpacer} />
                )}
              </View>

              <ScrollView
                contentContainerStyle={styles.introBody}
                showsVerticalScrollIndicator={false}
              >
                <Text accessibilityRole="header" style={styles.obTitle}>
                  {`${item.titleTop}\n`}
                  <Text style={styles.obTitleInk}>{item.titleBottom}</Text>
                </Text>
                <Text style={styles.obDesc}>{item.body}</Text>

                <View style={[styles.obArt, { height: item.imageHeight }]}>
                  <Image
                    accessible={false}
                    resizeMode="cover"
                    source={{ uri: item.imageUri }}
                    style={styles.obArtImg}
                  />
                  <View pointerEvents="none" style={styles.obArtScrim} />
                  <View style={styles.chipFloat}>
                    <MaterialIcons color={tokens.color.inkSoft} name={item.pillIcon} size={14} />
                    <Text style={styles.chipFloatText}>{item.pillLabel}</Text>
                  </View>
                </View>

                <View style={styles.featuresList}>
                  {item.features.map((feat) => {
                    const palette = featureTileColors[feat.tone];
                    return (
                      <View key={feat.title} style={styles.obFeat}>
                        <View importantForAccessibility="no" style={[styles.featTile, { backgroundColor: palette.bg }]}>
                          <MaterialIcons color={palette.fg} name={feat.icon} size={22} />
                        </View>
                        <View style={styles.featCopy}>
                          <Text style={styles.featTitle}>{feat.title}</Text>
                          <Text style={styles.featBody}>{feat.body}</Text>
                        </View>
                      </View>
                    );
                  })}
                </View>
              </ScrollView>

              <View style={styles.dock}>
                <Dots activeIndex={index} />
                {item.isLast ? (
                  <>
                    <AppButton
                      label="Tạo tài khoản"
                      onPress={() => navigation.navigate("Register")}
                      testID="onboarding-register-btn"
                      trailingIcon={ArrowForwardIcon}
                      variant="primary"
                    />
                    <AppButton
                      label="Tôi đã có tài khoản"
                      onPress={() => navigation.navigate("Login")}
                      testID="onboarding-has-account-btn"
                      variant="outline"
                    />
                  </>
                ) : (
                  <AppButton
                    label="Tiếp tục"
                    onPress={() => goToPage(index + 1)}
                    testID={`onboarding-next-btn-${index}`}
                    trailingIcon={ArrowForwardIcon}
                    variant="primary"
                  />
                )}
              </View>
            </SafeAreaView>
          );
        }}
        showsHorizontalScrollIndicator={false}
        style={styles.list}
      />
    </View>
  );
}
