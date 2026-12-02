import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Text, View } from "react-native";
import { AlertTriangle, Check, Lock, RefreshCw, ShieldCheck, WifiOff } from "lucide-react-native";

import { createTourGuideApi, type StatusApi } from "../../../api/client/tourGuideApi";
import { asApiClientError } from "../../../api/client/errors";
import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { tokens } from "../../../theme/tokens";
import { styles } from "./StatusScreen.styles";

type StatusState =
  | { type: "loading" }
  | { type: "ready"; userId: string }
  | { type: "unauthorized"; message: string }
  | { type: "unavailable"; message: string }
  | { type: "server"; message: string };

type SettledStatusState = Exclude<StatusState, { type: "loading" }>;

function contentFor(state: SettledStatusState) {
  switch (state.type) {
    case "ready":
      return {
        title: "Dịch vụ đã sẵn sàng",
        color: tokens.color.green,
        outerBg: tokens.color.greenSoft,
        innerBg: tokens.color.green,
        iconColor: tokens.color.lime,
        Icon: Check,
        detail: `Đã xác thực: ${state.userId}`,
        apiState: "Hoạt động",
        sessionState: "Đã xác thực"
      };
    case "unauthorized":
      return {
        title: "Cần đăng nhập",
        color: tokens.color.clayDark,
        outerBg: tokens.color.claySoft,
        innerBg: tokens.color.clay,
        iconColor: tokens.color.white,
        Icon: Lock,
        detail: state.message,
        apiState: "Hoạt động",
        sessionState: "Chưa đăng nhập"
      };
    case "unavailable":
      return {
        title: "Dịch vụ tạm thời không khả dụng",
        color: tokens.color.red,
        outerBg: tokens.color.redSoft,
        innerBg: tokens.color.red,
        iconColor: tokens.color.white,
        Icon: WifiOff,
        detail: state.message,
        apiState: "Tạm thời không khả dụng",
        sessionState: "Chưa kiểm tra"
      };
    case "server":
      return {
        title: "Máy chủ gặp lỗi",
        color: tokens.color.red,
        outerBg: tokens.color.redSoft,
        innerBg: tokens.color.red,
        iconColor: tokens.color.white,
        Icon: AlertTriangle,
        detail: state.message,
        apiState: "Gặp sự cố",
        sessionState: "Chưa kiểm tra"
      };
  }
}

const defaultApi = createTourGuideApi();

export function StatusScreen({ api = defaultApi }: { api?: StatusApi }) {
  const [state, setState] = useState<StatusState>({ type: "loading" });

  const checkStatus = useCallback(async () => {
    setState({ type: "loading" });
    try {
      await api.getLiveness();
      try {
        const session = await api.getSession();
        setState({ type: "ready", userId: session.user_id });
      } catch (error) {
        const apiError = asApiClientError(error);
        setState(
          apiError.kind === "unauthorized"
            ? { type: "unauthorized", message: apiError.message }
            : apiError.kind === "unavailable"
              ? { type: "unavailable", message: apiError.message }
              : { type: "server", message: apiError.message }
        );
      }
    } catch (error) {
      const apiError = asApiClientError(error);
      setState(
        apiError.kind === "unavailable"
          ? { type: "unavailable", message: apiError.message }
          : { type: "server", message: apiError.message }
      );
    }
  }, [api]);

  useEffect(() => {
    void checkStatus();
  }, [checkStatus]);

  if (state.type === "loading") {
    return (
      <AppScreen style={styles.screen}>
        <ScreenHeader subtitle="Kiểm tra kết nối" title="Trạng thái dịch vụ" />
        <View accessibilityLabel="loading-status" style={styles.loadingWrap}>
          <ActivityIndicator color={tokens.color.green} size="large" />
          <Text style={styles.loadingText}>Đang kiểm tra kết nối…</Text>
        </View>
      </AppScreen>
    );
  }

  const content = contentFor(state);
  const HeroIcon = content.Icon;

  return (
    <AppScreen style={styles.screen}>
      <ScreenHeader subtitle="Kiểm tra kết nối" title="Trạng thái dịch vụ" />
      <View accessibilityRole="summary" style={styles.body}>
        <View style={styles.heroWrap}>
          <View importantForAccessibility="no" style={[styles.outerRing, { backgroundColor: content.outerBg }]}>
            <View style={[styles.innerRing, { backgroundColor: content.innerBg }]}>
              <HeroIcon color={content.iconColor} size={30} strokeWidth={2.3} />
            </View>
          </View>
          <Text style={[styles.title, { color: content.color }]}>{content.title}</Text>
          <Text style={styles.message}>{content.detail}</Text>
        </View>

        <View style={styles.list}>
          <View style={styles.listItem}>
            <View style={[styles.itemIcon, { backgroundColor: state.type === "ready" || state.type === "unauthorized" ? tokens.color.greenSoft : tokens.color.redSoft }]}>
              {state.type === "ready" || state.type === "unauthorized" ? (
                <Check color={tokens.color.green} size={17} strokeWidth={2.2} />
              ) : (
                <AlertTriangle color={tokens.color.red} size={17} strokeWidth={2.2} />
              )}
            </View>
            <View style={styles.itemCopy}>
              <Text style={styles.itemTitle}>Máy chủ API</Text>
              <Text style={styles.itemSubtitle}>{content.apiState}</Text>
            </View>
          </View>

          <View style={styles.listItem}>
            <View style={[styles.itemIcon, { backgroundColor: state.type === "ready" ? tokens.color.greenSoft : tokens.color.claySoft }]}>
              <ShieldCheck color={state.type === "ready" ? tokens.color.green : tokens.color.clay} size={17} strokeWidth={2.2} />
            </View>
            <View style={styles.itemCopy}>
              <Text style={styles.itemTitle}>Phiên đăng nhập</Text>
              <Text style={styles.itemSubtitle}>{content.sessionState}</Text>
            </View>
          </View>
        </View>

        <View style={styles.buttonWrap}>
          <AppButton icon={RefreshCw} label="Thử lại" onPress={() => void checkStatus()} variant="outline" />
        </View>
      </View>
    </AppScreen>
  );
}
