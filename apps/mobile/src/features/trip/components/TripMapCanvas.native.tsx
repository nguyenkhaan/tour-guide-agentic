import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef
} from "react";
import { StyleSheet, View } from "react-native";
import { WebView, type WebViewMessageEvent, type WebViewProps } from "react-native-webview";
import { getApiBaseUrl, GOOGLE_MAPS_API_KEY } from "../../../config/environment";
import { tokens } from "../../../theme/tokens";
import { buildTripMapHtml } from "./mapHtmlBuilder";
import type {
  TripMapCanvasHandle,
  TripMapCanvasProps
} from "./TripMapCanvas.types";

type MapBridgeCommand =
  | { type: "SELECT_PIN"; pinId: string }
  | { type: "ZOOM_IN" }
  | { type: "ZOOM_OUT" }
  | { type: "FIT_BOUNDS" };

export const TripMapCanvas = forwardRef<TripMapCanvasHandle, TripMapCanvasProps>(
  function TripMapCanvas(
    { model, selectedPinId, activeLayer, onSelectPin, variant, testID, googleMapsApiKey },
    ref
  ) {
    const webViewRef = useRef<WebView<WebViewProps>>(null);
    const latestSelectedPinRef = useRef<string | null>(selectedPinId);
    latestSelectedPinRef.current = selectedPinId;
    const prevSelectedPinRef = useRef<string | null>(selectedPinId);

    const html = useMemo(() => {
      return buildTripMapHtml(
        model,
        latestSelectedPinRef.current,
        activeLayer,
        googleMapsApiKey ?? GOOGLE_MAPS_API_KEY
      );
    }, [model, activeLayer, googleMapsApiKey]);

    const dispatchBridgeCommand = useCallback((cmd: MapBridgeCommand) => {
      const serialized = JSON.stringify(cmd);
      webViewRef.current?.injectJavaScript(
        `if (window.__mapBridge) { window.__mapBridge(${serialized}); } true;`
      );
    }, []);

    const handleLoadEnd = useCallback(() => {
      if (latestSelectedPinRef.current) {
        dispatchBridgeCommand({ type: "SELECT_PIN", pinId: latestSelectedPinRef.current });
      }
    }, [dispatchBridgeCommand]);

    useEffect(() => {
      if (selectedPinId !== prevSelectedPinRef.current) {
        prevSelectedPinRef.current = selectedPinId;
        if (selectedPinId) {
          dispatchBridgeCommand({ type: "SELECT_PIN", pinId: selectedPinId });
        }
      }
    }, [selectedPinId, dispatchBridgeCommand]);

    useImperativeHandle(
      ref,
      () => ({
        focusPin: (pinId: string) => {
          dispatchBridgeCommand({ type: "SELECT_PIN", pinId });
        },
        zoomIn: () => {
          dispatchBridgeCommand({ type: "ZOOM_IN" });
        },
        zoomOut: () => {
          dispatchBridgeCommand({ type: "ZOOM_OUT" });
        },
        fitBounds: () => {
          dispatchBridgeCommand({ type: "FIT_BOUNDS" });
        }
      }),
      [dispatchBridgeCommand]
    );

    const handleMessage = useCallback(
      (event: WebViewMessageEvent) => {
        try {
          const raw = event.nativeEvent?.data;
          if (typeof raw !== "string") return;
          const parsed: unknown = JSON.parse(raw);
          if (
            parsed !== null &&
            typeof parsed === "object" &&
            "type" in parsed &&
            parsed.type === "PIN_SELECTED"
          ) {
            const targetPinId =
              "pinId" in parsed && typeof parsed.pinId === "string"
                ? parsed.pinId
                : "slotId" in parsed && typeof parsed.slotId === "string"
                  ? parsed.slotId
                  : null;
            if (targetPinId) {
              onSelectPin(targetPinId);
            }
          }
        } catch {
          // Ignore malformed WebView messages
        }
      },
      [onSelectPin]
    );

    return (
      <View
        style={[
          styles.container,
          variant === "fullscreen" ? styles.fullscreenContainer : styles.inlineContainer
        ]}
      >
        <WebView<WebViewProps>
          ref={webViewRef}
          testID={testID ?? "trip-map-canvas"}
          accessibilityLabel={`Bản đồ ${model.destinationNameVi}`}
          originWhitelist={["*"]}
          source={{ html, baseUrl: `${getApiBaseUrl()}/` }}
          onLoadEnd={handleLoadEnd}
          onMessage={handleMessage}
          javaScriptEnabled
          applicationNameForUserAgent="TourGuideAgent/0.1"
          cacheEnabled
          domStorageEnabled={false}
          nestedScrollEnabled
          style={styles.webview}
        />
      </View>
    );
  }
);

const styles = StyleSheet.create({
  container: {
    width: "100%",
    overflow: "hidden",
    borderRadius: 14,
    backgroundColor: tokens.color.mapSurface
  },
  inlineContainer: {
    height: 232
  },
  fullscreenContainer: {
    flex: 1,
    minHeight: 400
  },
  webview: {
    flex: 1,
    backgroundColor: "transparent"
  }
});
