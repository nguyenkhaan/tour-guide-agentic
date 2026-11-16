import React, { forwardRef, useImperativeHandle } from "react";
import { View } from "react-native";

export interface WebViewMessageEvent {
  nativeEvent: {
    data: string;
  };
}

export interface MockWebViewProps {
  source?: { html?: string; uri?: string; baseUrl?: string };
  onMessage?: (event: WebViewMessageEvent) => void;
  testID?: string;
  accessibilityLabel?: string;
  style?: unknown;
  originWhitelist?: string[];
  javaScriptEnabled?: boolean;
  domStorageEnabled?: boolean;
  scrollEnabled?: boolean;
  nestedScrollEnabled?: boolean;
}

export interface MockWebViewHandle {
  injectJavaScript: (script: string) => void;
  postMessage: (message: string) => void;
}

export const mockWebViewInjectJavaScript = jest.fn();
export const mockWebViewPostMessage = jest.fn();

let latestMockWebViewProps: MockWebViewProps | null = null;

export function getLatestMockWebViewProps(): MockWebViewProps | null {
  return latestMockWebViewProps;
}

export function resetMockWebViewProps(): void {
  latestMockWebViewProps = null;
}

export const WebView = forwardRef<MockWebViewHandle, MockWebViewProps>(
  function MockWebView(props, ref) {
    latestMockWebViewProps = props;

    useImperativeHandle(ref, () => ({
      injectJavaScript: mockWebViewInjectJavaScript,
      postMessage: mockWebViewPostMessage
    }));

    return (
      <View
        testID={props.testID ?? "mock-webview"}
        accessibilityLabel={props.accessibilityLabel}
      />
    );
  }
);

export default WebView;
