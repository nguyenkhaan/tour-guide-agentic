import { StyleSheet } from "react-native";

describe("auth screen styles", () => {
  it("loads with the established shared token shape", () => {
    jest.isolateModules(() => {
      jest.doMock("../src/theme/tokens", () => {
        const actual = jest.requireActual<typeof import("../src/theme/tokens")>("../src/theme/tokens");
        const { type: _typography, ...legacyTokens } = actual.tokens as Record<string, unknown>;

        return { tokens: legacyTokens };
      });

      const { styles } = jest.requireActual<typeof import("../src/features/auth/screens/AuthScreen.styles")>("../src/features/auth/screens/AuthScreen.styles");

      expect((StyleSheet.flatten(styles.brandText) as { fontSize: number }).fontSize).toBe(26);
      expect((StyleSheet.flatten(styles.registerNavTitle) as { fontSize: number }).fontSize).toBe(22);
      expect((StyleSheet.flatten(styles.title) as { fontSize: number }).fontSize).toBe(27);
    });
  });
});
