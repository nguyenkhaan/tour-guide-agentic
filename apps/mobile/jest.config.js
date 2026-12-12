module.exports = {
  preset: "jest-expo",
  testMatch: ["<rootDir>/tests/**/*.test.ts?(x)"],
  testPathIgnorePatterns: ["\\.bun\\.test\\.ts$"],
  moduleNameMapper: {
    "^@expo/vector-icons(/.*)?$": "<rootDir>/tests/mocks/expoVectorIcons.tsx",
    "^lucide-react-native$": "<rootDir>/tests/mocks/lucideReactNative.tsx",
    "^react-native-webview$": "<rootDir>/tests/mocks/reactNativeWebview.tsx"
  },
  setupFilesAfterEnv: ["<rootDir>/tests/setup/resetCaches.ts"],
  clearMocks: true
};
