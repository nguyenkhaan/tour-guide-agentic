import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ErrorBoundary } from "./src/components/ErrorBoundary";
import { CreateTripScreen } from "./src/features/trip/CreateTripScreen";
import { TripBasicScreen } from "./src/features/trip/TripBasicScreen";
import { TripDraftProvider, useTripDraft } from "./src/features/trip/TripDraftContext";
import { TripPreferencesScreen } from "./src/features/trip/TripPreferencesScreen";
import { TripSuggestionsPlaceholderScreen } from "./src/features/trip/TripSuggestionsPlaceholderScreen";
import type { RootStackParamList } from "./src/navigation/types";
import { theme } from "./src/theme/theme";

const Stack = createNativeStackNavigator<RootStackParamList>();

export default function App() {
  return (
    <ErrorBoundary>
      <SafeAreaProvider>
        <TripDraftProvider><TripNavigator /></TripDraftProvider>
      </SafeAreaProvider>
    </ErrorBoundary>
  );
}

function TripNavigator() {
  const { resetForDestination } = useTripDraft();
  return (
    <NavigationContainer theme={theme.navigation}>
      <StatusBar style="dark" />
      <Stack.Navigator screenOptions={{ headerShown: false }}>
        <Stack.Screen name="CreateTrip">
          {({ navigation }) => <CreateTripScreen onBack={() => navigation.goBack()} onContinue={(destination) => { resetForDestination(destination); navigation.navigate("TripBasic"); }} />}
        </Stack.Screen>
        <Stack.Screen name="TripBasic" component={TripBasicScreen} />
        <Stack.Screen name="TripPreferences" component={TripPreferencesScreen} />
        <Stack.Screen name="TripSuggestions" component={TripSuggestionsPlaceholderScreen} />
      </Stack.Navigator>
    </NavigationContainer>
  );
}
