import { Component, type ErrorInfo, type ReactNode } from "react";
import { Text, View } from "react-native";

import { styles } from "./ErrorBoundary.styles";

type ErrorBoundaryProps = { children: ReactNode };
type ErrorBoundaryState = { hasError: boolean };

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(_error: Error, _errorInfo: ErrorInfo): void {
    // Logging will be wired to the redacted trace endpoint in a later phase.
  }

  render(): ReactNode {
    if (!this.state.hasError) return this.props.children;

    return (
      <View style={styles.container} accessibilityRole="alert">
        <Text style={styles.title}>Không thể mở màn hình</Text>
        <Text style={styles.body}>Hãy mở lại ứng dụng hoặc thử lại sau.</Text>
      </View>
    );
  }
}
