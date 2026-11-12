import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ErrorBoundary } from "./src/components/ErrorBoundary";
import { CreateTripScreen } from "./src/features/trip/CreateTripScreen";
import { TripBasicPlaceholderScreen } from "./src/features/trip/TripBasicPlaceholderScreen";
import type { RootStackParamList } from "./src/navigation/types";
import { theme } from "./src/theme/theme";

const Stack = createNativeStackNavigator<RootStackParamList>();

export default function App() {
  return (
    <ErrorBoundary>
      <SafeAreaProvider>
        <NavigationContainer theme={theme.navigation}>
          <StatusBar style="dark" />
          <Stack.Navigator screenOptions={{ headerShown: false }}>
            <Stack.Screen name="CreateTrip">
              {({ navigation }) => (
                <CreateTripScreen
                  onBack={() => navigation.goBack()}
                  onContinue={(destination) => navigation.navigate("TripBasic", { destination })}
                />
              )}
            </Stack.Screen>
            <Stack.Screen name="TripBasic" component={TripBasicPlaceholderScreen} />
          </Stack.Navigator>
        </NavigationContainer>
      </SafeAreaProvider>
    </ErrorBoundary>
  );
}
