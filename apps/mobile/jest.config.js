module.exports = {
  preset: "jest-expo",
  testMatch: ["<rootDir>/tests/**/*.test.ts?(x)"],
  testPathIgnorePatterns: ["\\.bun\\.test\\.ts$"],
  moduleNameMapper: {
    "^lucide-react-native$": "<rootDir>/tests/mocks/lucideReactNative.tsx"
  },
  clearMocks: true
};
