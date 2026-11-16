import React from "react";
import { ScrollView, Text } from "react-native";
import { render } from "@testing-library/react-native";

import { AppScreen } from "../src/components/AppScreen";

describe("AppScreen", () => {
  it("lets buttons receive taps while the keyboard is open", () => {
    const { UNSAFE_getByType } = render(
      <AppScreen>
        <Text>Content</Text>
      </AppScreen>
    );

    expect(UNSAFE_getByType(ScrollView).props.keyboardShouldPersistTaps).toBe("handled");
  });
});
