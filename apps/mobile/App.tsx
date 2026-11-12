import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator, type NativeStackNavigationProp } from "@react-navigation/native-stack";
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
import { navigateFooterTab, startTripFlow } from "./src/navigation/footerNavigation";
import { createIndependentTabs } from "./src/navigation/IndependentTabs";
import { theme } from "./src/theme/theme";

const Stack = createNativeStackNavigator<RootStackParamList>();
const Tabs = createIndependentTabs();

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
  return (
    <NavigationContainer theme={theme.navigation}>
      <StatusBar style="dark" />
      <Tabs.Navigator initialRouteName="ExploreTab">
        <Tabs.Screen name="ExploreTab" component={ExploreStack} />
        <Tabs.Screen name="PlanTab" component={PlanStack} />
        <Tabs.Screen name="SessionsTab" component={SessionsStack} />
        <Tabs.Screen name="ProfileTab" component={ProfileStack} />
      </Tabs.Navigator>
    </NavigationContainer>
  );
}

function ExploreStack() {
  return <Stack.Navigator screenOptions={{ headerShown: false }}><Stack.Screen name="CreateTrip">
    {({ navigation }) => <CatalogEntry navigation={navigation} activeTab="explore" />}
  </Stack.Screen></Stack.Navigator>;
}

function PlanStack() {
  return (
      <Stack.Navigator screenOptions={{ headerShown: false }}>
        <Stack.Screen name="CreateTrip">
          {({ navigation }) => <CatalogEntry navigation={navigation} activeTab="plan" />}
        </Stack.Screen>
        <Stack.Screen name="TripBasic" component={TripBasicScreen} />
        <Stack.Screen name="TripPreferences" component={TripPreferencesScreen} />
        <Stack.Screen name="TripSuggestions" component={TripSuggestionsScreen} />
        <Stack.Screen name="TripProfileSummary" component={TripProfileSummaryScreen} />
        <Stack.Screen name="PlanGenerating" component={PlanGeneratingScreen} />
        <Stack.Screen name="Itinerary" component={ItineraryPlaceholderScreen} />
      </Stack.Navigator>
  );
}

function SessionsStack() {
  return <Stack.Navigator screenOptions={{ headerShown: false }}>
    <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
    <Stack.Screen name="AgentSessionDetail" component={AgentSessionDetailScreen} />
  </Stack.Navigator>;
}

function ProfileStack() {
  return <Stack.Navigator screenOptions={{ headerShown: false }}><Stack.Screen name="Profile" component={ProfileScreen} /></Stack.Navigator>;
}

function CatalogEntry({ navigation, activeTab }: { navigation: NativeStackNavigationProp<RootStackParamList, "CreateTrip">; activeTab: "explore" | "plan" }) {
  const { resetForDestination } = useTripDraft();
  return <TripCatalogScreen activeTab={activeTab} onContinue={(destination) => {
    resetForDestination(destination);
    startTripFlow(navigation);
  }} onSelectTab={(tab) => navigateFooterTab(navigation, tab, activeTab)} />;
}
