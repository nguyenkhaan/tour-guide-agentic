import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef
} from "react";
import { StyleSheet, View } from "react-native";
import { GOOGLE_MAPS_API_KEY } from "../../../config/environment";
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
    const iframeRef = useRef<HTMLIFrameElement>(null);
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

    const postCommand = useCallback((cmd: MapBridgeCommand) => {
      iframeRef.current?.contentWindow?.postMessage(JSON.stringify(cmd), "*");
    }, []);

    const handleIframeLoad = useCallback(() => {
      if (latestSelectedPinRef.current) {
        postCommand({ type: "SELECT_PIN", pinId: latestSelectedPinRef.current });
      }
    }, [postCommand]);

    useEffect(() => {
      if (selectedPinId !== prevSelectedPinRef.current) {
        prevSelectedPinRef.current = selectedPinId;
        if (selectedPinId) {
          postCommand({ type: "SELECT_PIN", pinId: selectedPinId });
        }
      }
    }, [selectedPinId, postCommand]);

    useImperativeHandle(
      ref,
      () => ({
        focusPin: (pinId: string) => {
          postCommand({ type: "SELECT_PIN", pinId });
        },
        zoomIn: () => {
          postCommand({ type: "ZOOM_IN" });
        },
        zoomOut: () => {
          postCommand({ type: "ZOOM_OUT" });
        },
        fitBounds: () => {
          postCommand({ type: "FIT_BOUNDS" });
        }
      }),
      [postCommand]
    );

    useEffect(() => {
      const handleWindowMessage = (event: MessageEvent) => {
        if (
          iframeRef.current?.contentWindow &&
          event.source !== iframeRef.current.contentWindow
        ) {
          return;
        }
        try {
          const parsed: unknown =
            typeof event.data === "string" ? JSON.parse(event.data) : event.data;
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
          // Ignore malformed iframe messages
        }
      };

      window.addEventListener("message", handleWindowMessage);
      return () => {
        window.removeEventListener("message", handleWindowMessage);
      };
    }, [onSelectPin]);

    return (
      <View
        testID={testID ?? "trip-map-canvas"}
        accessibilityLabel={`Bản đồ ${model.destinationNameVi}`}
        style={[
          styles.container,
          variant === "fullscreen" ? styles.fullscreenContainer : styles.inlineContainer
        ]}
      >
        <iframe
          ref={iframeRef}
          title={`Bản đồ ${model.destinationNameVi}`}
          srcDoc={html}
          onLoad={handleIframeLoad}
          sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"
          referrerPolicy="strict-origin-when-cross-origin"
          style={{
            width: "100%",
            height: "100%",
            border: "none",
            display: "block"
          }}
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
  }
});
