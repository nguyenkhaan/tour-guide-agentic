import React from "react";
import { View } from "react-native";

// Any lucide icon resolves to an empty view so new icons never break component tests.
const MockIcon = () => <View />;

module.exports = new Proxy({ __esModule: true }, {
  get(target: Record<string | symbol, unknown>, property: string | symbol) {
    if (property in target) return target[property];
    return MockIcon;
  }
});
