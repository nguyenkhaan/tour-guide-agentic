import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useState } from "react";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ErrorBoundary } from "./src/components/ErrorBoundary";
import { AuthNavigator } from "./src/features/auth/AuthNavigator";
import { AuthProvider, useAuth } from "./src/features/auth/AuthContext";
import { AgentSessionsScreen } from "./src/features/conversation/AgentSessionsScreen";
import { AgentSessionDetailScreen } from "./src/features/conversation/AgentSessionDetailScreen";
import { ProfileScreen } from "./src/features/profile/ProfileScreen";
import { CreateTripScreen } from "./src/features/trip/CreateTripScreen";
import type { DestinationSummary } from "./src/features/trip/mockCatalog";
import { PlansListScreen } from "./src/features/trip/PlansListScreen";
import { TripBasicScreen } from "./src/features/trip/TripBasicScreen";
import { TripDraftProvider, useTripDraft } from "./src/features/trip/TripDraftContext";
import { ItineraryResultScreen } from "./src/features/trip/ItineraryResultScreen";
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

type CatalogState = "ready" | "loading" | "empty" | "unavailable";

function TripNavigator() {
  const { resetForDestination } = useTripDraft();
  const { tripApi } = useAuth();
  const [catalog, setCatalog] = useState<DestinationSummary[]>([]);
  const [catalogState, setCatalogState] = useState<CatalogState>("loading");
  const loadCatalog = useCallback(async () => {
    setCatalogState("loading");
    try {
      const response = await tripApi.getDestinations();
      setCatalog(response.items);
      setCatalogState(response.items.length ? "ready" : "empty");
    } catch {
      setCatalogState("unavailable");
    }
  }, [tripApi]);
  useEffect(() => {
    void loadCatalog();
  }, [loadCatalog]);
  return (
    <NavigationContainer theme={theme.navigation}>
      <StatusBar style="dark" />
      <Stack.Navigator screenOptions={{ headerShown: false }}>
        <Stack.Screen name="CreateTrip">
          {({ navigation }) => (
            <CreateTripScreen
              catalog={catalog}
              catalogState={catalogState}
              onBack={() => navigation.goBack()}
              onRetryCatalog={() => void loadCatalog()}
              onContinue={(destination) => {
                resetForDestination(destination);
                navigation.navigate("PlansList", {
                  openCreate: true,
                  preselectedDestinationId: destination.destination_id
                });
              }}
              onSelectTab={(tab) => {
                if (tab === "sessions") navigation.navigate("AgentSessions");
                if (tab === "plan") navigation.navigate("PlansList");
                if (tab === "profile") navigation.navigate("Profile");
              }}
            />
          )}
        </Stack.Screen>
        <Stack.Screen name="PlansList" component={PlansListScreen} />
        <Stack.Screen name="TripBasic" component={TripBasicScreen} />
        <Stack.Screen name="TripPreferences" component={TripPreferencesScreen} />
        <Stack.Screen name="TripSuggestions" component={TripSuggestionsScreen} />
        <Stack.Screen name="TripProfileSummary" component={TripProfileSummaryScreen} />
        <Stack.Screen name="PlanGenerating" component={PlanGeneratingScreen} />
        <Stack.Screen name="ItineraryResult" component={ItineraryResultScreen} />
        <Stack.Screen name="Profile" component={ProfileScreen} />
        <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
        <Stack.Screen name="AgentSessionDetail" component={AgentSessionDetailScreen} />
      </Stack.Navigator>
    </NavigationContainer>
  );
}
