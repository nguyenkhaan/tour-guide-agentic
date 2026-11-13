import { createNavigatorFactory, TabRouter, useNavigationBuilder } from "@react-navigation/native";
import { useRef, type ReactNode } from "react";
import { View } from "react-native";
import { styles } from "./IndependentTabs.styles";

// Keep each visited tab mounted so switching tabs preserves its native stack
// and local form state. Back is handled by the focused child stack only.
function IndependentTabs({ children, initialRouteName }: { children: ReactNode; initialRouteName?: string }) {
  const { state, descriptors, NavigationContent } = useNavigationBuilder(TabRouter, {
    children, initialRouteName, backBehavior: "none"
  });
  const visited = useRef(new Set<string>());
  visited.current.add(state.routes[state.index].key);
  return <NavigationContent><View style={styles.container}>
    {state.routes.map((route, index) => {
      if (!visited.current.has(route.key)) return null;
      const hidden = index !== state.index;
      return <View key={route.key} style={[styles.screen, hidden && styles.hidden]} accessibilityElementsHidden={hidden} importantForAccessibility={hidden ? "no-hide-descendants" : "auto"}>
        {descriptors[route.key].render()}
      </View>;
    })}
  </View></NavigationContent>;
}

export const createIndependentTabs = createNavigatorFactory(IndependentTabs);
