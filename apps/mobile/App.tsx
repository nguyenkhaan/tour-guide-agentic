import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ErrorBoundary } from "./src/components/ErrorBoundary";
import { StatusScreen } from "./src/features/status/StatusScreen";
import { theme } from "./src/theme/theme";

const Stack = createNativeStackNavigator();

export default function App() {
  return (
    <ErrorBoundary>
      <SafeAreaProvider>
        <NavigationContainer theme={theme.navigation}>
          <StatusBar style="dark" />
          <Stack.Navigator>
            <Stack.Screen name="Status" component={StatusScreen} options={{ title: "Trạng thái" }} />
          </Stack.Navigator>
        </NavigationContainer>
      </SafeAreaProvider>
    </ErrorBoundary>
  );
}
