import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ErrorBoundary } from "./src/components/ErrorBoundary";
import { AuthNavigator } from "./src/features/auth/AuthNavigator";
import { AuthProvider, useAuth } from "./src/features/auth/AuthContext";
import { AgentSessionsScreen } from "./src/features/conversation/AgentSessionsScreen";
import { AgentSessionDetailScreen } from "./src/features/conversation/AgentSessionDetailScreen";
import { ProfileScreen } from "./src/features/profile/ProfileScreen";
import { TripCatalogScreen } from "./src/features/trip/TripCatalogScreen";
import { TripBasicScreen } from "./src/features/trip/TripBasicScreen";
import { TripDraftProvider, useTripDraft } from "./src/features/trip/TripDraftContext";
import { ItineraryPlaceholderScreen } from "./src/features/trip/ItineraryPlaceholderScreen";
import { PlanGeneratingScreen } from "./src/features/trip/PlanGeneratingScreen";
import { TripPreferencesScreen } from "./src/features/trip/TripPreferencesScreen";
import { TripProfileSummaryScreen } from "./src/features/trip/TripProfileSummaryScreen";
import { TripSuggestionsScreen } from "./src/features/trip/TripSuggestionsScreen";
import type { RootStackParamList } from "./src/navigation/types";
import { theme } from "./src/theme/theme";

const Stack = createNativeStackNavigator<RootStackParamList>();

export default function App() {
  return (
    <ErrorBoundary>
      <SafeAreaProvider>
        <AuthProvider><AppNavigator /></AuthProvider>
      </SafeAreaProvider>
    </ErrorBoundary>
  );
}

function AppNavigator() {
  const { authStatus } = useAuth();
  if (authStatus === "anonymous") return <AuthNavigator />;
  return <TripDraftProvider><TripNavigator /></TripDraftProvider>;
}

function TripNavigator() {
  const { resetForDestination } = useTripDraft();
  return (
    <NavigationContainer theme={theme.navigation}>
      <StatusBar style="dark" />
      <Stack.Navigator screenOptions={{ headerShown: false }}>
        <Stack.Screen name="CreateTrip">
          {({ navigation }) => <TripCatalogScreen onBack={() => navigation.goBack()} onContinue={(destination) => { resetForDestination(destination); navigation.navigate("TripBasic"); }} onSelectTab={(tab) => { if (tab === "sessions") navigation.navigate("AgentSessions"); if (tab === "profile") navigation.navigate("Profile"); }} />}
        </Stack.Screen>
        <Stack.Screen name="TripBasic" component={TripBasicScreen} />
        <Stack.Screen name="TripPreferences" component={TripPreferencesScreen} />
        <Stack.Screen name="TripSuggestions" component={TripSuggestionsScreen} />
        <Stack.Screen name="TripProfileSummary" component={TripProfileSummaryScreen} />
        <Stack.Screen name="PlanGenerating" component={PlanGeneratingScreen} />
        <Stack.Screen name="Itinerary" component={ItineraryPlaceholderScreen} />
        <Stack.Screen name="Profile" component={ProfileScreen} />
        <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
        <Stack.Screen name="AgentSessionDetail" component={AgentSessionDetailScreen} />
      </Stack.Navigator>
    </NavigationContainer>
  );
}
